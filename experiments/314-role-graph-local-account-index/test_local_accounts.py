"""Check the boundaries of the local rule with compiler-IR shapes."""
import pytest

from local_accounts import Projection
from solve import Program


def value(kind, spelling, *origins):
    return {"k":kind, "s":spelling, "o":list(origins)}


SENDER, POOL, MEMBER, AMOUNT, OTHER, ORIGIN, TOKEN, STORED, CONTRACT = range(1, 10)
VALUES = [None, value("entry_sender","msg.sender","sender:entry"), value("entry_parameter","pool","parameter:11"),
          value("entry_parameter","member","parameter:12"), value("entry_parameter","units","parameter:13"),
          value("entry_parameter","other","parameter:14"), value("source_expression","tx.origin"),
          value("literal","1"), value("state_variable","pending","state:91"), value("entry_contract","address(this)")]


def write(operation, keys, *, amount=AMOUNT, frame=1, conditions=(), slot=20, field=None):
    segments = [["address", key] for key in keys]
    if field:
        segments.append(["field",field])
    return {"k":"state_write","f":frame,"c":list(conditions),"op":operation,"delta":amount,"value":amount,
            "at":["Ledger.sol",7,7,90,99],"ledger":None,
            "slot":{"id":slot,"owner":"Ledger","name":"units","seg":segments}}


def project(writes, *, required=(), ledger_role=None, guard_account=None):
    frame = {"n":"update()","owner":"Ledger","p":0,"sender":SENDER,"out":0,"end":list(required)}
    values = list(VALUES)
    predicate = TOKEN
    if guard_account:
        predicate = len(values)
        values.append(dict(value("binary","msg.sender == " + values[guard_account]["s"]),op="==",x=[SENDER,guard_account]))
    ir = {"values":values,"params":[[11,0,"pool","address"],[12,1,"member","address"],
          [13,2,"units","uint256"],[14,3,"other","address"]],
          "frames":[None,frame,dict(frame,p=1,sender=CONTRACT)],
          "conds":[None,{"v":predicate,"yes":True},{"v":predicate,"yes":False}],
          "effects":[dict(w,i=i) for i,w in enumerate(writes)]}
    state = {"91":{"name":"pending","owner":"Ledger","type":"uint"}}
    if ledger_role:
        state["20"] = {"name":"units","owner":"Ledger","type":"mapping","ledger":ledger_role}
    return Projection(ir, {"signature":"update()"}, state)


@pytest.mark.parametrize("left,right,index", [
    ((POOL,MEMBER), (POOL,SENDER), 2),
    ((MEMBER,POOL), (SENDER,POOL), 1),
    ((POOL,OTHER,MEMBER), (POOL,OTHER,SENDER), 3),
])
def test_the_changed_coordinate_supplies_both_accounts(left, right, index):
    model = project([write("add",right), write("subtract",left)])
    assert model.transfers[1]["index"] == index
    assert model.principal(model.writes[1]) == "A1"
    assert model.principal(model.writes[0]) == "U"
    debit, = [q for q in model.queries("0.8.0") if q["kind"] == "ledger_debit"]
    assert debit["allowed"] == ("=", "U", "A1")


@pytest.mark.parametrize("credit", [
    write("add",(POOL,ORIGIN)), write("add",(OTHER,SENDER)), write("add",(POOL,MEMBER)),
    write("add",(POOL,SENDER),amount=OTHER), write("add",(POOL,SENDER),amount=0),
    write("add",(POOL,SENDER),frame=2), write("add",(POOL,SENDER),conditions=(1,)),
    write("add",(POOL,SENDER),slot=21), write("add",(POOL,SENDER),field="other"),
    dict(write("add",(POOL,SENDER)), conditional=True), dict(write("add",(POOL,SENDER)), caught=True),
])
def test_incompatible_sides_keep_the_original_principal(credit):
    model = project([write("subtract",(POOL,MEMBER)), credit])
    assert not model.transfers
    assert model.principal(model.writes[0]) == "A0"


def test_distinct_branches_and_ambiguous_partners():
    assert not project([write("subtract",(POOL,MEMBER),conditions=(1,)),
                        write("add",(POOL,SENDER),conditions=(2,))]).transfers
    assert not project([write("subtract",(POOL,MEMBER)), write("add",(POOL,SENDER)),
                        write("add",(SENDER,MEMBER))]).transfers


def test_the_only_address_key_still_names_the_account():
    model = project([write("subtract",(MEMBER,)),write("add",(SENDER,))])
    assert not model.transfers
    assert model.principal(model.writes[0]) == "A1"


@pytest.mark.parametrize("guard_account,violation", [(MEMBER,"unsat"), (POOL,"sat")])
def test_guard_must_cover_the_debited_account(guard_account, violation):
    model = project([write("subtract",(POOL,MEMBER)),write("add",(POOL,SENDER))],
                    guard_account=guard_account,required=(1,))
    debit, = [q for q in model.queries("0.8.0") if q["kind"] == "ledger_debit"]
    program = Program(model)
    program.question(debit)
    _, answers, _ = program.run()
    assert [a[1:] for a in answers] == [("sat",violation)]


def test_only_the_two_paired_writes_change():
    model = project([write("subtract",(POOL,MEMBER)),write("add",(POOL,SENDER),conditions=(1,)),
                     write("subtract",(POOL,OTHER),amount=OTHER)],required=(1,))
    assert set(model.transfers) == {0,1}
    assert model.principal(model.writes[2]) == "A0"


def test_sender_belongs_to_the_pair_frame():
    assert not project([write("subtract",(POOL,MEMBER),frame=2),
                        write("add",(POOL,SENDER),frame=2)]).transfers
    model = project([write("subtract",(POOL,CONTRACT),frame=2),write("add",(POOL,MEMBER),frame=2)])
    assert model.transfers[0]["source"] == "S"
    assert model.transfers[0]["target"] == "A1"


@pytest.mark.parametrize("conditional", [False, True])
def test_mutated_amount_is_not_the_same_observation(conditional):
    model = project([write("subtract",(POOL,MEMBER),amount=STORED),dict(write("set",(),slot=91),conditional=conditional),
                     write("add",(POOL,SENDER),amount=STORED)])
    assert not model.transfers


@pytest.mark.parametrize("name,effect_role,declared_role", [
    ("_allowances","allowance",None), ("units","allowance",None), ("units",None,"allowance")
])
def test_allowance_is_not_an_equity_ledger(name, effect_role, declared_role):
    rows = [write("subtract",(POOL,MEMBER)),write("add",(POOL,SENDER))]
    for w in rows:
        w["ledger"] = effect_role
        w["slot"]["name"] = name
    assert not project(rows, ledger_role=declared_role).transfers

"""Project role/decision operands from sourced facts, then test one entailment."""
from dataclasses import dataclass, field

from lowering import term
from solver import judge


def only(rows):
    if len(rows) != 1:
        raise ValueError(f"Expected a unique source fact, found {len(rows)}")
    return rows[0]


def calls(p, symbol):
    return [e for e in p.events if e.get("symbol") == symbol]


def form(value, op, base):
    return isinstance(value, tuple) and len(value) >= 2 and value[:2] == (op, base)


@dataclass
class Claim:
    edge: str
    operands: dict
    allowed: object
    evidence: list
    details: dict = field(default_factory=dict)
    missing: str | None = None


def dispatch(p, spec):
    site = only(calls(p, "call"))
    target, data = site["receiver"], only(site["args"])
    if not (isinstance(target, tuple) and isinstance(data, tuple) and target[0] == data[0] == "field"
            and target[1] == data[1] and isinstance(target[1], tuple) and target[1][0] == "index"):
        raise ValueError("Cannot establish a common request element for target and calldata")
    owner = spec["owner"]
    check = ("call", spec["approval_method"], spec["approval_registry"], site["at"], site["sender"])
    allowed = term("||", term("==", site["sender"], owner), check)
    return Claim("CALL_AS_SELF", dict(actor=site["at"], chooser=site["sender"], target=target, calldata=data),
                 allowed, [*calls(p, spec["approval_method"]), site])


def market(p, spec):
    trade = only(calls(p, "IBabyPair.swap"))
    report = only(calls(p, "ISwapMining.swap"))
    actual = trade["receiver"]
    base = dict(executed_pool=actual, credited_account=report["args"][0])
    credits = [e for e in p.events if e["kind"] == "write" and e["target"][0] == "field"
               and e["target"][-1] == "quantity" and isinstance(e["target"][1], tuple)
               and isinstance(e["target"][1][1], tuple) and form(e["target"][1][1], "index", spec["credit_registry"])]
    if not credits:
        return Claim("ATTEST", base, None, [trade, report], missing="计奖端实例与实际入账对象未绑定")
    credit = only(credits)
    account_slot = credit["target"][1]
    by_pid, user = account_slot[1:]
    pid = by_pid[2]
    if not form(pid, "index", spec["index_by_pair"]):
        raise ValueError("Cannot recover the market key used at the credit")
    expected = pid[2]
    if not (actual[:2] == ("call", "IBabyFactory.getPair") and expected[:2] == ("call", "BabyLibrary.pairFor")
            and actual[-2:] == expected[-2:] == tuple(report["args"][1:3]) and user == report["args"][0]):
        raise ValueError("Cannot bind both tokens and the credited account across the call")
    # The registry has its own, independently testable equality on the same path.
    recorded = ("field", ("index", spec["pool_registry"], pid), "pair")
    return Claim("ATTEST", base | dict(credited_pool=expected, executing_factory=actual[2]),
                 term("==", actual, expected), [trade, report, credit],
                 details={"registered_pool_matches_credit_key": term("==", recorded, expected)})


def debit(p, spec):
    write = only([e for e in p.events if e["kind"] == "write" and form(e["target"], "index", spec["balances"])])
    if not form(write["value"], "-", write["target"]):
        raise ValueError("Balance update is not a debit of the selected holder")
    holder, amount = write["target"][2], write["value"][2]
    actor = write["sender"]
    allowed = term("==", holder, actor)
    prior = p.events[:p.events.index(write)]
    for check in (e for e in prior if e.get("symbol") == spec["spend_authority"] and e["at"] == write["at"]):
        owner, operator, spent = check["args"]
        exact = term("&&", term("==", owner, holder), term("==", operator, actor))
        allowed = term("||", allowed, term("&&", exact, term("==", spent, amount)))
    burn = only(calls(p, "ERC20._burn"))
    return Claim("DEBIT", dict(operator=actor, holder=holder, balance=write["target"]),
                 allowed, [burn, write])


def signed_scope(recoveries, spec, holder, target, amount):
    valid = "false"
    for call in recoveries:
        digest = call["args"][0]
        if digest[:3] != ("call", "keccak256", ""):
            raise ValueError("Unrecognized signed digest")
        envelope = digest[3]
        if envelope[:3] != ("call", "encodePacked", "abi") or len(envelope) != 6 or envelope[4] != spec["domain"]:
            raise ValueError("Unrecognized signing domain")
        if envelope[5][:3] != ("call", "keccak256", ""):
            raise ValueError("Missing typed payload")
        fields = envelope[5][3]
        if fields[:4] != ("call", "encode", "abi", spec["message_type"]) or len(fields) != 9:
            raise ValueError("Unrecognized signed transfer schema")
        owner, to, value, nonce, _deadline = fields[4:]
        if nonce != ("index", spec["nonces"], owner):
            raise ValueError("Cannot bind signed nonce to owner")
        signer = ("call", call["symbol"], call["receiver"], *call["args"])
        witness = term("&&", term("!=", signer, "0"), term("==", signer, holder))
        for actual, required in ((owner, holder), (to, target), (value, amount)):
            witness = term("&&", witness, term("==", actual, required))
        valid = term("||", valid, witness)
    return valid


def signed_order(p, spec):
    changes = [e for e in p.events if e["kind"] == "write" and form(e["target"], "index", spec["balances"])]
    debit = only([e for e in changes if form(e["value"], "-", e["target"])])
    credit = only([e for e in changes if form(e["value"], "+", e["target"])])
    holder, target, amount = debit["target"][2], credit["target"][2], debit["value"][2]
    if credit["value"][2] != amount:
        raise ValueError("Debit and credit have different operands")
    recoveries = calls(p, "ecrecover")
    if not recoveries:
        raise ValueError("Missing signer recovery")
    scope = signed_scope(recoveries, spec, holder, target, amount)
    different = signed_scope(recoveries, spec, holder, "independent_destination", amount)
    return Claim("INSTRUCT", dict(holder=holder, destination=target, relayer="caller", token=credit["at"]),
                 term("||", term("==", holder, "caller"), scope), [*recoveries, debit, credit],
                 details={"signed_scope_matches_destination": scope, "signed_scope_covers_an_independent_destination": different})


def order(p, spec):
    if "message_type" in spec:
        return signed_order(p, spec)
    transfer = only(calls(p, "call"))
    payload = only(transfer["args"])
    if payload[:4] != ("call", "encodeWithSelector", "abi", spec["transfer_selector"]) or len(payload) != 7:
        raise ValueError("Selector or calldata operands did not match the specified token operation")
    holder, target, amount = payload[4:]
    asset, operator = transfer["receiver"], transfer["at"]
    # This slice's recognized proof ABI is an allowance. It supplies no
    # business-order witness authorizing this target. The holder can act directly.
    claims = {}
    permits = [e for e in calls(p, spec["token_allowance"]) if p.events.index(e) < p.events.index(transfer)]
    if permits:
        permit = only(permits)
        who, spender, value = permit["args"][:3]
        fields = [term("==", x, y) for x, y in ((permit["receiver"], asset), (who, holder),
                                                (spender, operator), (value, amount))]
        claims["token_allowance_matches_pull"] = term("&&", term("&&", *fields[:2]), term("&&", *fields[2:]))
    return Claim("INSTRUCT", dict(operator=operator, holder=holder, token=asset, destination=target),
                 term("==", holder, "caller"), [*permits, transfer], details=claims)


def credit(p, spec):
    issued = only(calls(p, "TwabController.mint"))
    beneficiary, shares = issued["args"]
    if issued["receiver"] != spec["controller"]:
        raise ValueError("Unknown issuing controller")
    operands = dict(beneficiary=beneficiary, controller=issued["receiver"])
    prior = p.events[:p.events.index(issued)]
    fees = [e for e in prior if e["kind"] == "write" and e["target"] == spec["fee_ledger"]]
    if fees:
        charge = only(fees)
        if charge["value"] != ("-", spec["fee_ledger"], shares):
            raise ValueError("Cannot connect fee debit and issued units")
        return Claim("CREDIT", operands | dict(origin=spec["fee_ledger"], entitled=spec["fee_recipient"]),
                     term("==", beneficiary, spec["fee_recipient"]), [charge, issued])
    purchase = only([e for e in prior if e.get("symbol") == "Vault._deposit"])
    funding = [e for e in prior if e.get("symbol") == "SafeERC20.safeTransferFrom"
               and e["frames"] == purchase["frames"] + [purchase["symbol"]]]
    invest = only([e for e in prior if e.get("symbol") == "IERC4626.deposit"
                   and e["receiver"] == spec["underlying_vault"]])
    if not funding:
        return Claim("CREDIT", operands, None, [purchase, invest, issued], missing="闲置资产归属政策及本笔全额出资证明缺失")
    payment = only(funding)
    balance = only(calls(p, "IERC20.balanceOf"))
    asset, payer, recipient, paid = payment["args"]
    buyer, requested_receiver, cost, requested_shares = purchase["args"]
    if (balance["receiver"] != asset or balance["args"] != [issued["at"]] or
            invest["args"] != [cost, issued["at"]] or payer != buyer or recipient != issued["at"] or
            paid != cost or beneficiary != requested_receiver or shares != requested_shares):
        raise ValueError("Cannot bind the same purchase, payment, issuance and recipient")
    starting_balance = ("call", balance["symbol"], asset, issued["at"])
    if judge(p.guards, term("==", starting_balance, "0")) != "bound":
        return Claim("CREDIT", operands, None, [balance, payment, issued], missing="本笔全部出资来源待核")
    return Claim("CREDIT", operands | dict(payer=payer, origin=asset), term("==", "caller", payer),
                 [purchase, balance, payment, invest, issued])


PROJECTORS = {"account_dispatch": dispatch, "market_identity": market, "debit_holder": debit,
              "order_destination": order, "credit_recipient": credit}


def assess(path, spec):
    claim = PROJECTORS[spec["decision"]](path, spec)
    return claim, judge(path.guards, claim.allowed), {k: judge(path.guards, v) for k, v in claim.details.items()}

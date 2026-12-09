"""Infer account-ledger meaning from a successful redemption elsewhere in the project."""
import re
import subprocess
from .graph import Graph
from .rule import classify
from .terms import Projection, both, path


def parameter(term):
    match = re.fullmatch(r"A(\d+)", term)
    return int(match[1]) if match else None


def returned_read(ir, state):
    """Recover the exact state declaration and account parameter returned by a getter."""
    if ir["unknown"] or ir["limits"]["truncated"] or ir["frames"][1]["end"] is None:
        return None
    model = Projection(ir, {"signature": ir["frames"][1]["n"]}, state)
    result = model.val(ir["frames"][1]["out"])
    match = re.fullmatch(r"R(\d+)\[A(\d+)\]", result)
    if match and state.get(match[1], {}).get("type","").startswith("mapping(address => uint"):
        return int(match[1]), int(match[2])
    return None


def returned_frames(model, value, guards=(), seen=frozenset()):
    """Follow value-preserving aliases and guarded alternatives; never infer equality from taint alone."""
    v = model.values[value]
    if value in seen or not v or v.get("imprecise"):
        return
    if v["k"]=="path_choice":
        for conditions,alternative in v.get("alt",[]):
            yield from returned_frames(model,alternative,(*guards,*conditions),seen|{value})
    elif v["k"]=="internal_result" and v.get("r"):
        returned=model.frames[v["r"]]["out"]
        if returned:
            yield from returned_frames(model,returned,guards,seen|{value})
    elif v["k"]=="external_result":
        refs=[s for s in v.get("o",[]) if s.startswith("return:frame:")]
        if len(refs)==1:
            yield int(refs[0].split(":")[-1]),guards


def consumptions(rows, state):
    """Index guaranteed account clears by the compiled implementation and its concrete function definition."""
    out={}
    for row in rows:
        ir=row.get("ir")
        if not ir or ir["limits"]["truncated"] or ir["frames"][1]["end"] is None:
            continue
        clear_writes=[e for e in ir["effects"] if e.get("op") in ("set","delete") and len(e["slot"]["seg"])==1
                      and not e.get("caught") and not e.get("conditional")]
        if not clear_writes:
            continue
        m=Projection(ir,row["entry"],state)
        for e in clear_writes:
            if e["op"]=="set" and m.val(e.get("value"))!="0":
                continue
            if not set(e["c"]).issubset(m.root_end) or m.val(e.get("execution_address"))!="S":
                continue
            if any(other["i"]>e["i"] and (other.get("slot",{}).get("id")==e["slot"]["id"] or
                       other["k"] in ("external_call","low_level_call")) for other in ir["effects"]):
                continue
            idx=parameter(m.principal(e) or "")
            if idx is not None:
                key=(row["entry"]["host_file"],row["entry"]["host"],tuple(m.frames[1]["def"]))
                out.setdefault(key,[]).append((e["slot"]["id"],idx,e["at"]))
    return out


def payments(model):
    for effect in model.own:
        if effect["k"]=="balance_movement":
            # Movement summaries are appended to the IR. The generating credit
            # supplies the sequence position on the actual execution path.
            for write in model.writes:
                if (write["f"]==effect["f"] and write["c"]==effect["c"] and write["op"]=="add"
                    and write.get("ledger")=="balance" and write.get("delta")==effect.get("credit_amount")
                    and model.principal(write)==model.val(effect["to"])):
                    yield write,effect["from"],effect["to"],effect["credit_amount"]
        elif effect["k"]=="asset_transfer_intent":
            amount=effect.get("amount") or effect.get("quantity") or effect.get("third_argument")
            if effect.get("from") and effect.get("to") and amount:
                yield effect,effect["from"],effect["to"],amount


def feasible_payment(model, pay, src, holder, amount, read, spend, branch, issues):
    try:
        g=Graph(model,pay,[],holder)
        g.path.append(g.predicate(both(path(read["c"]),path(spend["c"]),path(branch),
                                     ("distinct",model.val(src),holder),(">",model.val(amount),"0"),
                                     ("=",model.val(amount),model.val(read["return_value"])))))
        return classify(g.export())["feasible"]
    except (ValueError,RecursionError,subprocess.SubprocessError) as exc:
        site=pay["at"]
        issues.append(f"{site[0]}:{site[1]} · 兑现路径未求解 · {exc}")
        return False


def evidence(data, issues):
    links=data.get("accountUses",{})
    state=data["state"]
    read_slots={k:returned_read(ir,state) for k,ir in links.get("reads",{}).items()}
    read_slots={k:v for k,v in read_slots.items() if v is not None}
    if not read_slots:
        return {}
    clears=consumptions(data["rows"],state)
    proofs={}
    for row in data["rows"]:
        ir=row.get("ir")
        if not ir or ir["limits"]["truncated"]:
            continue
        calls={}
        for e in ir["effects"]:
            if e["k"]=="external_call" and not e.get("conditional") and not e.get("caught"):
                receiver=ir["values"][e["target"]]
                if receiver["k"]=="state_read":
                    key=f"{receiver.get('d')}/{ir['frames'][e['f']]['n']}"
                    if key in links["methods"]:
                        calls[e["f"]]=key,e
        if not any(k in read_slots for k,_ in calls.values()):
            continue
        model=Projection(ir,row["entry"],state)
        for pay,src,to,amount in payments(model):
            for frame,branch in returned_frames(model,amount):
                if frame not in calls:
                    continue
                key,read=calls[frame]
                if key not in read_slots:
                    continue
                slot,account=read_slots[key]
                holder=model.val(to)
                if account>=len(read["args"]) or holder!=model.val(read["args"][account]):
                    continue
                for other,spend in calls.values():
                    target=links["methods"][other]
                    identity=(target["file"],target["host"],tuple(target["definition"]))
                    if not (read["i"]<spend["i"]<pay["i"] and spend["target"]==read["target"]):
                        continue
                    for debited,index,clear_at in clears.get(identity,[]):
                        if debited!=slot or index>=len(spend["args"]) or model.val(spend["args"][index])!=holder:
                            continue
                        if not feasible_payment(model,pay,src,holder,amount,read,spend,branch,issues):
                            continue
                        proof=dict(entry=row["entry"],creation=target["creation"],getter=links["methods"][key]["definition"],
                                   read=read["at"],consume=spend["at"],clear=clear_at,payment=pay["at"])
                        proofs.setdefault(identity[:2],{}).setdefault(slot,[]).append(proof)
    return proofs

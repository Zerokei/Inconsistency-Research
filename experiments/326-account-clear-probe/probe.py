"""A candidate account-debit observation inside one complete, side-effect-limited call."""
import re
from scanner.authorization.graph import Graph
from scanner.authorization.terms import FALSE

def observations(model):
    ir=model.ir
    if ir["limits"]["truncated"] or model.root_end is None or ir["unknown"]:
        return
    effects=[e for e in ir["effects"] if e["k"]!="event"]
    if len(effects)!=2 or any(e.get("conditional") or e.get("caught") or e["k"]!="state_write" or e["f"]!=1 for e in effects):
        return
    clear,total=effects
    if clear["op"] not in ("set","delete") or (clear["op"]=="set" and model.val(clear.get("value"))!="0"):
        return
    slot=clear["slot"]
    keys=model.keys(clear)
    if len(slot["seg"])!=1 or len(keys)!=1 or keys[0][0]!="address" or not re.fullmatch(r"mapping\(address => uint\d*\)",slot["type"]):
        return
    holder=keys[0][1]
    old=ir["frames"][1]["out"]
    if not old or total.get("delta")!=old or total["op"]!="subtract" or total["c"]!=clear["c"]:
        return
    scalar=total["slot"]
    if scalar["owner"]!=slot["owner"] or scalar["seg"] or not re.fullmatch(r"uint\d*",scalar["type"]):
        return
    prev=ir["values"][old]
    resource=f"R{slot['id']}"
    if prev.get("imprecise") or prev.get("d")!=slot["id"] or prev["k"]!="index" or model.val(old)!=f"{resource}[{holder}]":
        return
    graph=Graph(model,clear,[resource],holder)
    graph.path.append(graph.predicate((">",model.val(old),"0")))
    permission=model.authority("U")
    if permission!=FALSE:
        graph.basis("chooser","U","role check",permission)
    graph.basis("object","U","own balance")
    graph.basis("chooser","U","consumed allowance",model.allowance(holder,model.val(old)))
    yield clear,graph

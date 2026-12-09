"""Join a pool selected by a caller-controlled factory to an observer's account-indexed write."""
from collections import defaultdict
import re

from .graph import Graph
from .influence import derived, operand
from .payees import AutoFunding
from .terms import atoms, both, path

# An address-keyed account credit also indexed by a protocol-derived object.
# Preserve the actual token coordinates and require an independent registry check.
KEY = re.compile(r"R\d+\[([\w.]+\((R\d+),(A\d+),(A\d+)\))\]")


def summaries(data):
    out = defaultdict(list)
    for row in data["rows"]:
        ir = row.get("ir")
        if not ir or not any(w.get("op")=="add" and len(w.get("slot",{}).get("seg",[]))>=3 for w in ir["effects"]):
            continue
        m = AutoFunding(ir,row["entry"],data["state"],{})
        for w in m.writes:
            if w["op"]!="add":
                continue
            keys = m.keys(w)
            if len(keys)!=2 or not keys[1][0].startswith("address") or not re.fullmatch(r"A\d+",keys[1][1]):
                continue
            found = KEY.fullmatch(keys[0][1])
            if not found:
                continue
            derived,factory,a,b = found.groups()
            for i in w["c"]:
                for cond in atoms(m.guards[i]):
                    if cond[0] not in ("=","distinct") or derived not in cond[1:]:
                        continue
                    recorded = cond[2] if cond[1]==derived else cond[1]
                    if derived not in recorded or not recorded.endswith(".pair"):
                        continue
                    summary = (m,w,derived,recorded,factory,int(a[1:]),int(b[1:]),int(keys[1][1][1:]))
                    out[row["entry"]["signature"]].append(summary)
    return out


def joined(model, summaries_by_sig, instance):
    calls = [e for e in model.own if e["k"]=="external_call"]
    returns = {f"return:frame:{k['f']}": k for k in calls if model.frames[k["f"]]["n"]=="getPair(address,address)"}
    unresolved = []
    for notify in calls:
        frame = model.frames[notify["f"]]
        matches = summaries_by_sig.get(frame["n"], ())
        field = model.values[notify["target"]].get("d")
        if not matches or str(field) not in model.state:
            continue
        member = model.state[str(field)]["name"]
        mapped = {h["instance"] for h in instance.get("hosts",[]) if h["contract"]==model.entry["host"]
                  and h["source"]==model.entry["host_file"]}
        resolutions = {host: {(r["target_code"]["source"],r["target_code"]["contract"]) for r in instance.get("reads",[])
                              if r.get("instance")==host and r.get("member")==member and r.get("kind") in ("immutable","storage")
                              and r.get("target_code") and r["status"]=="known"} for host in mapped}
        codes = set.intersection(*resolutions.values()) if resolutions and all(len(v)==1 for v in resolutions.values()) else set()
        for observer,w,market_key,recorded,_,a,b,acct in matches:
            if max(a,b,acct)>=len(frame["args"]):
                continue
            for trade in calls:
                receiver = model.values[trade["target"]]
                lookups = [returns[o] for o in receiver.get("o",()) if o in returns]
                if len(lookups)!=1 or model.frames[trade["f"]]["p"]!=frame["p"]:
                    continue
                lookup = lookups[0]
                if (lookup["args"] != [frame["args"][a],frame["args"][b]] or
                    not model.actor(model.val(lookup["target"]))):
                    continue
                if (observer.entry["host_file"],observer.entry["host"]) not in codes or len(codes)!=1:
                    issue = f"未绑定的外部实例 {member} · {frame['n']}"
                    if issue not in unresolved:
                        unresolved.append(issue)
                    continue
                values = {f"A{i}":model.val(v) for i,v in enumerate(frame["args"])}
                values.update(S=model.val(notify["target"]),U=model.val(frame["sender"]))
                def sub(s):
                    return re.sub(r"\b(?:A\d+|S|U)\b",lambda hit:values.get(hit[0],hit[0]),s)
                def remap(f):
                    op,*args = f
                    if op=="g":
                        return remap(observer.guards[args[0]])
                    return (op,*(remap(x) if isinstance(x,tuple) else sub(x) if isinstance(x,str) else x for x in args))
                scope=[values["S"],values[f"A{acct}"],values[f"A{a}"],values[f"A{b}"]]
                for kind,obj in (("executed market", model.val(trade["target"])),("registered market",sub(recorded))):
                    g=Graph(model,trade,scope,obj)
                    refs = [lookup['target'],*lookup['args']] if kind=='executed market' else [frame['args'][a],frame['args'][b]]
                    derived(g,trade,kind,[item for ref in refs for item in operand(model,ref)],
                            [lookup['at'],trade['at'],notify['at'],w['at']])
                    g.path.append(g.predicate(path(notify["c"])))
                    g.path.append(g.predicate(remap(observer.guards_for(w))))
                    g.designated("object",sub(market_key),"observer ledger key",role="target",sites=[w["at"]])
                    yield ("C2",kind,{**trade,"at":w["at"]},g)
    model.link_issues = unresolved

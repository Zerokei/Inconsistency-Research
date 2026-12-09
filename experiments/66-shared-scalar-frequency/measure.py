"""Measure prevalence on the frozen corpus. Outputs counts, not a ranked target list."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import re

from cohort import HERE, ROOT, dump, focal, read

METRICS = ("entries","mutable","direct","reachable","chosen","nomod","simple")
# Known outcomes used only after extraction. These name the GT's own field, not incidental writes.
TARGETS = {
    "WellUpgradeable":({"upgradeTo","upgradeToAndCall"},{"_IMPLEMENTATION_SLOT"}),
    "BurnFlashStakeDeposit":({"parameterize"},{"params.user","params.asset","params.amount"}),
    "FeeSplitter":({"setCurves"},{"curves"}), "AISPACE":({"setSwapPairs"},{"Pairs"}),
    "AurumNodePool":({"changeNodePrice","changeRewardPerNode"},{"nodePrice","rewardPerDay"}),
    "Reward":({"init"},{"_mineDaliyRatio","_decimals"}),
    "SimplePriceOracle":({"setOracleData"},{"oracleData"}),
    "MintableAutoCompundRelockBonus":({"setToken"},{"configuration.stakingToken","configuration.rewardsToken"}),
    "DVM":({"init"},{"_BASE_TOKEN_","_QUOTE_TOKEN_"}),
    "EtherCartel":({"DrugDealer"},{"ceoAddress"}),"Pools":({"init"},{"VADER","ROUTER"}),
    "Utils":({"init"},{"POOLS","ROUTER"}),"Vader":({"init"},{"UTILS","rewardAddress"}),
    "Router":({"listAnchor"},{"arrayAnchors"})}

def walk(node):
    if isinstance(node,list):
        for child in node:
            yield from walk(child)
    elif isinstance(node,dict):
        if "nodeType" in node:
            yield node
        for child in node.values():
            if isinstance(child,(dict,list)):
                yield from walk(child)

def ident(node):
    return node.get("referencedDeclaration")

def scalar(node):
    t=node.get("typeDescriptions",{}).get("typeString","")
    return bool(re.fullmatch(r"(?:u?int(?:\d+)?|u?fixed(?:\d+x\d+)?|bool|address(?: payable)?|bytes(?:[1-9]|[12]\d|3[0-2])|byte|contract [\w.$]+|enum [\w.$]+)",t))

def source_choice(node, params):
    if node["nodeType"]=="Identifier":
        return ident(node) in params
    if node["nodeType"]=="MemberAccess":
        return node["memberName"]=="sender" and node["expression"].get("name")=="msg"
    if node["nodeType"]=="FunctionCall" and node.get("kind")=="typeConversion" and len(node["arguments"])==1:
        return source_choice(node["arguments"][0],params)
    return False

def facts(fn, state, definitions, fields=False):
    writes=set()
    chosen=set()
    calls=set()
    params={p["id"] for p in fn["parameters"]["parameters"]}
    def scalar_name(lhs):
        if lhs.get("nodeType")=="Identifier" and ident(lhs) in state:
            var=state[ident(lhs)]
            return var["name"] if scalar(var) else None
        if fields and lhs.get("nodeType")=="MemberAccess" and scalar(lhs):
            base=lhs["expression"]
            if base.get("nodeType")=="Identifier" and ident(base) in state:
                var=state[ident(base)]
                if var["typeDescriptions"]["typeString"].startswith("struct "):
                    return var["name"]+"."+lhs["memberName"]
        return None
    def inspect_write(lhs, inherited_choice=False):
        if lhs.get("nodeType")=="TupleExpression":
            for item in lhs["components"]:
                if item:
                    inspect_write(item)
        name=scalar_name(lhs)
        if name:
            writes.add(name)
            if inherited_choice:
                chosen.add(name)
    for node in walk(fn["body"]):
        kind=node["nodeType"]
        if kind=="Assignment":
            rhs=node["rightHandSide"]
            inspect_write(node["leftHandSide"],node["operator"]=="=" and source_choice(rhs,params))
        elif kind=="UnaryOperation" and node["operator"] in {"++","--","delete"}:
            inspect_write(node["subExpression"])
        elif kind=="FunctionCall":
            expr=node["expression"]
            target=ident(expr)
            if target in definitions and (expr["nodeType"]=="Identifier" or expr.get("expression",{}).get("name")=="super"):
                calls.add(target)
    for m in fn.get("modifiers",[]):
        target=ident(m["modifierName"])
        if target in definitions:
            calls.add(target)
    # Syntactically minimal writer. Exclude conditionals, modifiers, extra calls and side effects.
    def bare_assignment(stmt):
        expr=stmt.get("expression",{})
        if stmt["nodeType"]!="ExpressionStatement" or expr.get("nodeType")!="Assignment" or expr["operator"]!="=":
            return False
        left=expr["leftHandSide"]
        return scalar_name(left) and source_choice(expr["rightHandSide"],params)
    stmts=fn["body"].get("statements",[])
    simple=bool(chosen and not fn.get("modifiers") and stmts and all(map(bare_assignment,stmts)))
    return writes,chosen,calls,simple

def extract(unit, cache, fields=False):
    ast=read(cache/(unit["sha"]+".json"))
    contracts=[n for n in ast["nodes"] if n["nodeType"]=="ContractDefinition"]
    state={v["id"]:v for c in contracts for v in c["nodes"] if v.get("stateVariable")}
    definitions={f["id"]:f for c in contracts for f in c["nodes"]
        if f["nodeType"] in {"FunctionDefinition","ModifierDefinition"} and f.get("body")}
    direct={i:facts(f,state,definitions,fields) for i,f in definitions.items()}
    allwrites={i:set(v[0]) for i,v in direct.items()}
    changed=True
    while changed:
        changed=False
        for i,(_,_,calls,_) in direct.items():
            old=len(allwrites[i])
            for t in calls:
                allwrites[i].update(allwrites[t])
            changed |= old!=len(allwrites[i])
    rows=[]
    src=(ROOT/unit["path"]).read_bytes()
    for c in contracts:
        if c["name"] not in unit["names"] or c.get("contractKind")!="contract":
            continue
        for f in c["nodes"]:
            if (f["nodeType"]!="FunctionDefinition" or not f.get("body")
                or f.get("kind")=="constructor" or f.get("isConstructor") or f.get("name")==c["name"]
                or f["visibility"] not in {"external","public"}):
                continue
            start,length,_=map(int,f["src"].split(":"))
            w,ch,_,simple=direct[f["id"]]
            key=f["name"] or f.get("kind","fallback")
            rows.append(dict(group=unit["group"],project=unit["project"],contract=c["name"],name=key,
                path=unit["path"],line=src.count(b"\n",0,start)+1,sha=unit["sha"],
                signature=sha256(src[start:start+length]).hexdigest(),entries=True,
                mutable=f.get("stateMutability") not in {"view","pure"} and not f.get("constant",False),
                initlike=bool(re.match(r"^(?:init|initiali[sz]e)(?:$|[A-Z_])",key)
                    or any(m["modifierName"].get("name") in {"initializer","reinitializer"} for m in f.get("modifiers",[]))),
                direct=w,reachable=allwrites[f["id"]],chosen=ch,nomod=ch if not f.get("modifiers") else set(),
                modifier_names="/".join(m["modifierName"].get("name","?") for m in f.get("modifiers",[])),
                simple=w if simple else set()))
    return rows

def counts(rows):
    return {k:sum(bool(r[k]) for r in rows) for k in METRICS}

def analyze(cache, fields=False):
    manifest=read(HERE/"manifest.json")
    # Deduplicate identical function text in same named project/contract across flattened copies.
    rows=[]
    seen=set()
    for u in manifest["units"]:
        if u["status"]!="ok":
            continue
        for r in extract(u,cache,fields):
            key=(r["project"],r["contract"],r["signature"])
            if key not in seen:
                rows.append(r)
                seen.add(key)
    result={}
    for group in ("focus","other","all"):
        sample=[r for r in rows if group=="all" or r["group"]==group]
        by_project=defaultdict(list)
        for r in sample:
            by_project[r["project"]].append(r)
        totals=counts(sample)
        by={p:counts(rs) for p,rs in sorted(by_project.items())}
        result[group]=dict(total=totals,excluding_initlike=counts([r for r in sample if not r["initlike"]]),by_project=by,projects=len(by),contracts=len({(r["project"],r["contract"]) for r in sample}))
    gt={}
    for path,name,identity in focal():
        names,targets=TARGETS[name]
        entry=[r for r in rows if r["group"]=="focus" and r["contract"]==name and r["name"] in names]
        gt[identity]=dict(contract=name,entries_observed=sorted({r["name"] for r in entry}),
            **{k:any(r[k] & targets for r in entry) for k in ("direct","reachable","chosen","nomod","simple")})
    result["focal_gt"]=gt
    # Deterministic comparison records for hand inspection. Do not treat them as clean labels.
    for tag,criterion in [("chosen",lambda r:r["chosen"]),("other_direct",lambda r:r["direct"] and not r["chosen"]),
                          ("nomod_noninit",lambda r:r["nomod"] and not r["initlike"])]:
        sample=sorted((r for r in rows if r["group"]=="other" and criterion(r)),
            key=lambda r:sha256(("exp66-v1|"+r["project"]+"|"+r["contract"]+"|"+r["signature"]).encode()).digest())[:10]
        result["review_"+tag]=[{k:r[k] for k in ("project","contract","name","path","line")} for r in sample]
    for r in rows:
        assert not r["simple"] or r["chosen"]
        assert r["chosen"]<=r["direct"]<=r["reachable"]
    if not fields:
        reviewed=read(HERE/"review38.json")
        expected={(contract,fn):label for label,items in reviewed.items()
                  for contract,names in items.items() for fn in names}
        retained=[r for r in rows if r["nomod"] and not r["initlike"]]
        assert len(retained)==len(expected)
        assert {(r["contract"],r["name"]) for r in retained}==set(expected)
        result["review_census"]=[dict(contract=r["contract"],function=r["name"],group=r["group"],
            path=r["path"],line=r["line"],judgment=expected[r["contract"],r["name"]]) for r in retained]
        result["other_modifiers_on_noninit_chosen"]=Counter(r["modifier_names"] for r in rows
            if r["chosen"] and not r["nomod"] and not r["initlike"])
    dump(HERE/("counts-fields.json" if fields else "counts.json"),result)
    for group in ("focus","other","all"):
        print(group,result[group]["projects"],result[group]["contracts"],result[group]["total"])
    print("GT", {k:sum(v[k] for v in gt.values()) for k in ("direct","reachable","chosen","simple")})
    print("missing GT entries",[k for k,v in gt.items() if not v["entries_observed"]])

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("cache",type=Path)
    parser.add_argument("--fields",action="store_true")
    args=parser.parse_args()
    analyze(args.cache,args.fields)

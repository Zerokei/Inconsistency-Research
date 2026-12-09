"""Replay the paired panel from typed ASTs, frozen IR and model receipts; run fresh Z3."""
import argparse
from collections import Counter
from functools import lru_cache
import json
import zipfile
from pack import BASE, HERE, prepare, put, read, sha, source_bytes, wire
import sys
sys.path.insert(0,str(HERE.parent/"314-role-graph-local-account-index"))
from local_accounts import Projection
from solve import Program
from run import CACHE, one_compile

def walk(node):
    if isinstance(node,dict):
        if "nodeType" in node:
            yield node
        for child in node.values():
            yield from walk(child)
    elif isinstance(node,list):
        for item in node:
            yield from walk(item)

def span(n):
    start,length,_=map(int,n["src"].split(":"))
    return start,start+length

@lru_cache(maxsize=6)
def ast_source(job,unit,digest):
    dest=CACHE/(digest+".json.gz")
    if not dest.is_file():
        CACHE.mkdir(parents=True,exist_ok=True)
        one_compile(job,read(BASE/"inputs.json.gz")[job]["profiles"][0],"317")
    import gzip
    data=gzip.decompress(dest.read_bytes())
    assert sha(data)==digest
    return json.loads(data)[unit]["ast"]

def restore_append(ir,group,site,raw):
    """Only direct address-indexed array.push with a straight-line successor.
    Both statements must be siblings. Use the successor's pre-state path, never
    the post-state of a conditional or of a potentially reverting external call.
    """
    file,lo=site["file"],site["line"]
    ast=ast_source(site["job"],file,group["ast_sha256"])
    for block in walk(ast):
        stmts=block.get("statements",[])
        for stmt,following in zip(stmts,stmts[1:]):
            start,end=span(stmt)
            if raw.count(b"\n",0,start)+1!=lo: continue
            expr=stmt.get("expression",{})
            member=expr.get("expression",{})
            if expr.get("nodeType")!="FunctionCall" or member.get("memberName")!="push": continue
            base=member["expression"]
            key=base["indexExpression"]
            assert key["typeDescriptions"]["typeString"]=="address"
            decl=base["baseExpression"]["referencedDeclaration"]
            state=group["state"][str(decl)]
            assert following.get("expression",{}).get("nodeType")=="Assignment"
            assert not any(n["nodeType"]=="FunctionCall" for n in walk(following))
            s,t=span(following)
            successor,=[e for e in ir["effects"] if "slot" in e and e["at"][0]==file and s<=e["at"][3]<t]
            assert not successor.get("conditional") and not successor.get("caught")
            frame=ir["frames"][successor["f"]]
            a,b=span(key)
            source=raw[a:b].decode()
            if source=="msg.sender":
                value=frame["sender"]
            elif key.get("name") in frame["formals"]:
                value=frame["args"][frame["formals"].index(key["name"])]
            else:
                value=len(ir["values"])
                origins=sorted({"state:"+str(n["referencedDeclaration"]) for n in walk(key)
                    if str(n.get("referencedDeclaration")) in group["state"]})
                ir["values"].append(dict(k="index",s=source,o=origins))
            effect=dict(i=successor["i"]-0.5,k="storage_write",op="add",f=successor["f"],c=successor["c"],
                slot=dict(id=decl,name=state["name"],owner=state["owner"],type=state["type"],seg=[["address",value]]),
                at=[file,lo,raw.count(b"\n",0,end-1)+1,start,end],ledger=None)
            # The payload is a struct. No one of its numeric fields is assumed to be the funded amount.
            ir["effects"].insert(ir["effects"].index(successor),effect)
            return effect
    raise ValueError(f"No supported append at {file}:{lo}")

class Enabled(Projection):
    candidate=None
    def eligible_ledger(self,e):
        return e is self.candidate or super().eligible_ledger(e)

def solve_site(model,site,compiler):
    claims=[q for q in model.queries(compiler) if q["family"]=="E3" and q["kind"]=="ledger_credit"
            and q["at"][:2]==[site["file"],site["line"]]]
    if not claims: return dict(verdict="no_obligation")
    q,=claims
    solver=Program(model)
    solver.question(q)
    smt,answers,_=solver.run()
    (_,feasible,gap),=answers
    assert feasible=="sat" and gap in ("sat","unsat")
    return dict(verdict="risk" if gap=="sat" else "no_risk",operands=q["operands"],checks=[feasible,gap],
                formula=[q["assume"],q["allowed"]],smt_sha256=sha(smt))

def main():
    prepare()
    sites=read(HERE/"sites.json")
    refs=read(HERE/"reference.json")
    assert len(sites)==len(refs)
    profiles=read(BASE/"inputs.json.gz")
    rows=[]
    with zipfile.ZipFile(HERE.parent/"315-role-graph-regression"/"ir.zip") as z:
        for i,site in enumerate(sites):
            job=site["job"]
            profile=profiles[job]["profiles"][0]
            graph=read(BASE/"runs"/job/"01-graph.json.gz")
            (g,e),=[(g,e) for g in graph["groups"] for e in g["entries"] if e["host"]==site["host"] and
                    e["host_file"]==site["file"] and e["signature"].split("(")[0]==site["entry"]]
            assert e["codegen"]
            raw=z.read(e["ir"]); assert sha(raw)==e["ir"]
            ir=json.loads(raw)
            compiler=profile["compiler"]["version"]
            def measure(cls,enable=None):
                m=cls(ir,e,g["state"])
                m.candidate=enable
                return solve_site(m,site,compiler)
            baseline=measure(Projection)
            writes=[w for w in ir["effects"] if "slot" in w and w["at"][:2]==[site["file"],site["line"]]]
            target,=writes or [restore_append(ir,g,site,source_bytes(site["source_sha256"]))]
            static=measure(Projection)
            row=dict(index=i+1,source=site["source_sha256"],ir=e["ir"],entry=e["signature"],
                     file=site["file"],line=site["line"],recovered_append=not writes,baseline=baseline,static=static)
            for tier in ("write","slice"):
                key=site[tier]; receipt=read(HERE/"receipts"/(key+".json"))
                assert receipt["request_sha256"]==key
                out=receipt["response"]
                answer=out["answers"]["credit"]["choice"]
                assert answer in ("yes","no")
                row[tier]=dict(answer=answer,model=out["model"],
                    **(measure(Enabled,target) if answer=="yes" else static))
            rows.append(row)
    stats={}
    for arm in ("baseline","static","write","slice"):
        hit={root for r,(root,_,_) in zip(rows,refs) if root in (13,31) and r[arm]["verdict"]=="risk"}
        legal=[r for r,(root,_,_) in zip(rows,refs) if root is None]
        stats[arm]=dict(gt=sorted(hit),legal_writes=len(legal),
            fp=[r["index"] for r in legal if r[arm]["verdict"]=="risk"],
            fp_entries=sorted({r["file"]+"::"+r["entry"] for r in legal if r[arm]["verdict"]=="risk"}),
            legal_status=dict(Counter(r[arm]["verdict"] for r in legal)))
        if arm in ("write","slice"):
            stats[arm]["semantic_errors"]=[r["index"] for r,(_,credit,_) in zip(rows,refs)
                                          if (r[arm]["answer"]=="yes")!=credit]
    return dict(stats=stats,rows=rows)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--freeze",action="store_true")
    args=p.parse_args()
    result=main()
    if args.freeze: put(HERE/"results.json",result)
    else: assert json.loads(wire(result))==read(HERE/"results.json")
    print(json.dumps(result["stats"],ensure_ascii=False,indent=2))

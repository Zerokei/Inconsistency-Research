"""Keep ordinary operational entitlements distinct from the direct service's obligations."""
from pathlib import Path
import json
import sys
HERE=Path(__file__).resolve().parent
P164=HERE.parent/"164-receiver-asserted-state"
sys.path.insert(0,str(P164))
import rule
api=rule.api


def prepare(packet,tests,claims,facts):
    raw=rule.request(packet,tests,claims,facts)
    if raw is None:
        return None
    obj=json.loads(raw)
    _,lines,_=rule.context(packet,tests,claims,facts)
    source_ids=[e["id"] for e in packet["evidence"]]
    schema=obj["text"]["format"]["schema"]["properties"]
    test_ref={"type":"string","enum":["",*lines]}
    for k,v in list(schema.items()):
        if k.startswith("p"):
            v["properties"]["test_line"]=test_ref
            continue
        item=rule.taint.record(dict(value={"type":"string","enum":["yes","no","unknown"]},
                                    source_id={"type":"string","enum":source_ids},reason={"type":"string"}))
        schema[k]=rule.taint.record(dict(normal_due=item,direct_due=item,direct_skips=item,test_line=test_ref))
    if any(k.startswith("d") for k in claims):
        obj["instructions"] += "\n" + (HERE/"prompt.txt").read_text()
    return api.encode(obj)


def duty_answer(value,p,lines):
    axes=("normal_due","direct_due","direct_skips")
    if set(value) != {*axes,"test_line"} or value["test_line"] not in lines:
        raise ValueError("Missing scope or ordinary test reference")
    for k in axes:
        a=value[k]
        if set(a)!={"value","source_id","reason"} or a["value"] not in ("yes","no","unknown"):
            raise ValueError("Invalid axis for "+k)
        if a["source_id"] not in {e["id"] for e in p["evidence"]} or not isinstance(a["reason"],str) or not a["reason"].strip():
            raise ValueError("Missing rationale or source")
    established=all(value[k]["value"]=="yes" for k in axes)
    return {**value,"basis":"established" if established else "inconclusive","state_assertion":""}


def inspect(packet,tests,claims,facts,directory,live=False):
    raw=prepare(packet,tests,claims,facts)
    if raw is None:
        return []
    _,lines,refs=rule.context(packet,tests,claims,facts)
    digest=api.sha(raw)
    checks=[]
    for slot in ("first","repeat"):
        api.HERE=directory
        receipt=api.request(digest,slot,raw,not live)
        c=dict(slot=slot,sha256=digest,status=receipt["status"],answer={},errors={})
        if c["status"]=="completed":
            answer=receipt["answer"]
            if not isinstance(answer,dict) or set(answer)!=set(claims):
                c.update(status="invalid_answer",errors={"request":"Mismatched effect set"})
            else:
                for k,v in answer.items():
                    try:
                        c["answer"][k]=duty_answer(v,packet,lines) if k.startswith("d") else rule.check_claim(v,packet,lines,refs[k])
                    except (TypeError,KeyError,ValueError) as err:
                        c["errors"][k]=str(err)
                if c["errors"]:
                    c["status"]="partial_answer" if c["answer"] else "invalid_answer"
        checks.append(c)
    return checks

"""Evaluate each claim against its business entitlement using a checked source partition."""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent / "159-receiver-storage-partition"))
from apply import api, requests_for
from review_claims import taint

BASES = ("effective", "isolated", "declaration_only", "indeterminate")
WITHDRAW = {"isolated", "declaration_only"}


def prepare(packet, primary, proof):
    previous = requests_for(packet,primary,proof)
    if previous is None:
        return None
    body, claims = previous
    obj = json.loads(body)
    obj["instructions"] = (HERE / "prompt.txt").read_text()
    ids = [e["id"] for e in packet["evidence"]]
    string = {"type":"string"}
    one = taint.record(dict(basis={"type":"string","enum":list(BASES)}, protected_object=string,
                            business_consequence=string,reason=string,
                            evidence={"type":"array","items":{"type":"string","enum":ids}},
                            witness_id={"type":"string","enum":["",*ids]},quote=string))
    obj["text"]["format"]["schema"] = taint.record({k:one for k in claims})
    return api.encode(obj), claims


def validate(answer, packet, claims):
    evidence = {e["id"]:e["source"] for e in packet["evidence"]}
    if not isinstance(answer,dict) or set(answer) != set(claims):
        raise ValueError("Mismatched effect set")
    for v in answer.values():
        if set(v) != {"basis","protected_object","business_consequence","reason","evidence","witness_id","quote"} or v["basis"] not in BASES:
            raise ValueError("Invalid assessment")
        if not all(isinstance(v[k],str) and v[k].strip() for k in ("protected_object","business_consequence","reason")):
            raise ValueError("Missing explanation")
        refs = v["evidence"]
        if not isinstance(refs,list) or not refs or any(k not in evidence for k in refs):
            raise ValueError("Unknown source reference")
        key,quote = v["witness_id"],v["quote"]
        if v["basis"] == "effective":
            if key not in refs or not isinstance(quote,str) or not quote.strip() or quote not in evidence[key]:
                raise ValueError("Missing literal entitlement witness")
            # Exclude citations located solely in comments or strings. Match offsets in
            # the original source so an expression in a comment cannot pass by itself.
            pattern = r'''//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' '''
            code = re.sub(pattern.strip(),lambda m: " " * len(m.group()),evidence[key])
            if not any(re.search(r"[a-zA-Z_$]",code[m.start():m.end()]) for m in re.finditer(re.escape(quote),evidence[key])):
                raise ValueError("Code witness contains only comments or strings")
        elif (key,quote) != ("",""):
            raise ValueError("Unexpected entitlement witness")
    return answer


def review(packet, primary, proof, directory, live=False):
    prepared = prepare(packet,primary,proof)
    result = deepcopy(primary)
    if prepared is None:
        return result,[]
    body, claims = prepared
    digest = api.sha(body)
    checks = []
    for slot in ("first","repeat"):
        api.HERE = directory
        rec = api.request(digest,slot,body,not live)
        c = dict(status=rec["status"],sha256=digest)
        if c["status"] == "completed":
            try:
                c["answer"] = validate(rec["answer"],packet,claims)
            except (TypeError,KeyError,ValueError) as err:
                c.update(status="invalid_answer",error=str(err))
        checks.append(c)
    for k in claims:
        judgments = [c.get("answer",{}).get(k,{}).get("basis") for c in checks]
        if all(j in WITHDRAW for j in judgments):
            effect = result["effects"][int(k[1:])]
            excluded = all(j == "isolated" for j in judgments)
            effect.update(original_verdict=effect["verdict"],original_authority_basis=effect["authority_basis"],
                          verdict="excluded" if excluded else "unresolved",
                          authority_basis="no_source_gap" if excluded else "undetermined")
    return result,checks

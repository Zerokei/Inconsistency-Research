"""Review anonymized first-stage effect propositions against the same neutral packet."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"148-receiver-origin-authority"))
from detector import api, taint


def propositions(answer):
    return {f"p{i}": effect["effect"] for i,effect in enumerate(answer["effects"])
            if effect["verdict"] == "confirmed"}


def request(packet, claims):
    ids = [e["id"] for e in packet["evidence"]]
    one = taint.record({"judgment":{"type":"string","enum":["supported","refuted","open"]},
                        "reason":{"type":"string"},
                        "evidence":{"type":"array","items":{"type":"string","enum":ids}}})
    schema = taint.record({key:one for key in claims})
    context = {"packet":packet,"propositions":claims}
    cfg = {"model":"gpt-6-luna","effort":"high","max_output_tokens":10_000}
    return api.encode(api.payload(context,(HERE/"prompt.txt").read_text(),cfg,schema))


def validate(answer, packet, claims):
    if not isinstance(answer,dict) or set(answer) != set(claims):
        raise ValueError("Claim set mismatch")
    available = {e["id"] for e in packet["evidence"]}
    for row in answer.values():
        if set(row) != {"judgment","reason","evidence"} or row["judgment"] not in {"supported","refuted","open"}:
            raise ValueError("Invalid judgment")
        if not isinstance(row["reason"],str) or not row["reason"].strip():
            raise ValueError("Missing reason")
        refs = row["evidence"]
        if not isinstance(refs,list) or not refs or any(ref not in available for ref in refs):
            raise ValueError("Invalid evidence")
    return answer


def review(packet, claims, live=False, directory=HERE):
    if not claims:
        return {"status":"not_applicable","answer":{}}
    body = request(packet,claims)
    api.HERE = directory
    rec = api.request(api.sha(body),"review",body,not live)
    result = {"status":rec["status"],"request_sha256":api.sha(body)}
    if rec["status"] == "completed":
        try:
            result["answer"] = validate(rec["answer"],packet,claims)
        except (ValueError,TypeError,KeyError) as exc:
            result.update(status="invalid_answer",error=str(exc))
    return result

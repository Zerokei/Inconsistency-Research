"""Paired classifications of historical claims using version-bound normal test excerpts."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
sys.path.insert(0,str(EX / "162-receiver-partition-pending"))
from policy import apply as apply_partition
from rights import api, taint

BASES = ("established","contradicted","entitlement_unestablished","inconclusive")


def bind(packet, book):
    row = book["bindings"].get(packet["id"])
    if row is None:
        return []
    entries = [e for e in packet["evidence"] if "receiver_entry" in e["roles"]]
    if len(entries) != 1 or api.sha(entries[0]["source"].encode()) != row["body_sha256"]:
        raise ValueError("Receiver implementation differs")
    excerpts = []
    for suite in row["test_suites"]:
        for e in book["passages"][suite]:
            if api.sha(e["source"].encode()) != book["metadata"][e["id"]]["excerpt_sha256"]:
                raise ValueError("Normal test excerpt changed")
            excerpts.append({"id":f"test-{len(excerpts)+1:02d}", "source":e["source"]})
    return excerpts


def claims_for(current, duties):
    claims = {}
    for i,e in enumerate(current["effects"]):
        if e["verdict"] == "confirmed":
            claims[f"p{i}"] = {k:e[k] for k in ("effect","obligation","entry_difference","conditions_or_gaps")}
    if duties is not None:
        for o in duties["upstream_obligations"]:
            i = o["effect_index"]
            e = duties["effects"][i]
            if e["verdict"] == "unresolved":
                claims[f"d{i}"] = dict(effect=e["effect"],obligation=o["condition_and_duty"],holder=o["holder"])
    return claims


def request(packet, examples, claims):
    if not examples or not claims:
        return None
    ids = [e["id"] for e in packet["evidence"]]
    tests = [e["id"] for e in examples]
    string = {"type":"string"}
    item = taint.record(dict(basis={"type":"string","enum":list(BASES)},terse_reason=string,tested_scope=string,
                             source_id={"type":"string","enum":ids},test_id={"type":"string","enum":["",*tests]},quote=string))
    schema = taint.record({k:item for k in claims})
    return api.encode(api.payload(dict(packet=packet,examples=examples,claims=claims),(HERE/"prompt.txt").read_text(),
                      {"model":"gpt-6-luna","effort":"high","max_output_tokens":10000},schema))


def validate(answer, packet, examples, claims):
    available = {e["id"] for e in packet["evidence"]}
    texts = {e["id"]:e["source"] for e in examples}
    if not isinstance(answer,dict) or set(answer) != set(claims):
        raise ValueError("Claim set changed")
    for value in answer.values():
        if set(value) != {"basis","terse_reason","tested_scope","source_id","test_id","quote"} or value["basis"] not in BASES:
            raise ValueError("Invalid assessment")
        if value["source_id"] not in available or not all(isinstance(value[k],str) and value[k].strip() for k in ("terse_reason","tested_scope")):
            raise ValueError("Missing source or scope")
        key, quote = value["test_id"],value["quote"]
        if value["basis"] == "inconclusive" and (key,quote) == ("",""):
            continue
        if key not in texts or not isinstance(quote,str) or not quote.strip() or quote not in texts[key]:
            raise ValueError("Invalid test citation")
    return answer


def classify(packet, examples, claims, directory, live=False):
    body = request(packet,examples,claims)
    if body is None:
        return []
    digest = api.sha(body)
    checks = []
    for slot in ("first","repeat"):
        api.HERE = directory
        receipt = api.request(digest,slot,body,not live)
        row = dict(slot=slot,sha256=digest,status=receipt["status"])
        if row["status"] == "completed":
            try:
                row["answer"] = validate(receipt["answer"],packet,examples,claims)
            except (KeyError,TypeError,ValueError) as err:
                row.update(status="invalid_answer",error=str(err))
        checks.append(row)
    return checks


def actions(claims, checks):
    if len(checks) != 2 or any(c["status"] != "completed" for c in checks):
        return {}
    changes = {}
    for key in claims:
        a,b = (c["answer"][key]["basis"] for c in checks)
        if key.startswith("d") and a == b == "established":
            changes[key] = "promote"
        if key.startswith("p") and a == b and a in ("contradicted","entitlement_unestablished"):
            changes[key] = "exclude" if a == "contradicted" else "manual"
    return changes

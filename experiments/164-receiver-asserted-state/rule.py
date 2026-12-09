"""Only downgrade a confirmed effect if a cited assertion observes one of its named fields."""
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / "163-receiver-normal-tests"
sys.path.insert(0,str(PREV))
from review import BASES,api,taint


def context(packet, tests, claims, facts):
    if not tests or not claims:
        return None
    lines = {}
    pages = []
    for example in tests:
        section = []
        for i,line in enumerate(example["source"].splitlines(),1):
            key = f'{example["id"]}/{i}'
            if line.strip():
                lines[key] = line
                section.append(f"{key} {line}")
        pages.append("\n".join(section))
    state_refs = {}
    for key,c in claims.items():
        identifiers = set(re.findall(r"[a-zA-Z_$][a-zA-Z0-9_$]*",c["effect"]))
        matches = {}
        for page,reads in facts.items():
            for r in reads:
                if r["field"] in identifiers or r["getter"] in identifiers:
                    ref = f'{page}/{r["relative_line"]}'
                    if ref not in lines:
                        raise ValueError("Observation outside test")
                    matches[ref] = r["field"]
        state_refs[key] = matches
    return pages,lines,state_refs


def request(packet, tests, claims, facts):
    evidence = context(packet,tests,claims,facts)
    if not evidence:
        return None
    pages,lines,refs = evidence
    source_ids=[e["id"] for e in packet["evidence"]]
    schema = {}
    for key in claims:
        schema[key] = taint.record(dict(
            basis={"type":"string","enum":list(BASES)},
            reason={"type":"string"},tested_scope={"type":"string"},
            source_id={"type":"string","enum":source_ids},
            test_line={"type":"string"},state_assertion={"type":"string","enum":["",*refs[key]]}))
    prompt = (HERE/"prompt.txt").read_text()
    return api.encode(api.payload(dict(packet=packet,ordinary_test_source=pages,claims=claims,
                      assertions_reading_a_named_field=refs),prompt,dict(model="gpt-6-luna",effort="high",max_output_tokens=10000),
                      taint.record(schema)))


def check_claim(row,packet,lines,refs):
    if set(row) != {"basis","reason","tested_scope","source_id","test_line","state_assertion"} or row["basis"] not in BASES:
        raise ValueError("Invalid assessment")
    if not all(isinstance(row[k],str) and row[k].strip() for k in ("reason","tested_scope")):
        raise ValueError("Missing rationale")
    if row["source_id"] not in {e["id"] for e in packet["evidence"]}:
        raise ValueError("Unknown production reference")
    if row["test_line"] not in lines and not (row["basis"]=="inconclusive" and row["test_line"]==""):
        raise ValueError("Unknown test line")
    if row["state_assertion"] and row["state_assertion"] not in refs:
        raise ValueError("Unbound assert reference")
    return row


def classify(packet,tests,claims,facts,directory,live):
    prepared = request(packet,tests,claims,facts)
    if prepared is None:
        return []
    _,lines,refs = context(packet,tests,claims,facts)
    digest = api.sha(prepared)
    checks = []
    for slot in ("first","repeat"):
        api.HERE = directory
        receipt = api.request(digest,slot,prepared,not live)
        c = dict(slot=slot,sha256=digest,status=receipt["status"],answer={},errors={})
        if c["status"] == "completed":
            answer=receipt["answer"]
            if not isinstance(answer,dict) or set(answer) != set(claims):
                c.update(status="invalid_answer",errors={"request":"Invalid effect set"})
            else:
                for k,row in answer.items():
                    try:
                        c["answer"][k] = check_claim(row,packet,lines,refs[k])
                    except (KeyError,TypeError,ValueError) as exc:
                        c["errors"][k] = str(exc)
                if c["errors"]:
                    c["status"] = "partial_answer" if c["answer"] else "invalid_answer"
        checks.append(c)
    return checks


def actions(claims,checks,guard=True):
    changes = {}
    if len(checks) != 2:
        return changes
    for k in claims:
        pair = [c["answer"].get(k) for c in checks]
        if not all(pair) or pair[0]["basis"] != pair[1]["basis"]:
            continue
        basis = pair[0]["basis"]
        if k.startswith("d") and basis=="established":
            changes[k]="promote"
        elif k.startswith("p") and basis in ("entitlement_unestablished","contradicted"):
            if not guard or all(r["state_assertion"] for r in pair):
                changes[k]="manual" if basis=="entitlement_unestablished" else "exclude"
    return changes

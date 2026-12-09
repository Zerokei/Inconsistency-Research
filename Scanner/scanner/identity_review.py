import json
from collections import Counter
VERDICTS=("confirmed","refuted","unresolved")
def obj(properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def request(manifest, prompt, task):
    string = {"type": "string"}
    ref = obj({"file": string, "line": {"type": "integer"}})
    row = obj({"id": {"type": "string", "enum": [p["id"] for p in task["parameters"]]},
               "verdict": {"type": "string", "enum": list(VERDICTS)}, "reason": string,
               "source_refs": {"type": "array", "items": ref}})
    return {"model": manifest["model"], "reasoning": {"effort": manifest["effort"]},
            "tools": [], "store": False, "max_output_tokens": manifest["max_output_tokens"],
            "instructions": prompt, "input": json.dumps(task, ensure_ascii=False),
            "text": {"format": {"type": "json_schema", "strict": True, "name": "entry_review",
                                "schema": obj({"decisions": {"type": "array", "items": row}})}}}


def summarize(task, decisions):
    params = {p["id"]: p for p in task["parameters"]}
    if not params:
        raise ValueError("Empty entry")
    visible = {(d["file"], int(s.split()[0])) for d in task["documents"] for s in d["lines"]}
    counts = Counter(row["id"] for row in decisions)
    if counts.keys() - params.keys():
        raise ValueError("Foreign parameter ID")
    valid = {}
    for row in decisions:
        key = row["id"]
        p = params[key]
        locations = {s["line"] for s in p["sites"]}
        for s in p["sites"]:
            for obs in s["observations"]:
                locations.update(obs["evidence_lines"])
        for seq in p["sequence_context"]:
            locations.update([seq["later_line"], *seq["earlier_lines"]])
        refs = row["source_refs"]
        if (counts[key] == 1 and row["verdict"] in VERDICTS and row["reason"].strip()
                and all(type(r["line"]) is int and (r["file"], r["line"]) in visible for r in refs)
                and any(r["file"] == p["file"] and r["line"] in locations for r in refs)):
            valid[key] = {"address": p["address"], **row}
    missing = sorted(params.keys() - valid.keys())
    verdicts = {r["verdict"] for r in valid.values()}
    if "confirmed" in verdicts:
        status = "confirmed"
    elif missing:
        status = "incomplete"
    elif verdicts == {"refuted"}:
        status = "refuted"
    else:
        status = "unresolved"
    return {"entry_verdict": status, "complete": not missing, "incomplete_ids": missing,
            "parameters": valid}



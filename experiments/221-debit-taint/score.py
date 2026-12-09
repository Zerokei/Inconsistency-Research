"""Verify the original wire requests and score post-run, effect-specific adjudications."""
import argparse
from collections import Counter
import json

from prepare_batch import HERE, QUEUE, bind, digest, encode, read


def receipt(task, packet, manifest):
    record = read(HERE / "receipts" / f"{task}.json")
    schema = dict(type="object", properties={"verdict": {"type": "string", "enum": ["confirmed", "refuted", "unresolved"]},
                  **{k: {"type": "string"} for k in ("address_role", "effect", "authorization", "legal_explanation", "missing")},
                  "source_lines": {"type": "array", "items": {"type": "integer"}}})
    schema.update(required=list(schema["properties"]), additionalProperties=False)
    body = dict(model=manifest["model"], reasoning={"effort": manifest["effort"]}, tools=[], store=False,
                max_output_tokens=manifest["max_output_tokens"], instructions=(HERE / "prompt.txt").read_text(),
                input=json.dumps(packet, ensure_ascii=False),
                text={"format": {"type": "json_schema", "name": "taint_review", "strict": True, "schema": schema}})
    bind(record["request_sha256"] == digest(json.dumps(body, ensure_ascii=False).encode()), "request hash")
    if record["status"] != "completed":
        return record["status"], {}, []
    response = record["response"]
    outputs = [p["text"] for item in response["output"] for p in item.get("content", []) if p["type"] == "output_text"]
    bind(len(outputs) == 1 and response["status"] == "completed", "reply integrity")
    verdict = json.loads(outputs[0])
    bind(set(verdict) == set(schema["properties"]) and verdict["verdict"] in ("confirmed", "refuted", "unresolved"), "reply schema")
    visible = {int(s.split()[0]) for doc in packet["documents"] for s in doc["lines"]}
    return verdict["verdict"], verdict, sorted(set(verdict["source_lines"]) - visible)


def main(inspect, freeze):
    m = read(HERE / "manifest.json")
    for name, key in (("inputs.json", "tasks_sha256"), ("inventory.json", "inventory_sha256"), ("prompt.txt", "prompt_sha256")):
        bind(digest((HERE / name).read_bytes()) == m[key], name)
    tasks = read(HERE / "inputs.json")
    inv = read(HERE / "inventory.json")
    bind({s["task"] for s in inv if s["task"]} == set(tasks), "inventory-to-request coverage")
    if not inspect:
        bind({p.stem for p in (HERE / "receipts").glob("*.json") if not p.name.endswith(".before-turn.json")}
             == set(tasks), "receipt coverage")
    checks_file = HERE.parent / "69-token-debit-census/checks.json"
    bind(digest(checks_file.read_bytes()) == read(QUEUE / "manifest.json")["oracle_sha256"], "frozen oracle")
    checks = {(c["sha"], c["contract"], c["entry"]): c for c in read(checks_file)}
    notes = {} if inspect else read(HERE / "adjudications.json")
    rows = []
    confirmed = set()
    for s in inv:
        key = s["task"]
        c = checks.pop((s["sha256"], s["host"], s["signature"].split("(")[0]))
        row = dict(id=c["id"], role=c["kind"], host=s["host"], entry=c["entry"], subject=c["owner"],
                   candidate_count=s["candidate_count"], expected_effect_lines=c["debit_lines"], task=key)
        verdict, reply, outside = ("static_excluded", {}, [])
        if key:
            file = HERE / "receipts" / (key + ".json")
            if inspect and not file.exists():
                verdict = "not_started"
            else:
                verdict, reply, outside = receipt(key, tasks[key], m)
        row.update(verdict=verdict, citations_outside_packet=outside)
        if inspect:
            print(c["id"], c["kind"], s["host"], c["entry"], key, verdict,
                  json.dumps(reply, ensure_ascii=False), "unseen citations", outside)
            continue
        bind(verdict not in ("started", "not_started"), "unfinished receipt")
        if verdict == "confirmed":
            confirmed.add(key)
            note = notes[key]
            bind(note["decision"] in ("target", "false_positive", "other_tp", "pending") and note["rationale"], "adjudication")
            bind(note["decision"] != "target" or c["kind"] == "gt", "target outside frozen scope")
            row.update(adjudication=note["decision"])
        rows.append(row)
    if inspect:
        return
    bind(set(notes) == confirmed and not checks, "evaluation scope")
    positive = [r for r in rows if r["role"] == "gt"]
    control = [r for r in rows if r["role"] not in ("gt", "upstream")]
    hits = [r for r in positive if r.get("adjudication") == "target"]
    counts = Counter(r.get("adjudication") for r in rows)
    states = Counter(r["verdict"] for r in control)
    result = dict(registry_version=m["registry_version"], targets=sorted({r["id"] for r in positive}),
                  mechanism_hits=sorted({r["id"] for r in hits}), target_entry_count=len(positive),
                  target_entries_hit=len(hits), TP=len(hits), Other_TP=counts["other_tp"], FP=counts["false_positive"],
                  FN=len(positive)-len(hits), pending_alerts=counts["pending"], controls=len(control),
                  control_states=dict(states), control_false_positives=sum(r.get("adjudication") == "false_positive" for r in control),
                  receipt_statuses=dict(Counter(r["verdict"] for r in rows if r["task"])), rows=rows)
    out = HERE / "results.json"
    data = encode(result)
    if freeze and not out.exists():
        with out.open("xb") as f:
            f.write(data)
    bind(out.read_bytes() == data, "saved scores differ")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, ensure_ascii=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inspect", action="store_true")
    cli.add_argument("--freeze", action="store_true")
    opts = cli.parse_args()
    main(opts.inspect, opts.freeze)

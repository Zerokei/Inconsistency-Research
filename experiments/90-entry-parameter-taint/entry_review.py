"""One archived entry per request, one answer per address, one computed verdict."""
import argparse
from collections import Counter
import json
import sys
import urllib.error
import urllib.request

from builder import HERE, SOURCE, digest, verified_json

VERDICTS = ("confirmed", "refuted", "unresolved")


def packet(entry_id):
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    original = verified_json(SOURCE / "inputs.json", manifest["packets_sha256"])[entry_id]
    groups = verified_json(HERE / "groups.json", manifest["groups_sha256"])[entry_id]
    prompt = (HERE / "prompt.txt").read_bytes()
    if digest(prompt) != manifest["prompt_sha256"]:
        raise ValueError("Prompt changed")
    return manifest, prompt.decode(), {
        "question": original["question"], "entry": original["observations"]["entry"],
        "parameters": groups, "documents": original["documents"]}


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


def send_once(receipt, body):
    sys.path.insert(0, str(HERE.parent / "82-external-identity-taint"))
    from run import api_key
    req = urllib.request.Request("https://api.openai.com/v1/responses", data=body,
                                 headers={"Authorization": "Bearer " + api_key(),
                                          "Content-Type": "application/json"})
    receipt.parent.mkdir(exist_ok=True)
    record = {"request_sha256": digest(body), "status": "started"}
    with receipt.open("x") as f:
        json.dump(record, f)
    try:
        with urllib.request.urlopen(req, timeout=300) as result:
            record["response"] = json.load(result)
        record["status"] = record["response"]["status"]
    except urllib.error.HTTPError as exc:
        record.update(status="http_error", http=exc.code)
    except (OSError, ValueError) as exc:
        record.update(status="unknown", error=type(exc).__name__)
    temp = receipt.with_suffix(".tmp")
    temp.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    temp.replace(receipt)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["show", "run", "score"])
    parser.add_argument("entry_id")
    args = parser.parse_args()
    manifest, prompt, task = packet(args.entry_id)
    body = json.dumps(request(manifest, prompt, task), ensure_ascii=False).encode()
    if args.mode == "show":
        print(body.decode())
        return
    receipt = HERE / "receipts" / (args.entry_id + ".json")
    if args.mode == "run" and not receipt.exists():
        send_once(receipt, body)
    record = json.loads(receipt.read_bytes())
    if record["request_sha256"] != digest(body):
        raise ValueError("Receipt belongs to another request")
    response = record.get("response", {})
    parts = [p["text"] for msg in response.get("output", []) for p in msg.get("content", [])
             if p.get("type") == "output_text"]
    decisions = []
    if response.get("status") == "completed" and len(parts) == 1:
        decisions = json.loads(parts[0])["decisions"]
    result = summarize(task, decisions)
    result.update(response_status=record["status"], usage=response.get("usage"))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

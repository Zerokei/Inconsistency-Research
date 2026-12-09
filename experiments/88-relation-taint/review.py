"""Build one archived entry request and validate its per-relation receipt."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "86-full-detector-e2e"
VERDICTS = ("confirmed", "refuted", "unresolved")


def verified(path, digest):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Frozen input changed: {path.name}")
    return raw


def packet(entry_id):
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    original = json.loads(verified(PREVIOUS / "inputs.json", manifest["packets_sha256"]))[entry_id]
    relations = json.loads(verified(HERE / "relations.json", manifest["relations_sha256"]))[entry_id]
    prompt = verified(HERE / "prompt.txt", manifest["prompt_sha256"]).decode()
    task = {"question": original["question"], "entry": original["observations"]["entry"],
            "relations": [{"relation_id": key, **relation} for key, relation in relations.items()],
            "documents": original["documents"]}
    return manifest, prompt, task


def object_schema(properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def request(manifest, prompt, task):
    string = {"type": "string"}
    ref = object_schema({"file": string, "line": {"type": "integer"}})
    row = object_schema({
        "relation_id": {"type": "string", "enum": [r["relation_id"] for r in task["relations"]]},
        "verdict": {"type": "string", "enum": list(VERDICTS)}, "reason": string,
        "source_refs": {"type": "array", "items": ref}})
    schema = object_schema({"decisions": {"type": "array", "items": row}})
    return {"model": manifest["model"], "reasoning": {"effort": manifest["effort"]},
            "tools": [], "store": False, "max_output_tokens": manifest["max_output_tokens"],
            "instructions": prompt, "input": json.dumps(task, ensure_ascii=False),
            "text": {"format": {"type": "json_schema", "name": "relation_review",
                                "strict": True, "schema": schema}}}


def summarize(task, decisions):
    """A bad or missing item cannot clear a relation. Preserve valid sibling decisions."""
    expected = {r["relation_id"] for r in task["relations"]}
    if not expected:
        raise ValueError("Empty task")
    visible = {(d["file"], int(s.split(" ", 1)[0])) for d in task["documents"] for s in d["lines"]}
    counts = Counter(row["relation_id"] for row in decisions)
    if counts.keys() - expected:
        raise ValueError("Foreign relation ID")
    valid = {}
    for row in decisions:
        key = row["relation_id"]
        refs = row["source_refs"]
        if (counts[key] == 1 and row["verdict"] in VERDICTS and row["reason"].strip() and refs
                and all(type(r["line"]) is int and (r["file"], r["line"]) in visible for r in refs)):
            valid[key] = row
    incomplete = sorted(expected - valid.keys())
    verdicts = {r["verdict"] for r in valid.values()}
    if "confirmed" in verdicts:
        status = "confirmed"
    elif incomplete:
        status = "incomplete"
    elif verdicts == {"refuted"}:
        status = "refuted"
    else:
        status = "unresolved"
    return {"entry_verdict": status, "complete": not incomplete, "incomplete_ids": incomplete,
            "relations": valid}


def evaluate(task, response):
    if response.get("status") != "completed":
        return summarize(task, [])
    parts = [part["text"] for msg in response["output"] for part in msg.get("content", [])
             if part.get("type") == "output_text"]
    if len(parts) != 1:
        return summarize(task, [])
    return summarize(task, json.loads(parts[0])["decisions"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["show", "run", "score"])
    parser.add_argument("entry_id")
    args = parser.parse_args()
    manifest, prompt, task = packet(args.entry_id)
    payload = request(manifest, prompt, task)
    body = json.dumps(payload, ensure_ascii=False).encode()
    fingerprint = sha256(body).hexdigest()
    if args.mode == "show":
        print(body.decode())
        return
    folder = HERE / "receipts"
    receipt = folder / (args.entry_id + ".json")
    if args.mode == "run" and not receipt.exists():
        sys.path.insert(0, str(HERE.parent / "82-external-identity-taint"))
        from run import api_key
        req = urllib.request.Request("https://api.openai.com/v1/responses", data=body,
                                     headers={"Authorization": "Bearer " + api_key(),
                                              "Content-Type": "application/json"})
        folder.mkdir(exist_ok=True)
        # Claim before sending. An interrupted request cannot be silently resampled.
        with receipt.open("x") as f:
            json.dump({"request_sha256": fingerprint, "status": "started"}, f)
        try:
            with urllib.request.urlopen(req, timeout=300) as result:
                response = json.load(result)
            record = {"request_sha256": fingerprint, "response": response}
        except urllib.error.HTTPError as exc:
            record = {"request_sha256": fingerprint, "status": "http_error", "http": exc.code}
        except (OSError, ValueError) as exc:
            record = {"request_sha256": fingerprint, "status": "unknown", "error": type(exc).__name__}
        tmp = receipt.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        tmp.replace(receipt)
    record = json.loads(receipt.read_bytes())
    if record["request_sha256"] != fingerprint:
        raise ValueError("Receipt belongs to a different request")
    response = record.get("response", {})
    result = evaluate(task, response)
    result["response_status"] = response.get("status", record.get("status"))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

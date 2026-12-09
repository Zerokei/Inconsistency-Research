"""Rebuild the four archived inputs, then run or verify each frozen source-only review."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "103-init-full-replay"))
import replay as transport

FIELDS = {key: {"type": "string"} for key in
          ("address_role", "effect", "authorization", "legal_explanation", "missing")}
FIELDS["verdict"] = {"type": "string", "enum": ["confirmed", "refuted", "unresolved"]}
FIELDS["source_lines"] = {"type": "array", "items": {"type": "integer"}}
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}


def classify(receipt, packet):
    if receipt["status"] != "completed":
        return {"status": receipt["status"]}
    answer = receipt["answer"]
    lines = {int(line.split(" ", 1)[0]) for doc in packet["documents"] for line in doc["lines"]}
    if (set(answer) != set(FIELDS) or answer["verdict"] not in FIELDS["verdict"]["enum"]
            or not isinstance(answer["source_lines"], list)
            or any(type(n) is not int or n not in lines for n in answer["source_lines"])
            or any(not isinstance(answer[k], str) for k in FIELDS if k != "source_lines")
            or (answer["verdict"] != "unresolved" and not answer["source_lines"])):
        return {"status": "invalid_answer"}
    return {"status": "completed", "verdict": answer["verdict"], "answer": answer}


def main(action):
    subprocess.run(["node", HERE / "build.cjs"], check=True)
    cfg = transport.read(HERE / "manifest.json")
    for file, digest in cfg["files"].items():
        if transport.digest(HERE / file) != digest:
            raise ValueError(f"Frozen file changed: {file}")
    packets = transport.read(HERE / "inputs.json")
    prompt = (HERE / "prompt.txt").read_text()
    bodies = {key: transport.encode(transport.payload(p, prompt, cfg, SCHEMA)) for key, p in packets.items()}
    pins = {key: transport.sha(body) for key, body in bodies.items()}
    lockfile = HERE / "requests.json"
    if action == "freeze" and not lockfile.exists():
        transport.write_once(lockfile, pins)
    if transport.read(lockfile) != pins:
        raise ValueError("Request identity changed")
    if action == "freeze":
        return
    offline = action == "verify"
    transport.HERE = HERE
    dest = HERE / "receipts"
    if not offline:
        dest.mkdir(exist_ok=True)

    def review(key):
        receipt = transport.request(key, "taint", bodies[key], offline)
        result = classify(receipt, packets[key])
        print(key[:10], result["status"], result.get("verdict", ""), flush=True)
        return key, result

    def collect():
        with ThreadPoolExecutor(max_workers=5) as pool:
            return dict(pool.map(review, packets))

    if offline:
        results = collect()
    else:
        with (dest / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            results = collect()
    if any(r["status"] != "completed" for r in results.values()):
        raise SystemExit("Incomplete or invalid decisions; inspect original receipts")
    output = HERE / "results.json"
    if not offline and not output.exists():
        transport.write_once(output, results)
    if transport.read(output) != results:
        raise ValueError("Saved decisions differ from the provider receipts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "run", "verify"])
    main(parser.parse_args().action)

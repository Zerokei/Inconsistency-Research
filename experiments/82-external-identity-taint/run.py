"""Send only the frozen archived packets to the specified model, without tools."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import fcntl
import os
import time
import urllib.error
import urllib.request

from prepare import HERE, read, sha


def api_key():
    if os.getenv("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    for line in (HERE.parents[1] / ".env").read_text().splitlines():
        if line.startswith("OPENAI_API_KEY="):
            return line.split("=", 1)[1].strip().strip("'").strip('"')
    raise SystemExit("Missing OpenAI credential")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--first", action="store_true", help="run only the first frozen entry")
    parser.add_argument("--retry-before-turn", action="store_true")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=1)
    args = parser.parse_args()
    m = read(HERE / "manifest.json")
    for name, field in [("inputs.json", "tasks_sha256"), ("prompt.txt", "prompt_sha256")]:
        assert sha((HERE / name).read_bytes()) == m[field]
    schema = {"type": "object", "properties": {
        "verdict": {"type": "string", "enum": ["confirmed", "refuted", "unresolved"]},
        **{k: {"type": "string"} for k in ["address_role", "effect", "authorization", "legal_explanation", "missing"]},
        "source_lines": {"type": "array", "items": {"type": "integer"}}}}
    schema.update(required=list(schema["properties"]), additionalProperties=False)
    tasks = read(HERE / "inputs.json")
    dest = HERE / "receipts"
    dest.mkdir(exist_ok=True)
    def run_one(task):
        output = dest / (task + ".json")
        payload = {"model": m["model"], "reasoning": {"effort": m["effort"]}, "tools": [], "store": False,
                   "max_output_tokens": m["max_output_tokens"], "instructions": (HERE / "prompt.txt").read_text(),
                   "input": json.dumps(tasks[task], ensure_ascii=False),
                   "text": {"format": {"type": "json_schema", "name": "taint_review", "strict": True, "schema": schema}}}
        body = json.dumps(payload, ensure_ascii=False).encode()
        req = urllib.request.Request("https://api.openai.com/v1/responses", data=body,
                                     headers={"Authorization": "Bearer " + api_key(), "Content-Type": "application/json"})
        start = time.monotonic()
        receipt = {"request_sha256": sha(body), "status": "started"}
        def persist():
            temp = output.with_suffix(".tmp")
            temp.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
            temp.replace(output)
        # Serialize only the claim on each receipt. Keep network requests independent.
        import tempfile
        from pathlib import Path
        lock = Path(tempfile.gettempdir()) / ("taint82-" + task + ".lock")
        with lock.open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            if output.exists():
                old = read(output)
                if old["status"] != "before_turn_failure" or not args.retry_before_turn:
                    return
                if old["request_sha256"] != sha(body):
                    raise ValueError("Pre-turn retry request changed")
                previous = output.with_suffix(".before-turn.json")
                if previous.exists():
                    raise SystemExit("Pre-turn retry budget exhausted")
                output.rename(previous)
            persist()
        try:
            with urllib.request.urlopen(req, timeout=240) as response:
                data = json.load(response)
                receipt.update(response=data, status=data.get("status", "unknown"))
        except urllib.error.HTTPError as exc:
            details = exc.read(2400).decode(errors="replace")
            receipt.update(status="before_turn_failure" if exc.code in (400,401,403,404,429) else "unknown",
                           http=exc.code, error=details)
        except (OSError, ValueError) as exc:
            receipt.update(status="unknown", error=str(exc))
            if "nodename nor servname" in str(exc) or "Name or service not known" in str(exc):
                receipt["status"] = "before_turn_failure"
        receipt["seconds"] = round(time.monotonic() - start, 2)
        persist()
        print(task[:10], receipt["status"], receipt.get("http", ""), flush=True)
        if receipt["status"] != "completed":
            raise SystemExit(1)

    work = list(tasks)[args.start:]
    if args.first:
        work = work[:1]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(run_one, work):
            pass


if __name__ == "__main__":
    main()

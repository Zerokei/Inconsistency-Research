"""Complete only an output-limit truncation, then replay all review outcomes offline."""
import argparse
import json
from pathlib import Path
import runpy

base = runpy.run_path(str(Path(__file__).with_name("review.py")))
HERE, transport = base["HERE"], base["transport"]
read = transport.read


def receipt(digest, folder):
    r = read(folder / (digest + "-taint.json"))
    assert r["request_sha256"] == digest
    return r["attempts"][-1]


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["freeze", "run", "verify"])
    action = cli.parse_args().action
    packets, bodies, manifest = base["materials"]()
    assert manifest == read(HERE / "manifest.json")
    results, changes = [], []
    folder = HERE / "output-limit"
    for i,(packet, body) in enumerate(zip(packets,bodies,strict=True),1):
        digest = transport.sha(body)
        attempt = receipt(digest,HERE / "receipts")
        result = base["classify_attempt"](attempt, packet)
        if result["status"] == "incomplete":
            raw = json.loads(attempt["raw_response"])
            assert raw["incomplete_details"]["reason"] == "max_output_tokens"
            request = json.loads(body)
            assert request["max_output_tokens"] == 8000
            request["max_output_tokens"] = 16000
            body = transport.encode(request)
            changes.append(dict(pair=i, original=digest, replacement=transport.sha(body),
                                change="only max_output_tokens 8000 -> 16000, one retry"))
            digest = changes[-1]["replacement"]
        results.append((i, packet, body, digest, result))
    lock = folder / "manifest.json"
    if action == "freeze":
        folder.mkdir(exist_ok=True)
        transport.write_once(lock, changes)
        return
    assert changes == read(lock)
    rows = []
    for i, packet, body, digest, result in results:
        if result["status"] == "incomplete":
            if action == "run":
                httpx = base["httpx"]
                with httpx.Client(timeout=httpx.Timeout(360,connect=20),follow_redirects=False) as client:
                    attempt = base["submit"](body,folder/"receipts",client,transport.api_key)
            else:
                attempt = receipt(digest,folder/"receipts")
            result = base["classify_attempt"](attempt, packet)
        assert result["status"] == "completed", (i, result["status"])
        rows.append(dict(pair=i,request=digest,**result))
    out = HERE / "results.json"
    if action == "run" and not out.exists():
        transport.write_once(out,rows)
    assert read(out) == rows
    print(f"{len(rows)} complete, {len(changes)} output-limit replay(s)")


if __name__ == "__main__":
    main()

"""Prepare, fingerprint and submit new Detector Taint requests with a common output budget."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path


MAX_OUTPUT_TOKENS = 20_000


def _read_request(body):
    request = json.loads(body)
    if not isinstance(request, dict) or not request.get("model") or "input" not in request:
        raise ValueError("expected a Responses request with model and input")
    return request


def prepare_request(body: bytes) -> bytes:
    """Apply the shared budget before the experiment freezes its wire request."""
    request = _read_request(body)
    request["max_output_tokens"] = MAX_OUTPUT_TOKENS
    return json.dumps(request, ensure_ascii=False, allow_nan=False).encode()


def check_request(body: bytes, expected_sha256: str) -> None:
    """Check the exact frozen bytes before dispatch or receipt reuse."""
    if hashlib.sha256(body).hexdigest() != expected_sha256:
        raise ValueError("request SHA-256 differs from the frozen manifest")
    cap = _read_request(body).get("max_output_tokens")
    if type(cap) is not int or cap != MAX_OUTPUT_TOKENS:
        raise ValueError(f"expected max_output_tokens={MAX_OUTPUT_TOKENS}, got {cap!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare", help="read a family request from stdin, write the new wire body to stdout")
    for name in ("check", "submit"):
        sub = commands.add_parser(name)
        sub.add_argument("--sha256", required=True, help="request digest frozen in the experiment manifest")
        if name == "submit":
            sub.add_argument("--journal", required=True, type=Path, help="this experiment's receipt directory")
    args = parser.parse_args()
    body = sys.stdin.buffer.read()
    if args.command == "prepare":
        body = prepare_request(body)
        sys.stdout.buffer.write(body)
        print(hashlib.sha256(body).hexdigest(), file=sys.stderr)
        return 0
    check_request(body, args.sha256)
    if args.command == "check":
        return 0

    # Keep the pinned transport and its per-request locking and receipt recovery.
    import httpx
    from dotenv import load_dotenv

    experiments = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(experiments / "200-taint-orphan-recovery"))
    from recovery import submit

    load_dotenv(experiments.parent / ".env")
    with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
        attempt = submit(body, args.journal, client, lambda: os.getenv("OPENAI_API_KEY"))
    result = {"request_sha256": args.sha256, "state": attempt["state"]}
    if attempt["state"] == "received":
        response = json.loads(attempt["raw_response"])
        result.update(status=response["status"], incomplete_details=response.get("incomplete_details"))
    print(json.dumps(result))
    return int(result.get("status") != "completed")


if __name__ == "__main__":
    sys.exit(main())

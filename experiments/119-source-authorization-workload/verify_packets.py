"""Validate transient packets with the unchanged request builder, without sending them."""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "116-cross-contract-source-authorization"))
from taint import make_request


def main():
    digests = set()
    size = 0
    for line in sys.stdin:
        body = make_request(json.loads(line))
        digest = hashlib.sha256(body).digest()
        if digest in digests:
            raise ValueError("Duplicate Taint request within the source bundle")
        digests.add(digest)
        size += len(body)
    print(json.dumps({"count": len(digests), "bytes": size}))


if __name__ == "__main__":
    main()

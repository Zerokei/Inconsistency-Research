"""Measure the exact serialized Decider inputs locally."""
import json
from pathlib import Path
import sys

protocol = Path(__file__).resolve().parents[1] / "118-source-authorization-screening"
sys.path.insert(0, str(protocol))
from decider import digest, encoded, read, request

questions = read(protocol / "decider-questions.json")
for line in sys.stdin:
    payload = encoded(request(json.loads(line), questions))
    print(json.dumps({"bytes": len(payload), "sha256": digest(payload)}))

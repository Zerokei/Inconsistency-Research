"""Verify neutral packet bytes and prepare the original requests without sending them."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "116-cross-contract-source-authorization"))
from taint import make_request


def verify(directory, lane):
    inputs = json.loads((HERE.parent / "121-receiver-storage-profile/inputs.json").read_text())
    routing = json.loads((HERE / "routing.json").read_text())
    keep = {row["id"] for row in routing if row["lane"] == lane}
    expected = {row["id"]: row["packet_sha256"] for row in inputs if row["id"] in keep}
    paths = {file.stem: file for file in directory.glob("*.json")}
    if paths.keys() != expected.keys():
        raise ValueError("Unexpected packet inventory")
    requests = hashlib.sha256()
    for task_id, digest in expected.items():
        raw = paths[task_id].read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"Packet digest mismatch: {task_id}")
        requests.update(hashlib.sha256(make_request(json.loads(raw))).digest())
    return {"prepared": len(expected), "ordered_request_digest": requests.hexdigest()}


if __name__ == "__main__":
    root = Path(sys.argv[1])
    print(json.dumps({lane: verify(root / lane, lane) for lane in ("review", "secondary")}, indent=2))

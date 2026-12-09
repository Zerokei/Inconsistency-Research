"""Print the registry-235 cohort and exact post-builder request hashes."""
from pathlib import Path
import sys
from stage import HERE, QUESTIONS, api

rows=api.read(HERE.parent/"128-receiver-exclusion-proofs"/"routing.json")
inputs={r["id"]:r for r in api.read(HERE.parent/"121-receiver-storage-profile"/"inputs.json")}
root=Path(sys.argv[1])
ids=sorted(r["id"] for r in rows if r["lane"]=="review")
assert len(ids)==87 and [p.stem for p in sorted(root.glob("*.json"))]==ids
items=[]
for task in ids:
    raw=(root/(task+".json")).read_bytes()
    packet=api.json.loads(raw)
    assert packet["id"]==task and api.digest(raw)==inputs[task]["packet_sha256"]
    items.append({"task_id":task,"packet_sha256":api.digest(raw),"request_sha256":api.digest(api.encoded(api.request(packet,QUESTIONS)))})
sys.stdout.buffer.write(api.encoded(items))

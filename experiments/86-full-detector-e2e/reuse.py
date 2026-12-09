"""Reuse only completed byte-identical requests from the frozen pilot."""
import json
from pathlib import Path
from hashlib import sha256
from shutil import copyfile
here=Path(__file__).resolve().parent
pilot=here.parent/"85-detector-e2e"
def read(p):
    return json.loads(p.read_bytes())
def sha(p):
    return sha256(p.read_bytes()).hexdigest()
for folder in (here,pilot):
    m=read(folder/"manifest.json")
    assert sha(folder/"inputs.json")==m["tasks_sha256"]
    assert sha(folder/"prompt.txt")==m["prompt_sha256"]
a,b=[read(d/"manifest.json") for d in (here,pilot)]
assert all(a[k]==b[k] for k in ("prompt_sha256","model","effort","max_output_tokens"))
assert sha(here/"run.py")==sha(pilot/"run.py")
tasks=read(here/"inputs.json")
(here/"receipts").mkdir(exist_ok=True)
reused=[]
for k,packet in read(pilot/"inputs.json").items():
    assert json.dumps(tasks[k],ensure_ascii=False)==json.dumps(packet,ensure_ascii=False)
    receipt=pilot/"receipts"/(k+".json")
    assert read(receipt)["status"]=="completed"
    dest=here/"receipts"/receipt.name
    if dest.exists():
        assert sha(dest)==sha(receipt)
    else:
        copyfile(receipt,dest)
    reused.append(k)
(here/"reused.json").write_text(json.dumps(sorted(reused),indent=2)+"\n")
print("unchanged receipts",len(reused))

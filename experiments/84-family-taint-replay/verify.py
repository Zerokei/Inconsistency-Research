"""Read-only verification of the archive and emitted verdicts, with no network."""
from pathlib import Path
import gzip
import hashlib
import json
from collections import Counter

here = Path(__file__).resolve().parent
root = here.parents[1]
def load(path):
    return json.loads(path.read_bytes())
def sha(value):
    return hashlib.sha256(value).hexdigest()

manifest = load(here/"manifest.json")
tasks = load(here/"inputs.json")
refs = load(here/"reference.json")
coverage = load(here/"coverage.json")
assert set(tasks)==set(refs) and len(tasks)==manifest["max_turns"]==24
for filename, field in [("prompt.txt","prompt"),("inputs.json","tasks"),("reference.json","reference"),("coverage.json","coverage")]:
    assert sha((here/filename).read_bytes())==manifest[field+"_sha256"]
assert sha(gzip.decompress((root/manifest["registry_snapshot"]).read_bytes()))==manifest["registry_sha256"]
universe = load(next((root/"experiments").glob("62-*/results/object-role-audit-v1.json")))["records"]
all_ids = {r["canonical_projection"]["canonical_ordinal"] for r in universe}
direct = set().union(*coverage["direct"].values())
initial = set(coverage["initialization_classified"])
conditional = set(coverage["conditional"])
assert len(all_ids)==153 and (direct|initial|conditional)<=all_ids
assert not (direct&initial or direct&conditional or conditional&initial)
print("Universe / runtime / direct / conditional / init:",len(all_ids), len(all_ids-initial),len(direct),len(conditional),len(initial))
for k,p in tasks.items():
    row = refs[k]
    assert set(p)=={"question","observations","source"}
    assert p["question"]==load(here/"questions.json")[row["family"]]
    assert sha((root/row["path"]).read_bytes())==row["sha256"]
    response = load(here/"receipts"/(k+".json"))
    verdict = response["status"]
    if verdict=="completed":
        text = next(c["text"] for item in response["response"]["output"] for c in item.get("content",[]) if c["type"]=="output_text")
        parsed = json.loads(text)
        verdict = parsed["verdict"]
        cited=set(parsed["source_lines"])
        available={int(line.split(" ",1)[0]) for line in p["source"]}
        outside=sorted(cited-available)
        print(row["family"],row["identity"],verdict,"outside:",outside)
    else:
        print(row["family"],row["identity"],verdict)

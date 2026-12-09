"""Offline verification. No model requests, no file creation or overwrite."""
import json
from pathlib import Path
import sys

from paired import digest, read, summarize

HERE=Path(__file__).resolve().parent


def check():
    manifest=read(HERE/"manifest.json")
    for filename, expected in {**manifest["protocol_hashes"],"oracle.json":manifest["oracle_sha256"],
                               "tasks.json":manifest["tasks_sha256"]}.items():
        assert digest((HERE/filename).read_bytes())==expected,filename
    for filename,expected in read(HERE/"arms.json")["versions"].items():
        assert digest((HERE/filename).read_bytes())==expected,filename
    for project,row in read(HERE/"sources.json").items():
        for path,info in row["files"].items():
            assert digest((HERE/"sources"/project/Path(path).name).read_bytes())==info["sha256"]
    tasks=read(HERE/"tasks.json")
    answers=read(HERE/"answers.json")
    receipts={f.stem:read(f) for f in (HERE/"receipts").glob("*.json")}
    assert len(receipts)==manifest["budget"] and receipts.keys()==manifest["request_hashes"].keys()
    for key,arms in manifest["schedule"].items():
        for arm,job in arms.items():
            rec=receipts[job]
            assert rec["request_sha256"]==manifest["request_hashes"][job]
            parts=[p["text"] for m in rec.get("response",{}).get("output",[])
                   for p in m.get("content",[]) if p.get("type")=="output_text"]
            rows=json.loads(parts[0])["decisions"] if rec["status"]=="completed" and len(parts)==1 else []
            assert answers[key][arm]==dict(service=rec["status"],**summarize(tasks[key],rows))
    for filename,sha in read(HERE/"results-lock.json").items():
        assert digest((HERE/filename).read_bytes())==sha,filename
    print(f'{len(tasks)} paired entries and {len(receipts)} receipts verified')


if __name__=="__main__":
    sys.dont_write_bytecode=True
    check()

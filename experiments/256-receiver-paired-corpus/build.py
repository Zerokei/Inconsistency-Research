"""Rebuild all 99 project groups and freeze the exact 91 static packets for scoring."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
CORPUS = HERE.parent / "243-receiver-registry-role-evidence/corpus.json"


def build(row):
    packets = json.loads(subprocess.check_output(["node", HERE/"project.cjs", row["id"]]))
    for packet in packets:
        path = HERE/"packets"/(packet["id"] + ".json")
        data = (json.dumps(packet, ensure_ascii=False, indent=2) + "\n").encode()
        if path.exists():
            assert path.read_bytes() == data
        else:
            with path.open("xb") as file:
                file.write(data)
    return len(packets)


if __name__ == "__main__":
    (HERE/"packets").mkdir(exist_ok=True)
    rows = json.loads(CORPUS.read_bytes())["rows"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        assert sum(pool.map(build, rows)) == 91
    assert len(list((HERE/"packets").glob("*.json"))) == 91

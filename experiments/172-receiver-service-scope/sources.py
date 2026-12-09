"""Pin ordinary protocol documentation and destination service declarations to the audited commit."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile

HERE = Path(__file__).resolve().parent
COMMIT = "011f62059f3a0b1f3577c8ccd1140f0cf3e7bb29"
PASSAGES = {"README.md": [(29,41), (59,59)], "src/UTB.sol": [(103,119), (303,319)],
            "src/bridge_adapters/DecentBridgeAdapter.sol": [(117,125), (127,154)]}


def collect(tree, archive):
    index = json.loads(tree.read_bytes())
    assert index["sha"] == COMMIT and index["truncated"] is False
    blobs = {entry["path"]: entry["sha"] for entry in index["tree"] if entry["type"] == "blob"}
    rows = []
    with tarfile.open(archive) as tar:
        for name, spans in PASSAGES.items():
            raw = tar.extractfile(f"2024-01-decent-{COMMIT}/{name}").read()
            oid = hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
            assert oid == blobs[name]
            lines = raw.decode("utf-8").splitlines(keepends=True)
            for first,last in spans:
                text = "".join(lines[first-1:last])
                rows.append(dict(id=f"service-{len(rows)+1:02d}", kind="documentation" if name.endswith(".md") else "production",
                                 path=name, first=first, last=last, source=text, git_blob=oid,
                                 file_sha256=hashlib.sha256(raw).hexdigest(), sha256=hashlib.sha256(text.encode()).hexdigest()))
    return dict(commit=COMMIT, git_tree_sha256=hashlib.sha256(tree.read_bytes()).hexdigest(), passages=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze","verify"))
    parser.add_argument("tree", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    data = collect(args.tree, args.archive)
    path = HERE / "sources.json"
    if args.action == "freeze":
        with path.open("x") as handle:
            handle.write(json.dumps(data, ensure_ascii=False, indent=2)+"\n")
    elif json.loads(path.read_bytes()) != data:
        raise ValueError("Source evidence differs")

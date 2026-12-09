from pathlib import Path
import base64
import hashlib
import json
import posixpath
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
COMMIT = "2d02ccc4ed362b69cb7787b34b020cf59d023e86"
TREE = {x["path"]: x for x in json.loads((HERE / "evidence/fixed-tree.json").read_text())["tree"]}
for response in (HERE / "evidence/github-files").glob("*.json"):
    data = json.loads(response.read_text())
    body = base64.b64decode(data["content"])
    git_sha = hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest()
    assert git_sha == TREE[data["upstream_path"]]["sha"] == data["sha"]
    target = HERE / "sources" / data["upstream_path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)
primary = ROOT / "datasets/test_cases" / HERE.name / "fixed/AstridProtocol.sol"
body = primary.read_bytes()
assert hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest() == TREE["AstridProtocol.sol"]["sha"]
(HERE / "sources/AstridProtocol.sol").write_bytes(body)
pending = set()
edges = []
for source in (HERE / "sources").rglob("*.sol"):
    name = str(source.relative_to(HERE / "sources"))
    for imported in re.findall(r'import\s+(?:[^;]*?from\s+)?["\']([^"\']+)["\']\s*;', source.read_text()):
        target = posixpath.normpath(posixpath.join(posixpath.dirname(name), imported)) if imported.startswith(".") else ".deps/npm/" + imported
        edges.append({"source": name, "import": imported, "resolved": target})
        if not (HERE / "sources" / target).is_file():
            pending.add(target)
summary = {"source_files": len(list((HERE / "sources").rglob("*.sol"))), "pending": sorted(pending), "unavailable_in_fixed_tree": sorted(pending - TREE.keys()), "import_edges": edges, "compiler_run": False, "remapping": "@openzeppelin/=.deps/npm/@openzeppelin/"}
(HERE / "evidence/import-closure.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({k: v for k, v in summary.items() if k != "import_edges"}, ensure_ascii=False))

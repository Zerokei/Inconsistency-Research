"""Freeze and execute only changed input packets for the syntax AST adapter."""
import sys
from freeze import HERE, read, save, digest
import taint

dest = HERE / "syntax-fix" / "delta"
if __name__ == "__main__":
    old = read(HERE / "inputs.json")
    updated = read(dest.parent / "inputs.json")
    selected = {k: v for k, v in updated.items() if old.get(k) != v}
    dest.mkdir(exist_ok=True)
    parent = read(HERE / "manifest.json")
    for name in ("prompt.txt", "taint.py"):
        target = dest / name
        if not target.exists():
            target.write_bytes((HERE / name).read_bytes())
        assert digest(target) == parent["artifacts"][name]
    save(dest / "inputs.json", selected)
    files = {f: digest(dest / f) for f in ("prompt.txt", "taint.py", "inputs.json")}
    save(dest / "manifest.json", dict(parent, parent=digest(HERE / "manifest.json"), budget=len(selected),
         output_cap=16000, artifacts=files, updated={f:digest(dest.parent/f) for f in ("entries.json","inputs.json","build.cjs","scope.json")}))
    taint.HERE = dest
    taint.main()

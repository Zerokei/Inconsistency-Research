"""Emit Solidity standard input for one numbered build group."""
import argparse
import json
import posixpath
import re
from pathlib import Path

LEX = re.compile(r'''//[^\r\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\bimport\b|;''')

def imports(source):
    active = False
    for match in LEX.finditer(source):
        token = match.group()
        if token == "import":
            active = True
        elif token == ";":
            active = False
        elif active and token[0] in {"'", '"'}:
            yield token[1:-1]

def build(root, group):
    cfg = json.loads((root / "build.json").read_text())["groups"][group]
    settings = dict(cfg["settings"])
    sources, rules = {}, set()
    def unit(name):
        return "units/a/b/d/e/f/g/h/" + name
    for path, deps in cfg["units"].items():
        name = unit(path)
        body = (root / path).read_bytes().decode()
        sources[name] = {"content": body}
        for spec, dest in zip(imports(body), deps, strict=True):
            key = posixpath.normpath(posixpath.join(posixpath.dirname(name), spec)) if spec.startswith(".") else spec
            rules.add(name + ":" + key + "=" + unit(dest))
    settings.update(remappings=sorted(rules), outputSelection={"*": {"*": ["abi", "evm.bytecode.object"]}})
    return {"language": "Solidity", "sources": sources, "settings": settings}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group")
    args = parser.parse_args()
    print(json.dumps(build(Path(__file__).resolve().parent, args.group)))

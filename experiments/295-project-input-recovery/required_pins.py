"""Find missing Git submodules on import paths reachable from the original audit scope."""
import argparse
import json
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from foundry_project import Checkout, forge_maps, imports, load_audit_scope, remote_pin, unit_name


def missing(checkout, production, forge):
    pending, visited, rules, wanted = [], set(), {}, set()
    for name in production:
        source = checkout.root / unit_name(name)
        project = next(p for p in source.parents if (p / "foundry.toml").is_file() and p.is_relative_to(checkout.root))
        pending.append((project, source.relative_to(project).as_posix()))
    while pending:
        project, path = pending.pop()
        if (project, path) in visited:
            continue
        visited.add((project, path))
        source = project / unit_name(path)
        if not source.is_file():
            owner = next(parent for parent in source.parents if parent in checkout.members)
            tree = checkout.members[owner]
            rel = source.relative_to(owner)
            mount = next((p.as_posix() for p in rel.parents if tree.entries.get(p.as_posix(), (None,))[0] == "160000"), None)
            if not mount:
                raise ValueError(f"未在父提交的子模块记录中定位 {source.relative_to(checkout.root)}")
            urls = {k.strip('"'): v.strip('"') for k, v in tree.links.items()}
            pin = remote_pin(tree.pin, urls[mount], tree.entries[mount][1])
            if not pin:
                raise ValueError(f"不可核验的子模块 {tree.pin}:{mount}")
            wanted.add(pin)
            continue
        raw, _, _ = checkout.file(source)
        if project not in rules:
            rules[project] = forge_maps(forge, project)
        pending.extend((project, dest) for _, dest in imports(path, raw.decode(), rules[project]))
    return sorted(wanted)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("checkout", type=Path)
    cli.add_argument("audit", type=Path)
    cli.add_argument("forge", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    tree = Checkout(args.checkout, json.loads((args.audit / "provenance.json").read_bytes())["audit_commit"])
    try:
        pins = missing(tree, load_audit_scope(args.audit / "scope.solidity.txt")["paths"], args.forge)
        args.output.write_text(json.dumps(pins, indent=2) + "\n")
        print(*pins, sep="\n")
    finally:
        tree.close()

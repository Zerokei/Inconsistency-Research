"""Rebuild the historical working tree from cached, pinned Git objects without running project scripts."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "284-scanner-audit-scope/formal-c4"))
from prepare import PinnedTree
from git_tree import remote_pin
sys.path.insert(0, str(HERE.parents[1] / "misc/dataset-workbench"))
from foundry_project import new_directory


def checkout(manifest, destination):
    allowed = {s.lower() for s in manifest["library_pins"]}
    used = set()

    def populate(pin, folder):
        tree = PinnedTree(pin)
        if tree.from_archive or not tree.entries:
            raise ValueError(f"需要原始 Git 对象 {pin}")
        git = ["git", "-c", "core.hooksPath=/dev/null", "-c", "submodule.recurse=false"]
        subprocess.run([*git, "init", "--quiet", folder], check=True)
        (folder / ".git/objects/info/alternates").write_text(str(tree.directory.resolve() / "objects") + "\n")
        if (tree.directory / "shallow").is_file():
            (folder / ".git/shallow").write_bytes((tree.directory / "shallow").read_bytes())
        subprocess.run([*git, "-C", folder, "checkout", "--quiet", "--detach", "--no-recurse-submodules", tree.commit], check=True)
        modules = {k.strip('"'): v.strip('"') for k, v in tree.links.items()}
        for mount, (mode, oid) in sorted(tree.entries.items()):
            if mode != "160000":
                continue
            child = remote_pin(pin, modules.get(mount, ""), oid)
            if child and child.lower() in allowed:
                used.add(child.lower())
                populate(child, folder / mount)
        tree.close()

    with new_directory(destination) as stage:
        populate(manifest["audit_pin"], stage)
        if used != allowed:
            raise ValueError(f"未在原始 Git 树找到 {allowed - used}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    checkout(json.loads((HERE / "manifest.json").read_bytes()), parser.parse_args().output)

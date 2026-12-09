"""Record exact submodule pins from immutable public GitHub trees."""
from __future__ import annotations
import argparse
import configparser
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trees", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError("Use a new metadata report")
    def one(folder):
        receipt = json.loads((folder / "receipt.json").read_text())
        ini = configparser.ConfigParser()
        ini.read(folder / "tree/.gitmodules")
        if not ini.sections():
            return {"key": folder.name, "submodules": []}
        repo, commit = receipt["repository"], receipt["commit"]
        url = f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1"
        cache = folder / "git-tree.json"
        if cache.exists():
            body = cache.read_bytes()
        else:
            with urlopen(Request(url, headers={"User-Agent": "ACTaint-research-source-restoration"}), timeout=60) as response:
                body = response.read()
            cache.write_bytes(body)
        data = json.loads(body)
        if data.get("truncated"):
            raise ValueError("Truncated git tree; cannot establish all submodule pins")
        pins = {row["path"]: row["sha"] for row in data["tree"] if row["mode"] == "160000"}
        subs = []
        for section in ini.sections():
            path, origin = ini[section]["path"], ini[section]["url"]
            match = re.fullmatch(r"https://github.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?", origin)
            if path not in pins:
                subs.append({"path": path, "url": origin, "status": "no_gitlink_at_pinned_tree"})
                continue
            if not match:
                raise ValueError(f"Non-GitHub gitlink for {folder.name}:{path}")
            subs.append({"path": path, "repository": match.group(1), "commit": pins[path], "url": origin})
        return {"key": folder.name, "repository": repo, "commit": commit,
                "tree_api_url": url, "tree_response_sha256": hashlib.sha256(body).hexdigest(), "submodules": subs}
    folders = sorted(p for p in args.trees.iterdir() if (p / "receipt.json").is_file())
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(one, folders))
    args.report.write_text(json.dumps({"schema_version": 1, "trees": rows}, indent=2) + "\n")
    print(json.dumps({"repositories": len(rows), "pinned_submodules": sum(len(r['submodules']) for r in rows)}))


if __name__ == "__main__":
    main()

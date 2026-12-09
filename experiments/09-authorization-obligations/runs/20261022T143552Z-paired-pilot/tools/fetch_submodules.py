"""Recover pinned Git submodule source without executing repository build scripts."""

import argparse
import configparser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import urllib.parse
import urllib.request

from fetch_snapshot import fetch, RUN


def recover(source_root, depth=1):
    source_root = source_root.resolve()
    if not source_root.is_relative_to(RUN):
        raise ValueError("Source root must be in the research run")
    gitmodules = source_root / ".gitmodules"
    if not gitmodules.exists():
        return {"source_root": str(source_root), "submodules": []}
    parent = json.loads((source_root / "snapshot.provenance.json").read_text())
    repository, revision = parent["repository"], parent["revision"]
    tree_path = source_root / "submodules.tree-evidence.json"
    if tree_path.exists():
        tree = json.loads(tree_path.read_text())["response"]
    else:
        url = f"https://api.github.com/repos/{repository}/git/trees/{revision}?recursive=1"
        request = urllib.request.Request(url, headers={"User-Agent": "authorization-research-source-acquisition/1.0", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(request, timeout=60) as response:
            tree = json.load(response)
        with tree_path.open("x") as handle:
            json.dump({"url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(), "response": tree}, handle, indent=2)
            handle.write("\n")
    if tree.get("truncated"):
        raise ValueError("Tree response truncated; do not guess gitlink revisions")
    gitlinks = {item["path"]: item["sha"] for item in tree.get("tree", []) if item["type"] == "commit"}
    config = configparser.ConfigParser(interpolation=None)
    config.read_string(gitmodules.read_text())
    jobs = []
    for section in config.sections():
        path, url = config[section]["path"], config[section]["url"]
        if path not in gitlinks:
            raise ValueError(f"Missing immutable gitlink: {path}")
        if url.startswith("../"):
            url = urllib.parse.urljoin(f"https://github.com/{repository}/", url)
        if url.startswith("git@github.com:"):
            url = "https://github.com/" + url.split(":", 1)[1]
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https" or parsed.netloc != "github.com":
            raise ValueError("Only public HTTPS GitHub submodules are acquired by this helper")
        child_repository = parsed.path.strip("/").removesuffix(".git")
        child_root = (source_root / path).resolve()
        if not child_root.is_relative_to(source_root):
            raise ValueError("Submodule path escapes parent snapshot")
        jobs.append((path, child_repository, gitlinks[path], child_root))

    def job(item):
        path, child_repository, child_revision, child_root = item
        try:
            provenance = fetch(child_repository, child_revision, child_root)
            result = {"path": path, "repository": child_repository, "revision": child_revision,
                      "status": "downloaded", "archive_bytes": provenance["archive_bytes"]}
            if depth > 1:
                result["nested"] = recover(child_root, depth-1)
            return result
        except Exception as error:
            return {"path": path, "repository": child_repository, "revision": child_revision,
                    "status": "failed", "error": type(error).__name__ + ": " + str(error)}

    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(job, jobs))
    result = {"repository": repository, "revision": revision, "source_root": str(source_root.relative_to(RUN)),
              "submodules": outcomes, "rule": "Exact gitlink commits; no branch-tip substitution; no repository scripts executed"}
    destination = source_root / f"submodules.acquisition-depth-{depth}.json"
    if destination.exists():
        # Evidence is append-only even if a later acquisition resolves a missing dependency.
        destination = source_root / f"submodules.acquisition-depth-{depth}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    with destination.open("x") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path)
    parser.add_argument("--depth", type=int, default=1)
    args = parser.parse_args()
    if args.depth not in {1, 2}:
        raise ValueError("Depth must be 1 or 2")
    print(json.dumps(recover(args.source_root, args.depth), indent=2))

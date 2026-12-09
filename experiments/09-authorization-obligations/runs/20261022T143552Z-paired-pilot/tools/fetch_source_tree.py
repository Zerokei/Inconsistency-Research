"""Acquire every Solidity file and build/dependency manifest at an immutable Git tree.

Fallback for archives with oversized non-source artifacts or case-colliding docs.
No target finding, patch path, or detector result influences file selection.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import urllib.parse
import urllib.request

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]
MANIFESTS = {"package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "foundry.toml",
             "remappings.txt", ".gitmodules", "brownie-config.yaml", "hardhat.config.js",
             "hardhat.config.ts", "truffle-config.js"}


def get(url, limit):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "authorization-research/1.0"}), timeout=60) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError("Source download limit exceeded")
    return body


def fetch(repository, revision, destination):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected repository and immutable full SHA")
    destination = destination.resolve()
    if not destination.is_relative_to(RUN):
        raise ValueError("Destination must remain inside run")
    provenance_path = destination / "snapshot.provenance.json"
    if provenance_path.exists():
        data = json.loads(provenance_path.read_text())
        if (data["repository"], data["revision"]) != (repository, revision):
            raise ValueError("Existing snapshot identity mismatch")
        for item in data["files"]:
            if hashlib.sha256((destination / item["path"]).read_bytes()).hexdigest() != item["sha256"]:
                raise ValueError("Existing source changed")
        return data
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Retain incomplete previous acquisition at its old destination")
    url = f"https://api.github.com/repos/{repository}/git/trees/{revision}?recursive=1"
    raw_tree = get(url, 25_000_000)
    tree = json.loads(raw_tree)
    if tree.get("truncated"):
        raise ValueError("Git tree truncated")
    items = [x for x in tree["tree"] if x["type"] == "blob" and
             (x["path"].endswith(".sol") or PurePosixPath(x["path"]).name in MANIFESTS)]
    if sum(x.get("size", 0) for x in items) > 100_000_000:
        raise ValueError("Selected source exceeds 100 MB")
    seen = set()
    for item in items:
        path = PurePosixPath(item["path"])
        if path.is_absolute() or ".." in path.parts or path.as_posix().casefold() in seen:
            raise ValueError("Unsafe or case-colliding source paths")
        seen.add(path.as_posix().casefold())
    destination.mkdir(parents=True)
    (destination / "source-tree.raw.json").write_bytes(raw_tree)

    def download(item):
        path = item["path"]
        source_url = f"https://raw.githubusercontent.com/{repository}/{revision}/" + urllib.parse.quote(path)
        body = get(source_url, 10_000_000)
        git_sha = hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest()
        if git_sha != item["sha"]:
            raise ValueError("Blob hash mismatch: " + path)
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(body)
        return {"path": path, "sha256": hashlib.sha256(body).hexdigest(), "git_blob_sha1": git_sha,
                "bytes": len(body), "url": source_url}

    with ThreadPoolExecutor(max_workers=8) as pool:
        files = list(pool.map(download, items))
    data = {"repository": repository, "revision": revision, "source_root": str(destination.relative_to(ROOT)),
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "method": "immutable_git_tree_all_solidity_and_manifests",
            "tree_url": url, "tree_sha256": hashlib.sha256(raw_tree).hexdigest(),
            "selection_rule": "Every .sol file and fixed build/dependency manifest basename, before production filtering; independent of target/diff/outcome",
            "manifest_basenames": sorted(MANIFESTS), "tree_entry_count": len(tree["tree"]), "files": files,
            "omitted_non_source_entry_count": len(tree["tree"]) - len(items), "archive_bytes": None,
            "claim": "All Solidity/build manifests acquired with verified Git blob hashes; dependency closure and semantic qualification separate"}
    with provenance_path.open("x") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository")
    parser.add_argument("revision")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = fetch(args.repository, args.revision, args.destination)
    print(json.dumps({"source_root": result["source_root"], "files": len(result["files"])}))

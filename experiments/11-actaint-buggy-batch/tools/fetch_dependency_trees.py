"""Download immutable public repository source archives without running their code."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
from urllib.request import Request, urlopen


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(job: dict, output: Path) -> dict:
    repo, commit, key = job["repo"], job["commit"], job["key"]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("An explicit repository and full immutable commit are required")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", key):
        raise ValueError("Unsafe cache key")
    destination = output / key
    if destination.exists():
        saved = json.loads((destination / "receipt.json").read_text())
        if saved["repository"] != repo or saved["commit"] != commit:
            raise ValueError("Existing cache identity differs")
        for name, expected in saved["files_sha256"].items():
            p = destination / "tree" / name
            if p.is_symlink() or digest(p.read_bytes()) != expected:
                raise ValueError("Cached source tree changed")
        return saved
    url = f"https://codeload.github.com/{repo}/tar.gz/{commit}"
    request = Request(url, headers={"User-Agent": "ACTaint-research-source-restoration"})
    with urlopen(request, timeout=90) as response:
        body = response.read(150_000_001)
    if len(body) > 150_000_000:
        raise ValueError("Source archive exceeds explicit download bound")
    files = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
        for member in archive:
            parts = PurePosixPath(member.name).parts
            if not parts or member.name.startswith("/") or ".." in parts:
                raise ValueError("Unsafe archive path")
            # Never follow archived links or extract executables as runnable scripts.
            if not member.isfile() or len(parts) < 2:
                continue
            relative = PurePosixPath(*parts[1:])
            if relative.suffix not in {".sol", ".json", ".lock", ".toml"} and relative.name not in {
                ".gitmodules", "remappings.txt", "yarn.lock", "pnpm-lock.yaml",
            }:
                continue
            if member.size > 30_000_000:
                raise ValueError("Individual source/lock file exceeds bound")
            total += member.size
            if total > 250_000_000 or len(files) > 20000:
                raise ValueError("Expanded source archive exceeds bound")
            if str(relative) in files:
                raise ValueError("Duplicate archive path")
            files[str(relative)] = archive.extractfile(member).read()
    destination.mkdir(parents=True, exist_ok=False)
    tree = destination / "tree"
    tree.mkdir()
    for name, data in files.items():
        path = tree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    receipt = {"repository": repo, "commit": commit, "archive_url": url,
               "archive_sha256": digest(body), "archive_bytes": len(body),
               "source_only": True, "scripts_executed": False,
               "files_sha256": {name: digest(data) for name, data in sorted(files.items())}}
    (destination / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError("Use a new report file")
    jobs = json.loads(args.plan.read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    def one(job):
        try:
            receipt = fetch(job, args.output)
            row = {"key": job["key"], "status": "downloaded_and_hashed", **receipt}
            print(json.dumps({"key": job["key"], "status": row["status"],
                              "files": len(receipt["files_sha256"]) }), flush=True)
            return row
        except Exception as error:
            row = {**job, "status": "failed", "error_type": type(error).__name__, "error": str(error)}
            print(json.dumps({k: v for k, v in row.items() if k != "files_sha256"}), flush=True)
            return row
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(one, jobs))
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps({"schema_version": 1, "results": results}, indent=2) + "\n")
    return int(any(r["status"] == "failed" for r in results))


if __name__ == "__main__":
    raise SystemExit(main())

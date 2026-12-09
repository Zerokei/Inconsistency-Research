"""Restore Solidity-only npm sources using immutable lockfile integrity values."""
from __future__ import annotations
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def fetch(job, cache):
    if not re.fullmatch(r"[\w-]+", job["key"]):
        raise ValueError("Unsafe package cache key")
    parts = urlsplit(job["url"])
    if parts.scheme != "https" or parts.hostname not in {"registry.yarnpkg.com", "registry.npmjs.org"} or parts.username or parts.password:
        raise ValueError("Only public official package registries are accepted")
    dest = cache / job["key"]
    if dest.exists():
        record = json.loads((dest / "receipt.json").read_text())
        if record["package"] != job["package"] or record["version"] != job["version"] or record["integrity"] != job["integrity"]:
            raise ValueError("Cached package identity differs")
        for path, expected in record["files_sha256"].items():
            p = dest / "source" / path
            if p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest() != expected:
                raise ValueError("Cached package source changed")
        return record
    with urlopen(Request(job["url"], headers={"User-Agent": "ACTaint-research-source-restoration"}), timeout=60) as response:
        body = response.read(50_000_001)
    if len(body) > 50_000_000:
        raise ValueError("Package archive exceeds bound")
    integrity = job["integrity"]
    if integrity.startswith("sha512-"):
        actual = "sha512-" + base64.b64encode(hashlib.sha512(body).digest()).decode()
    elif integrity.startswith("sha1hex-"):
        actual = "sha1hex-" + hashlib.sha1(body).hexdigest()
    else:
        raise ValueError("Unsupported lockfile integrity format")
    if actual != integrity:
        raise ValueError("Package bytes do not match the original lockfile integrity")
    files = {}
    metadata = None
    with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError("Unsafe package archive path")
            if not member.isfile() or not path.parts or path.parts[0] != "package":
                continue
            relative = PurePosixPath(*path.parts[1:])
            if relative.as_posix() == "package.json":
                metadata = json.loads(archive.extractfile(member).read())
            if relative.suffix != ".sol":
                continue
            if member.size > 10_000_000 or str(relative) in files:
                raise ValueError("Oversized or duplicate source in package")
            files[str(relative)] = archive.extractfile(member).read()
    if metadata is None or metadata.get("name") != job["package"] or metadata.get("version") != job["version"]:
        raise ValueError("Archive package identity differs from lockfile")
    dest.mkdir(parents=True, exist_ok=False)
    for relative, data in files.items():
        p = dest / "source" / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    record = {**job, "archive_sha256": hashlib.sha256(body).hexdigest(),
              "integrity_verified": True, "scripts_executed": False,
              "files_sha256": {p: hashlib.sha256(b).hexdigest() for p, b in sorted(files.items())}}
    (dest / "receipt.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    if args.report.exists():
        raise FileExistsError("Use a new package restoration report")
    args.output.mkdir(parents=True, exist_ok=True)
    jobs = json.loads(args.plan.read_text())
    def one(job):
        try:
            r = fetch(job, args.output)
            print(json.dumps({"key": job["key"], "status": "integrity_verified", "files": len(r["files_sha256"])}), flush=True)
            return {"status": "integrity_verified", **r}
        except Exception as error:
            print(json.dumps({"key": job["key"], "error_type": type(error).__name__, "error": str(error)}), flush=True)
            return {"status": "failed", **job, "error_type": type(error).__name__, "error": str(error)}
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(one, jobs))
    args.report.write_text(json.dumps({"schema_version": 1, "packages": rows}, indent=2) + "\n")
    return int(any(row["status"] == "failed" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())

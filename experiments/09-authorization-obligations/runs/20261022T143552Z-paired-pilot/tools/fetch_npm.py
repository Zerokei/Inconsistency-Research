"""Acquire exact locked Solidity dependency packages without installing or running scripts."""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
import urllib.parse
import urllib.request

RUN = Path(__file__).resolve().parents[1]


def locked(source_root, package):
    yarn = source_root / "yarn.lock"
    if yarn.exists():
        choices = []
        for block in re.split(r"\n(?=\S)", yarn.read_text()):
            header = block.splitlines()[0] if block else ""
            if not re.search(r'(?:^|[\", ])' + re.escape(package) + r"@", header):
                continue
            values = {}
            for field in ("version", "resolved", "integrity"):
                match = re.search(r"^  " + field + r' +"?([^"\n]+)"?$', block, re.MULTILINE)
                if match:
                    values[field] = match.group(1)
            if values.get("resolved") and values.get("integrity"):
                choices.append(values)
        unique = {json.dumps(x, sort_keys=True): x for x in choices}
        if len(unique) == 1:
            return next(iter(unique.values())), yarn
        if unique:
            raise ValueError("Ambiguous multiple locked versions; qualify explicitly")
    lock = source_root / "package-lock.json"
    if lock.exists():
        value = json.loads(lock.read_text())
        entry = value.get("packages", {}).get("node_modules/" + package)
        entry = entry or value.get("dependencies", {}).get(package)
        if entry and entry.get("resolved") and entry.get("integrity"):
            return {key: entry[key] for key in ("version", "resolved", "integrity")}, lock
    raise ValueError("No unambiguous integrity-pinned package in the source lockfiles")


def fetch(source_root, package):
    source_root = source_root.resolve()
    if not source_root.is_relative_to(RUN):
        raise ValueError("Source root must be inside the run")
    record, lockfile = locked(source_root, package)
    url = record["resolved"].split("#", 1)[0]
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"registry.npmjs.org", "registry.yarnpkg.com"}:
        raise ValueError("Only HTTPS public npm registries are supported")
    key = hashlib.sha256((package + "|" + record["integrity"]).encode()).hexdigest()[:20]
    destination = RUN / "acquisition/dependencies" / key
    provenance_path = destination / "package.provenance.json"
    if provenance_path.exists():
        data = json.loads(provenance_path.read_text())
        for item in data["files"]:
            if hashlib.sha256((destination / item["path"]).read_bytes()).hexdigest() != item["sha256"]:
                raise ValueError("Previously acquired package changed")
        return data
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Preserve incomplete prior acquisition")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "authorization-research/1.0"}), timeout=60) as response:
        archive = response.read(100_000_001)
    if len(archive) > 100_000_000:
        raise ValueError("Dependency archive exceeds 100 MB")
    verified = False
    for token in record["integrity"].split():
        algorithm, expected = token.split("-", 1)
        if algorithm in {"sha512", "sha384", "sha256", "sha1"}:
            if base64.b64encode(hashlib.new(algorithm, archive).digest()).decode() == expected:
                verified = True
    if not verified:
        raise ValueError("Dependency integrity mismatch")
    destination.mkdir(parents=True, exist_ok=True)
    files, skipped, size = [], [], 0
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for member in tar:
            parts = PurePosixPath(member.name).parts
            if len(parts) < 2 or member.isdir():
                continue
            relative = PurePosixPath(*parts[1:])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Unsafe package path")
            if not member.isfile():
                skipped.append(str(relative))
                continue
            size += member.size
            if size > 500_000_000:
                raise ValueError("Expanded package exceeds 500 MB")
            body = tar.extractfile(member).read()
            target = destination / str(relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as handle:
                handle.write(body)
            files.append({"path": str(relative), "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    data = {"package": package, **record, "lockfile": str(lockfile.relative_to(RUN)),
            "lockfile_sha256": hashlib.sha256(lockfile.read_bytes()).hexdigest(),
            "source_root": str(destination.relative_to(RUN)), "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "archive_bytes": len(archive), "archive_sha256": hashlib.sha256(archive).hexdigest(),
            "integrity_verified": True, "repository_scripts_executed": False, "files": files, "skipped": skipped}
    with provenance_path.open("x") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path)
    parser.add_argument("packages", nargs="+")
    args = parser.parse_args()
    for package in args.packages:
        result = fetch(args.source_root, package)
        print(json.dumps({key: result[key] for key in ("package", "version", "source_root", "integrity_verified")}))

"""Download an immutable public GitHub source archive inside this research run."""

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
import urllib.request

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]


def fetch(repository, revision, destination):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected owner/repository")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", revision):
        raise ValueError("Resolve an immutable full commit SHA before downloading")
    destination = destination.resolve()
    if not destination.is_relative_to(RUN):
        raise ValueError("Snapshots must remain in the independent run directory")
    provenance_path = destination / "snapshot.provenance.json"
    if provenance_path.exists():
        provenance = json.loads(provenance_path.read_text())
        if provenance["repository"] != repository or provenance["revision"] != revision:
            raise ValueError("Snapshot destination already belongs to another revision")
        for item in provenance["files"]:
            path = destination / item["path"]
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                raise ValueError("Existing snapshot differs; do not overwrite")
        return provenance
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Nonempty unverified destination; retain it and use a new destination")
    url = f"https://codeload.github.com/{repository}/tar.gz/{revision}"
    request = urllib.request.Request(url, headers={"User-Agent": "authorization-research-source-acquisition/1.0"})
    with urllib.request.urlopen(request, timeout=90) as response:
        archive = response.read(100_000_001)
        final_url = response.url
    if len(archive) > 100_000_000:
        raise ValueError("Archive exceeds the predeclared 100 MB download limit")
    files, skipped = [], []
    destination.mkdir(parents=True, exist_ok=True)
    total = 0
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for member in tar:
            parts = PurePosixPath(member.name).parts
            if len(parts) <= 1:
                continue
            relative = PurePosixPath(*parts[1:])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Unsafe archive member path")
            if member.isdir():
                continue
            if not member.isfile():
                skipped.append({"path": str(relative), "reason": "non-regular archive member"})
                continue
            total += member.size
            if total > 500_000_000:
                raise ValueError("Expanded source exceeds 500 MB limit")
            body = tar.extractfile(member).read()
            path = destination / str(relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                handle.write(body)
            files.append({"path": str(relative), "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    provenance = {
        "repository": repository, "revision": revision, "url": url, "resolved_url": final_url,
        "fetched_at": datetime.now(timezone.utc).isoformat(), "archive_sha256": hashlib.sha256(archive).hexdigest(),
        "archive_bytes": len(archive), "expanded_bytes": total, "files": files, "skipped_members": skipped,
        "source_root": str(destination.relative_to(ROOT)),
        "claim": "Immutable source archive only; does not by itself verify a vulnerability, fix or complete dependency closure",
    }
    with provenance_path.open("x") as handle:
        json.dump(provenance, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return provenance


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository")
    parser.add_argument("revision")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = fetch(args.repository, args.revision, args.destination)
    print(json.dumps({key: result[key] for key in ("repository", "revision", "source_root", "archive_bytes", "expanded_bytes")}
                     | {"file_count": len(result["files"]), "skipped_member_count": len(result["skipped_members"])}))

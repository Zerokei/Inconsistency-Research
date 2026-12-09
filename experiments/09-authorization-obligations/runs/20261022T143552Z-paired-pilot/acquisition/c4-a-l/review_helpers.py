"""Local, read-only snapshot checks and append-only evidence review writing."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]


def relative(path):
    return str(Path(path).resolve().relative_to(ROOT))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source(family, revision, paths):
    root = RUN / "acquisition" / "shared" / family / revision
    provenance_path = root / "snapshot.provenance.json"
    provenance = json.loads(provenance_path.read_text())
    assert provenance["revision"] == revision
    mismatches = []
    for item in provenance["files"]:
        path = root / item["path"]
        if not path.is_file() or digest(path) != item["sha256"]:
            mismatches.append(item["path"])
    if mismatches:
        raise ValueError(f"Snapshot hash mismatch: {mismatches}")
    files = []
    for rel in paths:
        path = root / rel
        if not path.is_file():
            raise FileNotFoundError(path)
        files.append({"path": relative(path), "repository_path": rel,
                      "sha256": digest(path), "bytes": path.stat().st_size})
    return {"repository": provenance["repository"], "revision": revision,
            "source_root": relative(root), "source_provenance": relative(provenance_path),
            "archive_sha256": provenance["archive_sha256"],
            "snapshot_kind": "complete_repository_archive",
            "manifest_file_count_verified": len(provenance["files"]), "files": files}


def lines(source_record, rel, needles):
    path = ROOT / source_record["source_root"] / rel
    result = []
    for number, text in enumerate(path.read_text().splitlines(), 1):
        if any(needle in text for needle in needles):
            result.append({"path": relative(path), "line": number, "text": text.strip()})
    return result


def write_review(case_id, value, version="v1"):
    split = json.loads((RUN / "protocol" / "family-split.v1.json").read_text())
    case = next(item for item in split["cases"] if item["case_id"] == case_id)
    value = {"case_id": case_id, "family": case["family"], "split": case["split"], **value,
             "reviewed_at": datetime.now(timezone.utc).isoformat(), "detector_outputs_seen": False}
    output = HERE / f"pair.review.{case_id}.{version}.json"
    with output.open("x") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return relative(output)

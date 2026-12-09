"""Compact case metadata and lossless, manifest-bound detail attachments.

Paths in case.json are relative to description/. Reference content stays v1:
moving its storage does not revise facts, reviews, or the Judge projection.
This module is stdlib-only so a Judge runner can freeze it as a helper.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Any


STORAGE_VERSION = 2
DETAIL_PATHS = {
    "source_records": "assets/source-records.json",
    "fixed_version": "assets/fixed-version.json",
    "evaluation_reference": "assets/evaluation-reference.json",
}


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def compact_judge(reference: dict) -> list[dict]:
    """Small facts index; full evidence/reviews live in the reference detail.

    Qualifying facts remain inline to avoid presenting an unconditional claim.
    Readers must compare this index with the full reference before using it.
    """
    return [{"id": f["id"], "description": f["description"],
             "locations": deepcopy(f["locations"]),
             "qualifications": [{key: deepcopy(q[key]) for key in ("kind", "statement", "affects")}
                                for q in f["qualifications"]]}
            for f in reference["findings"]]


def detail_paths(metadata: dict) -> dict[str, str]:
    """Validate the storage envelope, without reading files."""
    if not isinstance(metadata, dict):
        raise ValueError("case metadata 必须为对象")
    version = metadata.get("metadata_schema_version")
    if version is None:
        if any(isinstance(metadata.get(k), str) for k in DETAIL_PATHS):
            raise ValueError("详情路径须使用 metadata_schema_version: 2")
        if isinstance(metadata.get("evaluation_reference"), dict) and "details" in metadata["evaluation_reference"]:
            raise ValueError("外置参考须使用 metadata_schema_version: 2")
        return {}
    if type(version) is not int or version != STORAGE_VERSION:
        raise ValueError("不支持的 metadata_schema_version")
    if "source_records" not in metadata:
        raise ValueError("compact metadata 缺少 source_records")
    paths = {}
    for field, expected in DETAIL_PATHS.items():
        if field not in metadata:
            continue
        value = metadata[field]
        if field == "evaluation_reference":
            if not isinstance(value, dict) or set(value) != {"judge", "details"} or not isinstance(value["judge"], list):
                raise ValueError("compact evaluation_reference 仅允许 judge 和 details")
            value = value["details"]
        if value != expected:
            raise ValueError(f"{field} 必须使用统一详情路径 {expected}")
        paths[field] = value
    return paths


def read_detail(case_dir: Path, field: str, relative: str, manifest_row: dict | None = None) -> Any:
    if field not in DETAIL_PATHS or relative != DETAIL_PATHS[field]:
        raise ValueError("非规范或越界的详情路径")
    description = (case_dir / "description").resolve()
    expected = description / relative
    path = expected.resolve()
    # No aliases or symlink redirection, even into another attachment.
    if path != expected:
        raise ValueError("详情路径不可通过符号链接重定向")
    path.relative_to(description / "assets")
    content = path.read_bytes()
    if manifest_row is not None:
        directory = manifest_row.get("directory")
        if directory is None:
            candidates = {str(PurePosixPath(manifest_row[k]).parent.parent)
                          for k in ("case_json", "metadata_path", "description_html", "detail_path", "detail_ref")
                          if isinstance(manifest_row.get(k), str) and PurePosixPath(manifest_row[k]).parent.name == "description"}
            if len(candidates) == 1:
                directory = candidates.pop()
        if not isinstance(directory, str):
            raise ValueError("manifest 缺少案例目录")
        prefix = PurePosixPath(directory)
        if prefix.is_absolute() or ".." in prefix.parts or prefix.as_posix() != directory or "\\" in directory:
            raise ValueError("manifest 案例目录不规范")
        name = (prefix / "description" / relative).as_posix()
        assets = manifest_row.get("assets")
        if not isinstance(assets, list):
            raise ValueError("manifest assets 必须登记详情文件")
        records = [r for r in assets if isinstance(r, dict) and r.get("path") == name]
        if len(records) != 1:
            raise ValueError("详情文件未在 manifest 唯一登记：" + name)
        record = records[0]
        if record.get("sha256") != hashlib.sha256(content).hexdigest() or type(record.get("bytes")) is not int or record["bytes"] != len(content):
            raise ValueError("详情文件 manifest SHA-256/bytes 不符：" + name)
    return json.loads(content.decode("utf-8"))


def expand_metadata(metadata: dict, case_dir: Path, manifest_row: dict | None = None) -> dict:
    """Reconstitute the original metadata, validating every declared pointer."""
    paths = detail_paths(metadata)
    expanded = deepcopy(metadata)
    if not paths:
        return expanded
    expanded.pop("metadata_schema_version")
    for field, relative in paths.items():
        expanded[field] = read_detail(case_dir, field, relative, manifest_row)
    if "evaluation_reference" in paths:
        if metadata["evaluation_reference"]["judge"] != compact_judge(expanded["evaluation_reference"]):
            raise ValueError("inline Judge 事实与 evaluation-reference.json 不一致")
    return expanded


def split_metadata(expanded: dict) -> tuple[dict, dict[str, bytes]]:
    """Split hydrated metadata; callers register/write all returned attachments."""
    if "metadata_schema_version" in expanded:
        raise ValueError("split_metadata 仅接受展开后的元数据")
    if "source_records" not in expanded:
        raise ValueError("缺少 source_records")
    compact = deepcopy(expanded)
    compact["metadata_schema_version"] = STORAGE_VERSION
    files = {}
    for field, relative in DETAIL_PATHS.items():
        if field not in expanded:
            continue
        value = expanded[field]
        if isinstance(value, str):
            raise ValueError("split_metadata 不接受未展开的详情路径")
        files[relative] = json_bytes(value)
        compact[field] = ({"judge": compact_judge(value), "details": relative}
                          if field == "evaluation_reference" else relative)
    return compact, files


def register_details(row: dict, case_dir: Path, root: Path, files: dict[str, bytes]) -> None:
    """Refresh only detail-attachment registrations, preserving other assets."""
    additions = {}
    for name, content in files.items():
        if name not in DETAIL_PATHS.values():
            raise ValueError("非统一详情文件路径")
        relative = (case_dir / "description" / name).relative_to(root).as_posix()
        additions[relative] = {"path": relative, "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
    row["assets"] = [r for r in row.get("assets", []) if r["path"] not in additions] + list(additions.values())

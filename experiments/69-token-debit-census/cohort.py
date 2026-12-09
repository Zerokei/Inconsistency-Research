"""Build the registry-203 source cohort for the token-debit census.

This module defines corpus membership and provenance only.  It does not
identify token operations or make security judgments.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXP67 = ROOT / "experiments/67-public-substep-frequency"
REGISTRY_GZIP = EXP67 / "registry-203.json.gz"
EXP67_MANIFEST = EXP67 / "manifest.json"
REGISTRY_SHA256 = "05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_bytes())


def load_cohort() -> dict[str, Any]:
    """Return deduplicated (project, source SHA) units and scope metadata.

    ``names67`` maps target and inherited contract names from experiment 67
    onto the same source unit. ``dependency_only`` contains exact line ranges
    from the registry target_scope declaration, including its source hash.
    ``active`` follows experiment 67's active_scope project selection.
    """
    registry_bytes = gzip.decompress(REGISTRY_GZIP.read_bytes())
    registry = json.loads(registry_bytes)
    if registry.get("registry_version") != 203:
        raise ValueError("Expected registry version 203")
    if _sha256(registry_bytes) != REGISTRY_SHA256:
        raise ValueError("Registry 203 snapshot hash mismatch")

    exp67 = _read_json(EXP67_MANIFEST)
    runtime_active_findings = set(exp67.get("active_scope_findings", []))
    exp67_units: dict[tuple[str, str], dict[str, Any]] = {}
    for unit in exp67["units"]:
        key = (unit["project"], unit["sha"])
        current = exp67_units.setdefault(key, {
            "names": set(), "active": False, "paths": set(),
        })
        current["names"].update(unit.get("names", []))
        current["active"] = current["active"] or bool(unit.get("active_scope"))
        current["paths"].add(unit["path"])

    units: dict[tuple[str, str], dict[str, Any]] = {}
    for case in registry["cases"]:
        if not case.get("directory", "").startswith("datasets/test_cases/"):
            continue
        project = case["project"]
        for source in case.get("source_files", []):
            path = source["path"]
            expected_sha = source["sha256"]
            key = (project, expected_sha)
            file_bytes = (ROOT / path).read_bytes()
            actual_sha = _sha256(file_bytes)
            if actual_sha != expected_sha:
                raise ValueError(f"Source hash mismatch: {path}")
            row = units.setdefault(key, {
                "project": project,
                "sha": expected_sha,
                "paths": set(),
                "case_ids": set(),
                "active": False,
                "runtime_active": False,
                "names67": set(),
                "dependency_only": [],
            })
            row["paths"].add(path)
            row["case_ids"].add(case["case_id"])
            row["runtime_active"] = row["runtime_active"] or any(
                finding.split("/", 1)[0] == case["case_id"]
                for finding in runtime_active_findings
            )
            metadata = exp67_units.get(key)
            if metadata:
                row["active"] = metadata["active"]
                row["names67"].update(metadata["names"])
            scope = source.get("target_scope") or {}
            if scope.get("source_sha256") and scope["source_sha256"] != expected_sha:
                raise ValueError(f"target_scope source hash mismatch: {path}")
            source_lines = file_bytes.splitlines(keepends=True)
            for section in scope.get("dependency_only_sections", []):
                start = section["start_line"]
                end = section["end_line"]
                section_bytes = b"".join(source_lines[start - 1:end])
                if _sha256(section_bytes) != section["sha256"]:
                    raise ValueError(f"target_scope section hash mismatch: {path}:{start}-{end}")
                interval = {
                    "start_line": start,
                    "end_line": end,
                    "sha256": section["sha256"],
                    "contracts": section.get("contracts", []),
                    "original_path": section.get("original_path"),
                }
                if interval not in row["dependency_only"]:
                    row["dependency_only"].append(interval)

    result_units = []
    for key in sorted(units):
        row = units[key]
        result_units.append({
            **row,
            "case_ids": sorted(row["case_ids"]),
            "paths": sorted(row["paths"]),
            "names67": sorted(row["names67"]),
            "dependency_only": sorted(row["dependency_only"], key=lambda x: (x["start_line"], x["end_line"])),
        })

    counts = Counter()
    project_units: dict[str, int] = defaultdict(int)
    for row in result_units:
        counts["units"] += 1
        counts["active_units"] += bool(row["active"])
        counts["runtime_active_units"] += bool(row["runtime_active"])
        counts["units_with_names67"] += bool(row["names67"])
        counts["units_with_dependency_only"] += bool(row["dependency_only"])
        project_units[row["project"]] += 1
    return {
        "registry_version": 203,
        "registry_sha256": REGISTRY_SHA256,
        "registry_snapshot": str(REGISTRY_GZIP.relative_to(ROOT)),
        "exp67_manifest_sha256": _sha256(EXP67_MANIFEST.read_bytes()),
        "unit_key": ["project", "sha256"],
        "summary": {
            **dict(counts),
            "projects": len(project_units),
            "active_projects": len({r["project"] for r in result_units if r["active"]}),
            "runtime_active_projects": len({r["project"] for r in result_units if r["runtime_active"]}),
        },
        "units": result_units,
        "method_zh": (
            "解压并校验实验67冻结的registry 203快照；仅纳入目录属于test_cases的登记源码。"
            "按(project, source SHA-256)去重，逐文件核验SHA。active和names67沿用实验67的单位映射。"
            "target_scope仅保留登记的dependency-only源码行区间及其哈希和合约名。"
            "本模块不筛查扣款操作，也不据此判断授权风险。"
        ),
    }

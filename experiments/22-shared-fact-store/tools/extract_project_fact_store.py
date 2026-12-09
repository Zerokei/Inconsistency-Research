#!/usr/bin/env python3
"""Extract a focus-free, sharded project fact store from a neutral plan."""

from __future__ import annotations

import argparse
from collections import defaultdict
import copy
import importlib.metadata
import importlib.util
import json
from pathlib import Path
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[3]
PARENT_PATH = (
    REPO_ROOT
    / "experiments/17-generic-expansion-validation/tools/extract_infrastructure_retest.py"
)
PARENT_SHA256 = "c087d587a3d8af8ec7628df74f660d46d20043344ccb41d1f0b1e97239ec6d2e"


def sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if sha256_file(PARENT_PATH) != PARENT_SHA256:
    raise RuntimeError("frozen target-scoped extractor changed")

PARENT = load_module("exp22_frozen_target_scope", PARENT_PATH)
BASE = PARENT.BASE


def shard_key(identifier: str | None) -> str:
    if not identifier or "-" not in identifier:
        return "global"
    value = identifier.split("-", 1)[1]
    # Sixteen deterministic buckets keep random-access reads small without
    # producing hundreds of tiny files for ordinary projects.
    return value[:1] if value else "global"


def function_shard_key(identifier: str | None) -> str:
    if not identifier or not identifier.startswith("fn-"):
        return "global"
    return identifier[3:]


def record_order(record: dict[str, Any]) -> tuple[Any, ...]:
    ref = record.get("source_ref") or {}
    return (
        ref.get("source_id") or "",
        ref.get("start", -1),
        ref.get("length", -1),
        record.get("id", ""),
    )


class ProjectFactStoreExtractor(PARENT.TargetScopedLaneExtractor):
    """Run complete analysis and preserve all analyzed records, without focus."""

    def analyze(self) -> None:
        if self.plan.get("schema_version") != 1:
            raise ValueError("plan schema_version must be 1")
        if "focus" in self.plan:
            raise ValueError("project fact store requires a focus-free plan")
        if not self.adapter.is_file():
            raise FileNotFoundError(self.adapter)
        for unit in self.plan["compilation_units"]:
            self._compile_unit(unit)
        self._index_functions()
        for function_id in sorted(self.functions):
            self._extract_function_facts(function_id)
        self._add_control_dependencies()
        self._resolve_calls()
        self._derive_lifecycle_facts()
        self._sort_function_refs()

    def detailed_function(self, function_id: str) -> dict[str, Any]:
        record = copy.deepcopy(self.functions[function_id])
        record["detail_status"] = "full_project_store"
        record["omitted_fact_counts"] = {
            "guard_refs": 0,
            "effect_refs": 0,
            "call_edge_refs": 0,
            "data_edge_refs": 0,
            "unresolved_refs": 0,
            "variable_read_refs": 0,
        }
        return record

    def function_shards(self) -> dict[str, dict[str, list[dict[str, Any]]]]:
        collections = (
            "functions",
            "guards",
            "effects",
            "call_edges",
            "data_edges",
            "lifecycle_facts",
            "unresolved",
        )
        shards: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
            lambda: {key: [] for key in collections}
        )
        for function_id in sorted(self.functions):
            shards[function_shard_key(function_id)]["functions"].append(
                self.detailed_function(function_id)
            )
        for record in self.guards.values():
            shards[function_shard_key(record.get("function_ref"))]["guards"].append(record)
        for record in self.effects.values():
            shards[function_shard_key(record.get("function_ref"))]["effects"].append(record)
        for record in self.call_edges.values():
            shards[function_shard_key(record.get("source_function_ref"))]["call_edges"].append(
                record
            )
        for record in self.data_edges.values():
            shards[function_shard_key(record.get("function_ref"))]["data_edges"].append(record)
        for record in self.lifecycle_facts.values():
            shards[function_shard_key(record.get("function_ref"))]["lifecycle_facts"].append(
                record
            )
        call_sources = {
            item["id"]: item["source_function_ref"] for item in self.call_edges.values()
        }
        for record in self.unresolved.values():
            owner = record.get("function_ref") or call_sources.get(record.get("call_edge_ref"))
            shards[function_shard_key(owner)]["unresolved"].append(record)
        for shard in shards.values():
            for collection in collections:
                shard[collection] = sorted(shard[collection], key=record_order)
        return dict(shards)

    def variable_shards(self) -> dict[str, list[dict[str, Any]]]:
        result: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for record in self.variables.values():
            result[shard_key(record["id"])].append(record)
        return {
            key: sorted(values, key=record_order) for key, values in result.items()
        }

    def reverse_call_shards(self) -> dict[str, list[dict[str, Any]]]:
        grouped: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
            lambda: defaultdict(list)
        )
        for call in self.call_edges.values():
            targets = set(call.get("dispatch_candidate_refs", []))
            if call.get("target_function_ref"):
                targets.add(call["target_function_ref"])
            for target in targets:
                grouped[function_shard_key(target)][target].append(
                    {
                        "call_edge_ref": call["id"],
                        "source_function_ref": call["source_function_ref"],
                        "kind": call["kind"],
                        "caller_context": call["caller_context"],
                        "source_ref": call["source_ref"],
                    }
                )
        output: dict[str, list[dict[str, Any]]] = {}
        for key, targets in grouped.items():
            output[key] = [
                {
                    "target_function_ref": target,
                    "incoming": sorted(
                        incoming,
                        key=lambda item: (
                            record_order(item),
                            item["source_function_ref"],
                            item["call_edge_ref"],
                        ),
                    ),
                }
                for target, incoming in sorted(targets.items())
            ]
        return output

    def state_relation_shards(self) -> dict[str, list[dict[str, Any]]]:
        readers: dict[str, set[str]] = defaultdict(set)
        writers: dict[str, set[str]] = defaultdict(set)
        for function_id, record in self.functions.items():
            for variable_ref in record["state_read_refs"]:
                readers[variable_ref].add(function_id)
            for variable_ref in record["state_write_refs"]:
                writers[variable_ref].add(function_id)
        output: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for variable_ref in sorted(set(readers) | set(writers)):
            output[shard_key(variable_ref)].append(
                {
                    "variable_ref": variable_ref,
                    "reader_function_refs": sorted(readers[variable_ref]),
                    "writer_function_refs": sorted(writers[variable_ref]),
                }
            )
        return dict(output)


def write_shards(
    output_dir: Path,
    subdir: str,
    schema_version: str,
    case_id: str,
    shards: dict[str, Any],
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for key, value in sorted(shards.items()):
        payload = {
            "schema_version": schema_version,
            "case_id": case_id,
            "shard": key,
            "records": value,
        }
        path = output_dir / subdir / f"{key}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(BASE.canonical_bytes(payload))
        records.append(
            {
                "shard": key,
                "path": str(path.relative_to(output_dir)),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
        )
    return records


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    plan_path = args.plan if args.plan.is_absolute() else REPO_ROOT / args.plan
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(f"refusing to overwrite non-empty store: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    extractor = ProjectFactStoreExtractor(REPO_ROOT, plan_path, plan)
    extractor.analyze()

    function_shards = write_shards(
        output_dir,
        "functions",
        "project-function-fact-shard-v1",
        plan["case_id"],
        extractor.function_shards(),
    )
    variable_shards = write_shards(
        output_dir,
        "variables",
        "project-variable-shard-v1",
        plan["case_id"],
        extractor.variable_shards(),
    )
    reverse_call_shards = write_shards(
        output_dir,
        "reverse-calls",
        "project-reverse-call-shard-v1",
        plan["case_id"],
        extractor.reverse_call_shards(),
    )
    state_relation_shards = write_shards(
        output_dir,
        "state-relations",
        "project-state-relation-shard-v1",
        plan["case_id"],
        extractor.state_relation_shards(),
    )
    shard_records = (
        function_shards + variable_shards + reverse_call_shards + state_relation_shards
    )
    catalog = {
        "schema_version": "project-fact-store-v1",
        "case_id": plan["case_id"],
        "provenance": {
            "plan_sha256": extractor._hash(plan_path),
            "extractor_sha256": extractor._hash(Path(__file__)),
            "parent_extractor_sha256": PARENT_SHA256,
            "adapter_sha256": extractor._hash(extractor.adapter),
            "slither_version": importlib.metadata.version("slither-analyzer"),
            "crytic_compile_version": importlib.metadata.version("crytic-compile"),
            "focus_count": 0,
        },
        "compilation_units": sorted(
            extractor.compilation_units, key=lambda item: item["unit_id"]
        ),
        "sources": sorted(extractor.sources.values(), key=lambda item: item["id"]),
        "function_index": extractor._function_index(),
        "shards": {
            "functions": function_shards,
            "variables": variable_shards,
            "reverse_calls": reverse_call_shards,
            "state_relations": state_relation_shards,
        },
        "metrics": {
            "compilation_units": len(extractor.compilation_units),
            "sources": len(extractor.sources),
            "functions": len(extractor.functions),
            "target_functions": sum(
                item["target_scope"] == "target" for item in extractor.functions.values()
            ),
            "variables": len(extractor.variables),
            "guards": len(extractor.guards),
            "effects": len(extractor.effects),
            "call_edges": len(extractor.call_edges),
            "data_edges": len(extractor.data_edges),
            "lifecycle_facts": len(extractor.lifecycle_facts),
            "unresolved": len(extractor.unresolved),
            "shard_files": len(shard_records),
            "shard_bytes": sum(item["bytes"] for item in shard_records),
            "serialized_bytes": 0,
            "store_bytes": 0,
        },
    }
    catalog_path = output_dir / "catalog.json"
    for _ in range(8):
        catalog_path.write_bytes(BASE.canonical_bytes(catalog))
        size = catalog_path.stat().st_size
        total = size + catalog["metrics"]["shard_bytes"]
        if (
            catalog["metrics"]["serialized_bytes"] == size
            and catalog["metrics"]["store_bytes"] == total
        ):
            break
        catalog["metrics"]["serialized_bytes"] = size
        catalog["metrics"]["store_bytes"] = total
    catalog_path.write_bytes(BASE.canonical_bytes(catalog))
    print(json.dumps(catalog["metrics"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

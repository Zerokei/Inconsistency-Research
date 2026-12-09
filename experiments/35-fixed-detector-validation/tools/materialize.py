#!/usr/bin/env python3
"""Materialize experiment-35 tasks with the exact frozen experiment-34 detector."""

from __future__ import annotations

from collections import defaultdict
import math
from pathlib import Path
from typing import Any

from common35 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, load_module, rel, repo_path, sha256_file, verify, write_json


CONFIG = EXP_DIR / "config/detector-v1.json"
ATOM_DIR = EXP_DIR / "results/atoms-v1"
PACKET_DIR = EXP_DIR / "results/packets-v1"
INPUT_DIR = EXP_DIR / "inputs/packets-v1"
INDEX = EXP_DIR / "results/task-index-v1.json"
FOCUS_RETENTION = EXP_DIR / "evaluation/focus-retention-v1.json"
CONTROL_RETENTION = EXP_DIR / "evaluation/control-retention-v1.json"


def load_frozen() -> tuple[dict[str, Any], Any, dict[str, Any]]:
    config = load_json(CONFIG)
    if config["status"] != "frozen_before_materialization" or config.get("model_calls") != 0:
        raise RuntimeError("detector config is not a zero-model freeze")
    for binding in config["detector_identity"].values():
        if isinstance(binding, dict) and "path" in binding:
            verify(binding)
    for binding in config["data_bindings"].values():
        verify(binding)
    for binding in config["selection_bindings"].values():
        verify(binding)
    implementation = verify(config["detector_identity"]["generator_implementation"])
    detector = load_module("exp35_frozen_detector34", implementation)
    base_config = load_json(verify(config["detector_identity"]["generator_config"]))
    return config, detector, base_config


def load_memberships(config: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    validation = load_json(verify(config["selection_bindings"]["validation"]))["cases"]
    checkpoint = load_json(verify(config["selection_bindings"]["checkpoint"]))["cases"]
    control_selection = load_json(verify(config["selection_bindings"]["controls"]))
    controls_source = load_json(verify(config["data_bindings"]["benign_controls"]))
    selected_control_ids = set(control_selection["control_ids"])
    controls = [item for item in controls_source["controls"] if item["control_id"] in selected_control_ids]
    if {item["control_id"] for item in controls} != selected_control_ids:
        raise RuntimeError("frozen control identity missing")
    memberships: dict[str, dict[str, Any]] = defaultdict(lambda: {"validation": [], "checkpoint": [], "controls": []})
    for item in validation:
        memberships[item["sample_id"]]["validation"].append(item["finding_id"])
    for item in checkpoint:
        memberships[item["sample_id"]]["checkpoint"].append(item["finding_id"])
    for item in controls:
        memberships[item["sample_id"]]["controls"].append(item["control_id"])
    return dict(memberships), validation, checkpoint, controls


def verify_selected_sources(config: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    manifest = load_json(verify(config["data_bindings"]["dataset_manifest"]))
    cases = {item["case_id"]: item for item in manifest["cases"] if item["directory"].startswith("datasets/test_cases/")}
    for row in rows:
        case = cases.get(row["case_id"])
        if not case:
            raise RuntimeError(f"selected test case missing: {row['case_id']}")
        expected = sorted(row["source_sha256"])
        actual = sorted(item["sha256"] for item in case["source_files"])
        if expected != actual:
            raise RuntimeError(f"selected source drift: {row['case_id']}")


def load_views(detector: Any, base_config: dict[str, Any], sample_ids: set[str]) -> dict[str, Any]:
    handoff_config = detector.handoff26.load_config(repo_path(base_config["static_handoff"]["config_path"]))
    registry = detector.handoff26.load_registry(handoff_config)
    rows = {item["sample_id"]: item for item in registry["samples"]}
    missing = sample_ids - set(rows)
    if missing:
        raise RuntimeError(f"sample missing from frozen registry: {sorted(missing)}")
    return {
        sample_id: detector.ProjectView(detector.handoff26.load_context(rows[sample_id], handoff_config), base_config)
        for sample_id in sorted(sample_ids)
    }


def extra_isolation_fragments(validation: list[dict[str, Any]], checkpoint: list[dict[str, Any]]) -> list[str]:
    return sorted({item["case_id"].lower() for item in [*validation, *checkpoint]})


def materialize() -> dict[str, Any]:
    config, detector, base_config = load_frozen()
    memberships, validation, checkpoint, controls = load_memberships(config)
    verify_selected_sources(config, [*validation, *checkpoint])
    views = load_views(detector, base_config, set(memberships))
    producers = (
        detector.modifier_atoms,
        detector.privileged_atoms,
        detector.shared_route_atoms,
        detector.stored_principal_atoms,
        detector.payload_atoms,
    )
    forbidden = extra_isolation_fragments(validation, checkpoint)
    project_rows: list[dict[str, Any]] = []
    packet_rows: list[dict[str, Any]] = []
    atoms_by_sample: dict[str, list[dict[str, Any]]] = {}
    packets_by_sample: dict[str, list[dict[str, Any]]] = {}
    violations: list[dict[str, str]] = []
    for sample_id, view in views.items():
        atoms = detector.dedupe_atoms(atom for producer in producers for atom in producer(view))
        atoms_by_sample[sample_id] = atoms
        opaque = detector.stable_id("project34", view.ctx.sample_id, view.ctx.snapshot_sha256)
        for atom in atoms:
            write_json(ATOM_DIR / opaque / f"{atom['atom_id']}.json", atom)
        packets = detector.packetize(view, atoms)
        packets_by_sample[sample_id] = packets
        families: dict[str, int] = defaultdict(int)
        for atom in atoms:
            families[atom["family"]] += 1
        project_rows.append(
            {
                "sample_id": sample_id,
                "case_id": view.ctx.case_id,
                "opaque_project_id": opaque,
                "memberships": memberships[sample_id],
                "atoms": len(atoms),
                "packets": len(packets),
                "families": dict(sorted(families.items())),
            }
        )
        for packet in packets:
            packet_path = PACKET_DIR / packet["opaque_project_id"] / f"{packet['packet_id']}.json"
            write_json(packet_path, packet)
            rendered = detector.render_packet(packet)
            input_path = INPUT_DIR / f"{packet['packet_id']}.txt"
            input_path.parent.mkdir(parents=True, exist_ok=True)
            input_path.write_text(rendered, encoding="utf-8")
            for fragment in detector.model_input_violations(rendered, base_config):
                violations.append({"packet_id": packet["packet_id"], "fragment": fragment})
            lowered = rendered.lower()
            for fragment in forbidden:
                if fragment in lowered:
                    violations.append({"packet_id": packet["packet_id"], "fragment": fragment})
            packet_rows.append(
                {
                    "packet_id": packet["packet_id"],
                    "sample_id": sample_id,
                    "opaque_project_id": packet["opaque_project_id"],
                    "packet_family": packet["packet_family"],
                    "atoms": [
                        {
                            "atom_id": atom["atom_id"],
                            "family": atom["family"],
                            "entry_refs": atom["entry_refs"],
                            "evidence_refs": atom["source_unit_refs"],
                        }
                        for atom in packet["atoms"]
                    ],
                    "packet": {"path": rel(packet_path), "sha256": sha256_file(packet_path), "bytes": packet_path.stat().st_size},
                    "model_input": {"path": rel(input_path), "sha256": sha256_file(input_path), "bytes": input_path.stat().st_size},
                    "source_bytes": packet["source_bytes"],
                    "estimated_source_tokens": math.ceil(packet["source_bytes"] / 4),
                }
            )
    project_rows.sort(key=lambda item: item["sample_id"])
    packet_rows.sort(key=lambda item: (item["model_input"]["bytes"], item["packet_id"]))
    index = {
        "schema_version": "fixed-detector-task-index-v1",
        "status": "materialized_zero_model",
        "bindings": {
            "detector_config": {"path": rel(CONFIG), "sha256": sha256_file(CONFIG)},
            "frozen_generator": config["detector_identity"]["generator_implementation"],
            "frozen_prompt": config["detector_identity"]["prompt"],
            "frozen_schema": config["detector_identity"]["response_schema"],
            "selections": config["selection_bindings"],
        },
        "projects": project_rows,
        "packets": packet_rows,
        "totals": {
            "projects": len(project_rows),
            "atoms": sum(item["atoms"] for item in project_rows),
            "packets": len(packet_rows),
            "model_input_bytes": sum(item["model_input"]["bytes"] for item in packet_rows),
            "source_bytes": sum(item["source_bytes"] for item in packet_rows),
        },
        "production_isolation": {"violation_count": len(violations), "violations": violations},
        "model_calls": 0,
    }
    write_json(INDEX, index)
    focus = evaluate_focus(config, validation, checkpoint, atoms_by_sample, packets_by_sample)
    control = evaluate_controls(config, controls, views, atoms_by_sample, packets_by_sample)
    return {"index": index, "focus": focus, "control": control}


def evaluate_focus(
    config: dict[str, Any],
    validation: list[dict[str, Any]],
    checkpoint: list[dict[str, Any]],
    atoms_by_sample: dict[str, list[dict[str, Any]]],
    packets_by_sample: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    oracle = load_json(verify(config["data_bindings"]["focus_oracle"]))
    oracle_cases = {item["sample_id"]: item for item in oracle["cases"]}
    rows = []
    for cohort, selected in (("validation", validation), ("checkpoint", checkpoint)):
        for expected in selected:
            record = oracle_cases[expected["sample_id"]]
            names = sorted({trace["focus_canonical_name"] for trace in record["oracle_entrypoint_traces"]})
            atoms = atoms_by_sample[expected["sample_id"]]
            packets = packets_by_sample[expected["sample_id"]]
            atom_matches = [
                atom["atom_id"] for atom in atoms if set(names).intersection(atom["source_function_names"])
            ]
            packet_matches = [
                packet["packet_id"]
                for packet in packets
                if set(names).intersection(unit["canonical_name"] for unit in packet["source_units"])
            ]
            rows.append(
                {
                    "cohort": cohort,
                    "sample_id": expected["sample_id"],
                    "case_id": expected["case_id"],
                    "finding_id": expected["finding_id"],
                    "focus_canonical_names": names,
                    "scheduled": bool(atoms),
                    "focus_in_atom": bool(atom_matches),
                    "focus_in_packet": bool(packet_matches),
                    "matching_atom_ids": atom_matches,
                    "matching_packet_ids": packet_matches,
                }
            )
    result = {
        "schema_version": "fixed-detector-focus-retention-v1",
        "status": "complete_zero_model",
        "metric_boundary": "Focus-function retention is a necessary scheduling check, not a claim that all decisive authorization evidence is complete.",
        "bindings": {
            "focus_oracle": config["data_bindings"]["focus_oracle"],
            "task_index": {"path": rel(INDEX), "sha256": sha256_file(INDEX)},
        },
        "cases": rows,
        "summary": {
            cohort: {
                "cases": sum(item["cohort"] == cohort for item in rows),
                "scheduled": sum(item["cohort"] == cohort and item["scheduled"] for item in rows),
                "focus_in_atom": sum(item["cohort"] == cohort and item["focus_in_atom"] for item in rows),
                "focus_in_packet": sum(item["cohort"] == cohort and item["focus_in_packet"] for item in rows),
            }
            for cohort in ("validation", "checkpoint")
        },
    }
    write_json(FOCUS_RETENTION, result)
    return result


def evaluate_controls(
    config: dict[str, Any],
    controls: list[dict[str, Any]],
    views: dict[str, Any],
    atoms_by_sample: dict[str, list[dict[str, Any]]],
    packets_by_sample: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    rows = []
    for control in controls:
        view = views[control["sample_id"]]
        target_refs = {view.alias_to_ref.get(ref, ref) for ref in control["target_function_refs"]}
        atoms = atoms_by_sample[control["sample_id"]]
        packets = packets_by_sample[control["sample_id"]]
        atom_matches = [
            atom["atom_id"] for atom in atoms if target_refs.intersection(atom["source_function_refs"])
        ]
        packet_matches = [
            packet["packet_id"]
            for packet in packets
            if target_refs.intersection(unit["function_ref"] for unit in packet["source_units"])
        ]
        rows.append(
            {
                "control_id": control["control_id"],
                "sample_id": control["sample_id"],
                "case_id": control["case_id"],
                "scenario": control["scenario"],
                "target_function_refs": sorted(target_refs),
                "scheduled_project": bool(atoms),
                "control_in_atom": bool(atom_matches),
                "control_in_packet": bool(packet_matches),
                "matching_atom_ids": atom_matches,
                "matching_packet_ids": packet_matches,
            }
        )
    result = {
        "schema_version": "fixed-detector-control-retention-v1",
        "status": "complete_zero_model",
        "metric_boundary": "Retention only establishes whether the exact legal path can be reviewed. False-positive adjudication requires model outputs and does not count unrelated candidates in the same project.",
        "bindings": {
            "controls": config["data_bindings"]["benign_controls"],
            "task_index": {"path": rel(INDEX), "sha256": sha256_file(INDEX)},
        },
        "controls": rows,
        "summary": {
            "controls": len(rows),
            "scheduled_projects": sum(item["scheduled_project"] for item in rows),
            "control_in_atom": sum(item["control_in_atom"] for item in rows),
            "control_in_packet": sum(item["control_in_packet"] for item in rows),
        },
    }
    write_json(CONTROL_RETENTION, result)
    return result


def main() -> int:
    result = materialize()
    print(
        canonical_bytes(
            {
                "totals": result["index"]["totals"],
                "isolation": result["index"]["production_isolation"],
                "focus": result["focus"]["summary"],
                "controls": result["control"]["summary"],
            }
        ).decode("utf-8"),
        end="",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

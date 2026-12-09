"""Verify the frozen source inventory and score structural coverage from a build summary."""

import argparse
import base64
import gzip
import hashlib
import json
import re
import sys
from bisect import bisect_right
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from source_target_scope import require_scope_coverage

TARGET_IDS = {13, 31, 32, 33, 34, 80, 81, 83, 115, 133, 172}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def bound_bytes(path, expected):
    raw = path.read_bytes()
    if sha256(raw) != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")
    return raw


def require_member(raw, path, rows):
    if path not in rows:
        raise ValueError(f"Unregistered source: {path}")
    if sha256(raw) != rows[path]["sha256"]:
        raise ValueError(f"Registry source differs: {path}")


def verify_archive(record):
    path = ROOT / record["path"]
    archive = json.loads(bound_bytes(path, record["sha256"]))
    staged = {str(path.parent / "files" / item["path"]): item for item in archive["files"]}
    return {source: base64.b64decode(staged[str(ROOT / source)]["content"]) for source in record["files"]}


def contract_body(raw, contract):
    name = contract.encode()
    declarations = list(re.finditer(rb"^(?:abstract )?contract (\w+)\b", raw, re.M))
    if not declarations or declarations[-1][1] != name:
        raise ValueError(f"Expected {contract} as the final declaration in duplicate source")
    return raw[declarations[-1].start():].strip()


def verify_duplicate(duplicate, inputs, registered):
    path = duplicate["path"]
    raw = bound_bytes(ROOT / path, duplicate["sha256"])
    require_member(raw, path, registered)
    retained = inputs[duplicate["retained_path"]]
    if duplicate["equivalence"] == "same_bytes":
        same = raw == retained
    elif duplicate["equivalence"] == "same_contract_body":
        contract = duplicate["contract"]
        same = contract_body(raw, contract) == contract_body(retained, contract)
    else:
        raise ValueError(f"Unknown duplicate equivalence: {path}")
    if not same:
        raise ValueError(f"Registered duplicate source differs: {path}")


def verify_inventory(inventory):
    compressed = bound_bytes(ROOT / inventory["registry_snapshot"], inventory["registry_snapshot_sha256"])
    unpacked = gzip.decompress(compressed)
    if sha256(unpacked) != inventory["registry_sha256"]:
        raise ValueError("Unpacked registry SHA-256 mismatch")
    registry = json.loads(unpacked)
    if registry["registry_version"] != inventory["registry_version"]:
        raise ValueError("Registry version mismatch")
    cases = {case["case_id"]: case for case in registry["cases"]}
    archives = {archive["project_id"]: verify_archive(archive) for archive in inventory["source_archives"]}
    projects = {}
    for project in inventory["projects"]:
        project_id = project["project_id"]
        if project_id in projects:
            raise ValueError(f"Duplicate project: {project_id}")
        registered = {}
        for case_id in project["case_ids"]:
            case = cases[case_id]
            if case["directory"] != f"datasets/test_cases/{case_id}":
                raise ValueError(f"Case is outside the registered test population: {case_id}")
            registered.update({row["path"]: row for row in case["source_files"]})
        supplemental = archives.get(project_id, {})
        inputs, scopes = {}, {}
        for row in project["source_files"]:
            path = row["path"]
            if path in inputs or Path(path).suffix != ".sol":
                raise ValueError(f"Duplicate or unsupported source input: {path}")
            raw = bound_bytes(ROOT / path, row["sha256"])
            inputs[path] = raw
            if path in supplemental:
                if raw != supplemental[path] or row["target_scope"] is not None:
                    raise ValueError(f"Archive source or role differs: {path}")
            else:
                require_member(raw, path, registered)
                if row["target_scope"] != registered[path].get("target_scope"):
                    raise ValueError(f"Registry target scope differs: {path}")
            scopes[path] = require_scope_coverage(raw, row["target_scope"])
        duplicates = set()
        for duplicate in project["duplicate_sources"]:
            verify_duplicate(duplicate, inputs, registered)
            duplicates.add(duplicate["path"])
        if inputs.keys() & duplicates or inputs.keys() | duplicates != registered.keys() | supplemental.keys():
            raise ValueError(f"Project source inventory differs from frozen registry and archive: {project_id}")
        projects[project_id] = {"case_ids": project["case_ids"], "input_bytes": inputs, "target_scopes": scopes}
    return projects


def verify_findings(evaluation, projects, version):
    if evaluation["registry_version"] != version:
        raise ValueError("Evaluation registry version mismatch")
    reviews = []
    for path, expected in evaluation["frozen_reviews"].items():
        review = json.loads(bound_bytes(ROOT / path, expected))
        if review["registry_version"] != version:
            raise ValueError(f"Frozen review registry version mismatch: {path}")
        reviews.append({(r["case_id"], r["finding_id"]): r for r in review["findings"]})
    findings = evaluation["findings"]
    if len(findings) != len(TARGET_IDS) or {r["mechanism_id"] for r in findings} != TARGET_IDS:
        raise ValueError("Evaluation population differs from the v2 development scope")
    for finding in findings:
        key = finding["case_id"], finding["finding_id"]
        project = projects[finding["project_id"]]
        if key[0] not in project["case_ids"]:
            raise ValueError(f"Finding is outside its project bundle: {key}")
        for review in reviews:
            row = review[key]
            if row["mechanism_id"] != finding["mechanism_id"] or row["already_covered"] != finding["prior_family_covered"]:
                raise ValueError(f"Frozen finding identity or historical coverage differs: {key}")
        groups = finding["assembly_requirements"]
        anchors = [*finding["entry_points"], finding["production_edge"]["site"]]
        anchors.extend(point for group in groups for point in group["any_of"])
        for anchor in anchors:
            path, line = anchor["path"], anchor["line"]
            if path not in project["input_bytes"] or not 1 <= line <= len(project["input_bytes"][path].splitlines()):
                raise ValueError(f"Finding anchor is outside the source bundle: {anchor}")
    return findings


def has_line(span, point):
    return span["path"] == point["path"] and span["startLine"] <= point["line"] <= span["endLine"]


def indexed_sources(inputs):
    indexed = {}
    for path, raw in inputs.items():
        text = raw.decode("utf-8")
        utf16 = text.encode("utf-16-le")
        breaks = [0]
        for line in text.split("\n")[:-1]:
            breaks.append(breaks[-1] + len(line.encode("utf-16-le")) // 2 + 1)
        indexed[path] = utf16, breaks
    return indexed


def verify_span(span, sources):
    utf16, breaks = sources[span["path"]]
    start, end = span["start"], span["end"]
    if not 0 <= start < end <= len(utf16) // 2:
        raise ValueError(f"Source offsets are out of bounds: {span}")
    if (span["startLine"], span["endLine"]) != (bisect_right(breaks, start), bisect_right(breaks, end - 1)):
        raise ValueError(f"Source offsets do not match the reported lines: {span}")


def verify_packet(task, packet_dir, sources, aliases):
    raw = bound_bytes(packet_dir / f"{task['id']}.json", task["packet_sha256"])
    packet = json.loads(raw)
    if any(packet[key] != task[key] for key in ("id", "receiver", "signature", "coverage")):
        raise ValueError(f"Saved packet identity or coverage differs: {task['id']}")
    if len(packet["evidence"]) != len(task["evidence"]) or len(packet["edges"]) != len(task["edges"]):
        raise ValueError(f"Saved packet is incomplete: {task['id']}")

    def original_location(span):
        return dict(span, path=aliases[span["path"]]) if span else None

    if original_location(packet["entry"]) != task["entry"]:
        raise ValueError(f"Saved packet entry differs: {task['id']}")
    for edge, expected in zip(packet["edges"], task["edges"], strict=True):
        if (any(edge[key] != expected[key] for key in ("caller", "signature"))
                or original_location(edge["site"]) != expected["site"]):
            raise ValueError(f"Saved packet production edge differs: {task['id']}")
    for part, expected in zip(packet["evidence"], task["evidence"], strict=True):
        metadata = {key: value for key, value in part.items() if key != "source"}
        if original_location(metadata) != expected:
            raise ValueError(f"Saved packet evidence metadata differs: {task['id']}")
        utf16, _ = sources[expected["path"]]
        excerpt = utf16[expected["start"] * 2:expected["end"] * 2].decode("utf-16-le")
        if part["source"] != excerpt:
            raise ValueError(f"Saved packet evidence does not match source bytes: {task['id']}")


def verify_task(task, sources):
    evidence = task["evidence"]
    ids = {part["id"] for part in evidence}
    if len(ids) != len(evidence) or len(evidence) != task["coverage"]["evidenceItems"]:
        raise ValueError(f"Duplicate or missing task evidence: {task['id']}")
    for part in evidence:
        verify_span(part, sources)
    for span in [task["entry"], *(edge["site"] for edge in task["edges"])]:
        if span is None:
            continue
        verify_span(span, sources)
        if not set(span["evidenceIds"]) <= ids:
            raise ValueError(f"Task references missing evidence: {task['id']}")


def receiver_identity(row):
    return row["receiver"], row["signature"], row["entry"]["path"], row["entry"]["start"]


def edge_identity(edge):
    site = edge["site"]
    return edge["caller"], edge["signature"], site["path"], site["start"], site["end"]


def verify_project_summary(project, sources):
    candidates = project["candidates"]
    tasks = project["tasks"]
    if project["unresolved_count"] != len(project["unresolved"]):
        raise ValueError(f"Build summary unresolved count differs: {project['project_id']}")
    candidates_by_unit = {receiver_identity(candidate): candidate for candidate in candidates}
    if len(candidates_by_unit) != len(candidates) or sorted(candidates_by_unit) != sorted(map(receiver_identity, tasks)):
        raise ValueError(f"Build summary candidate and task identities differ: {project['project_id']}")
    for candidate in candidates:
        verify_span(candidate["entry"], sources)
        for edge in candidate["edges"]:
            verify_span(edge["site"], sources)
    for task in tasks:
        edges = candidates_by_unit[receiver_identity(task)]["edges"]
        coverage = task["coverage"]["edges"]
        if coverage != {"total": len(edges), "included": len(task["edges"])}:
            raise ValueError(f"Task edge counts disagree with its candidate: {task['id']}")
        if list(map(edge_identity, task["edges"])) != list(map(edge_identity, edges[:coverage["included"]])):
            raise ValueError(f"Task edges disagree with its candidate: {task['id']}")


def matching_edges(row, finding):
    if row["receiver"] != finding["receiver"] or row["signature"] != finding["signature"]:
        return []
    if not row["entry"] or not any(has_line(row["entry"], point) for point in finding["entry_points"]):
        return []
    expected = finding["production_edge"]
    return [
        edge for edge in row["edges"]
        if edge["caller"] == expected["caller"] and edge["signature"] == expected["signature"]
        and edge["site"] and has_line(edge["site"], expected["site"])
    ]


def complete_span(span, evidence):
    if span["coverage"] != "complete":
        return False
    parts = [evidence[ident] for ident in span["evidenceIds"]]
    position = span["start"]
    for part in sorted(parts, key=lambda item: item["start"]):
        if part["path"] != span["path"] or part["start"] > position:
            break
        position = max(position, part["end"])
    return position >= span["end"]


def score_task(task, edges, finding):
    parts = {part["id"]: part for part in task["evidence"]}
    core = complete_span(task["entry"], parts) and any(complete_span(edge["site"], parts) for edge in edges)
    missing = [
        group["name"] for group in finding["assembly_requirements"]
        if not any(has_line(part, point) for part in parts.values() for point in group["any_of"])
    ]
    return {
        "task_id": task["id"], "entry_and_site_delivered": core, "missing_evidence": missing,
        "evidence_delivered": core and not missing, "task_truncated": task["coverage"]["truncated"],
    }


def verify_target_roles(project, inputs):
    scopes = inputs["target_scopes"]
    for target in [*project["candidates"], *project["tasks"]]:
        span = target["entry"]
        if not span or not scopes[span["path"]]:
            continue
        for section in scopes[span["path"]]["dependency_only_sections"]:
            if span["startLine"] <= section["end_line"] and section["start_line"] <= span["endLine"]:
                raise ValueError(f"Dependency-only source became an independent target: {span}")


def score(summary, findings, projects, version, packet_dir):
    if summary["experiment"] != 116 or summary["registry_version"] != version:
        raise ValueError("Build summary experiment or registry version mismatch")
    rows = summary["projects"]
    observed = {row["project_id"]: row for row in rows}
    if len(rows) != len(observed) or not observed.keys() <= projects.keys():
        raise ValueError("Build summary has duplicate or unknown projects")
    packet_ids = set()
    for project_id, project in observed.items():
        inputs = projects[project_id]
        sources = indexed_sources(inputs["input_bytes"])
        aliases = {f"source-{i:04d}.sol": path for i, path in enumerate(sorted(sources), 1)}
        verify_target_roles(project, inputs)
        verify_project_summary(project, sources)
        for task in project["tasks"]:
            if (not re.fullmatch(r"xcc116-[0-9a-f]{24}", task["id"]) or task["id"] in packet_ids
                    or not re.fullmatch(r"[0-9a-f]{64}", task["packet_sha256"])):
                raise ValueError(f"Invalid or duplicate task identity: {task['id']}")
            packet_ids.add(task["id"])
            verify_task(task, sources)
            if packet_dir:
                verify_packet(task, packet_dir, sources, aliases)
    if packet_dir and {path.stem for path in packet_dir.glob("*.json")} != packet_ids:
        raise ValueError(f"Saved packet set does not match the summary: {packet_dir}")
    totals = {"population": len(findings), "projects_run": len(observed), "candidate_edges": 0,
              "assembled_edges": 0, "evidence_coverage": 0, "semantic_review": "not_measured"}
    details = []
    for finding in findings:
        row = {key: finding[key] for key in
               ("mechanism_id", "project_id", "case_id", "finding_id", "receiver", "signature", "prior_family_covered")}
        project = observed.get(finding["project_id"])
        if project is None:
            details.append(dict(row, status="project_not_run"))
            continue
        candidates = [edge for candidate in project["candidates"] for edge in matching_edges(candidate, finding)]
        tasks = []
        for task in project["tasks"]:
            edges = matching_edges(task, finding)
            if edges:
                tasks.append(score_task(task, edges, finding))
        if tasks and not candidates:
            raise ValueError(f"Task has no corresponding candidate in the summary: {row}")
        totals["candidate_edges"] += bool(candidates)
        totals["assembled_edges"] += any(task["entry_and_site_delivered"] for task in tasks)
        totals["evidence_coverage"] += any(task["evidence_delivered"] for task in tasks)
        details.append(dict(row, status="scored", matched_edges=len(candidates), matched_tasks=tasks))
    return {"totals": totals, "findings": details, "saved_packets_verified": len(packet_ids) if packet_dir else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", nargs="?", type=Path, help="Build summary.json or summary.json.gz to score")
    parser.add_argument("--packets-dir", type=Path, help="Verify saved task packets against the summary and source")
    args = parser.parse_args()
    if args.packets_dir and not args.summary:
        parser.error("--packets-dir requires a summary")
    inventory_raw = (HERE / "inventory.json").read_bytes()
    evaluation_raw = (HERE / "evaluation-map.json").read_bytes()
    inventory = json.loads(inventory_raw)
    evaluation = json.loads(evaluation_raw)
    version = inventory["registry_version"]
    projects = verify_inventory(inventory)
    findings = verify_findings(evaluation, projects, version)
    result = {
        "registry_version": version,
        "inventory_sha256": sha256(inventory_raw),
        "evaluation_sha256": sha256(evaluation_raw),
        "inventory": {"projects": len(projects), "files": sum(len(p["input_bytes"]) for p in projects.values())},
    }
    if args.summary:
        raw = args.summary.read_bytes()
        if raw.startswith(b"\x1f\x8b"):
            raw = gzip.decompress(raw)
        default_packets = args.summary.parent / "packets"
        packet_dir = args.packets_dir or (default_packets if default_packets.is_dir() else None)
        result.update(summary_sha256=sha256(raw), **score(json.loads(raw), findings, projects, version, packet_dir))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

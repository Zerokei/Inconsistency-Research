from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
EXPERIMENT = ROOT / "experiments/51-authorization-risk-contract-freeze"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_local_ref(document: dict[str, Any], reference: str) -> None:
    if not reference.startswith("#/"):
        raise AssertionError(f"non-local schema reference is not frozen: {reference}")
    cursor: Any = document
    for raw_part in reference[2:].split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if not isinstance(cursor, dict) or part not in cursor:
            raise AssertionError(f"unresolved schema reference: {reference}")
        cursor = cursor[part]


def walk_refs(value: Any) -> list[str]:
    references: list[str] = []
    if isinstance(value, dict):
        if "$ref" in value:
            references.append(value["$ref"])
        for child in value.values():
            references.extend(walk_refs(child))
    elif isinstance(value, list):
        for child in value:
            references.extend(walk_refs(child))
    return references


def current_finding_ids() -> set[tuple[str, str]]:
    identities: set[tuple[str, str]] = set()
    for path in sorted((ROOT / "datasets/test_cases").glob("*/description/case.json")):
        case = load_json(path)
        case_id = case["case_id"]
        for finding in case["evaluation_reference"]["judge"]:
            identity = (case_id, finding["id"])
            if identity in identities:
                raise AssertionError(f"duplicate current finding identity: {identity}")
            identities.add(identity)
    return identities


def main() -> None:
    schema_path = EXPERIMENT / "schema/authorization-risk-pipeline-v1.schema.json"
    inventory_path = EXPERIMENT / "references/preclassification-source-inventory-v1.json"
    manifest_path = EXPERIMENT / "manifest.json"

    schema = load_json(schema_path)
    inventory = load_json(inventory_path)
    manifest = load_json(manifest_path)

    references = sorted(set(walk_refs(schema)))
    for reference in references:
        resolve_local_ref(schema, reference)

    for artifact in inventory["artifacts"]:
        path = ROOT / artifact["path"]
        if not path.is_file():
            raise AssertionError(f"missing bound artifact: {artifact['path']}")
        actual = sha256(path)
        if actual != artifact["sha256"]:
            raise AssertionError(
                f"bound artifact hash mismatch: {artifact['path']} "
                f"expected={artifact['sha256']} actual={actual}"
            )

    current_manifest = ROOT / inventory["current_dataset"]["manifest_path"]
    if sha256(current_manifest) != inventory["current_dataset"]["manifest_sha256"]:
        raise AssertionError("current dataset manifest hash mismatch")

    prior = load_json(ROOT / "misc/writing/semantic-preclassification.json")
    prior_ids = {(record["case_id"], record["finding_id"]) for record in prior["records"]}
    current_ids = current_finding_ids()
    if prior_ids != current_ids:
        raise AssertionError(
            f"finding identity mismatch: missing={sorted(current_ids - prior_ids)} "
            f"stale={sorted(prior_ids - current_ids)}"
        )

    for artifact in manifest["freeze_artifacts"]:
        path = ROOT / artifact["path"]
        if not path.is_file():
            raise AssertionError(f"missing freeze artifact: {artifact['path']}")
        actual = sha256(path)
        if actual != artifact["sha256"]:
            raise AssertionError(
                f"freeze artifact hash mismatch: {artifact['path']} "
                f"expected={artifact['sha256']} actual={actual}"
            )

    expected_versions = set(manifest["interface_versions"])
    actual_versions = {
        definition["properties"]["schema_version"]["const"]
        for definition in schema["$defs"].values()
        if isinstance(definition, dict)
        and isinstance(definition.get("properties"), dict)
        and isinstance(definition["properties"].get("schema_version"), dict)
        and "const" in definition["properties"]["schema_version"]
    }
    if expected_versions != actual_versions:
        raise AssertionError(
            f"interface version mismatch: expected={sorted(expected_versions)} "
            f"actual={sorted(actual_versions)}"
        )

    print(
        json.dumps(
            {
                "status": "pass",
                "schema_local_refs": len(references),
                "bound_prior_artifacts": len(inventory["artifacts"]),
                "current_findings": len(current_ids),
                "prior_findings": len(prior_ids),
                "freeze_artifacts": len(manifest["freeze_artifacts"]),
                "interface_versions": sorted(actual_versions),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

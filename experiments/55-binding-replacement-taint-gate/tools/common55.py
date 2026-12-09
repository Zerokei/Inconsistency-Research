from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any


EXP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_DIR.parents[1]


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def stable_id(prefix: str, *parts: Any) -> str:
    payload = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"{prefix}-{hashlib.sha256(payload.encode()).hexdigest()[:16]}"


def relative(path: Path) -> str:
    return str(path.resolve().relative_to(REPO_ROOT))


def write_json(path: Path, value: Any, *, check: bool = False) -> None:
    payload = canonical_bytes(value)
    if check:
        if not path.is_file() or path.read_bytes() != payload:
            raise RuntimeError(f"generated artifact differs: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def binding(path: Path) -> dict[str, Any]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def normalize(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "")).lower()


def short_source_ref(value: dict[str, Any]) -> str:
    start = value["start_line"]
    end = value["end_line"]
    return f"{value['source_id']}:L{start}" + (f"-L{end}" if end != start else "")


def dedup_dicts(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[bytes] = set()
    result = []
    for value in values:
        key = canonical_bytes(value)
        if key not in seen:
            seen.add(key)
            result.append(value)
    return result


class SchemaValidationError(AssertionError):
    pass


def _resolve_ref(root: dict[str, Any], reference: str) -> dict[str, Any]:
    if not reference.startswith("#/"):
        raise SchemaValidationError(f"non-local schema reference: {reference}")
    cursor: Any = root
    for raw in reference[2:].split("/"):
        key = raw.replace("~1", "/").replace("~0", "~")
        if not isinstance(cursor, dict) or key not in cursor:
            raise SchemaValidationError(f"unresolved schema reference: {reference}")
        cursor = cursor[key]
    if not isinstance(cursor, dict):
        raise SchemaValidationError(f"schema reference is not an object: {reference}")
    return cursor


def _is_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    raise SchemaValidationError(f"unsupported schema type: {expected}")


def validate_schema(value: Any, schema: dict[str, Any], root: dict[str, Any] | None = None, path: str = "$") -> None:
    root = root or schema
    if "$ref" in schema:
        validate_schema(value, _resolve_ref(root, schema["$ref"]), root, path)
        return
    if "oneOf" in schema:
        errors = []
        successes = 0
        for candidate in schema["oneOf"]:
            try:
                validate_schema(value, candidate, root, path)
                successes += 1
            except SchemaValidationError as exc:
                errors.append(str(exc))
        if successes != 1:
            raise SchemaValidationError(f"{path}: expected exactly one oneOf match, got {successes}: {errors[:3]}")
        return
    if "const" in schema and value != schema["const"]:
        raise SchemaValidationError(f"{path}: expected const {schema['const']!r}, got {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        raise SchemaValidationError(f"{path}: {value!r} not in enum")
    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_is_type(value, item) for item in types):
            raise SchemaValidationError(f"{path}: expected type {types}, got {type(value).__name__}")
    if isinstance(value, dict):
        required = schema.get("required", [])
        missing = [key for key in required if key not in value]
        if missing:
            raise SchemaValidationError(f"{path}: missing required keys {missing}")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extra = sorted(set(value) - set(properties))
            if extra:
                raise SchemaValidationError(f"{path}: unexpected keys {extra}")
        for key, child in value.items():
            if key in properties:
                validate_schema(child, properties[key], root, f"{path}.{key}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            raise SchemaValidationError(f"{path}: too few items")
        if schema.get("uniqueItems"):
            rendered = [canonical_bytes(item) for item in value]
            if len(rendered) != len(set(rendered)):
                raise SchemaValidationError(f"{path}: duplicate array items")
        if "items" in schema:
            for index, item in enumerate(value):
                validate_schema(item, schema["items"], root, f"{path}[{index}]")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            raise SchemaValidationError(f"{path}: string shorter than minLength")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            raise SchemaValidationError(f"{path}: string does not match pattern")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            raise SchemaValidationError(f"{path}: value below minimum")


def validate_pipeline_definition(value: Any, definition: str) -> None:
    schema = load_json(
        REPO_ROOT
        / "experiments/51-authorization-risk-contract-freeze/schema/authorization-risk-pipeline-v1.schema.json"
    )
    validate_schema(value, schema["$defs"][definition], schema)


def verify_binding(value: dict[str, Any]) -> Path:
    path = REPO_ROOT / value["path"]
    if not path.is_file() or sha256_file(path) != value["sha256"]:
        raise RuntimeError(f"bound file changed: {value['path']}")
    return path

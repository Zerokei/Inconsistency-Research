"""Validate neutral instance bindings against registered Solidity declarations."""

from __future__ import annotations

from collections import deque
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess


CONFIG_PATH = "description/assets/instance-bindings.json"
IMPORTS_PATH = "description/assets/instance-binding-imports.json"
_EXPERIMENTS = Path(__file__).resolve().parents[3]
_COMPILER_ENVIRONMENTS = (
    "17-generic-expansion-validation",
    "16-gt-evidence-sufficiency-audit",
    "15-authorization-path-representation-v2",
)
_COMPILER_ADAPTER = Path(__file__).with_name("_instance_binding_ast.js")


class InstanceBindingError(ValueError):
    """The instance binding configuration failed integrity or declaration checks."""


def _path(value: object) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise InstanceBindingError(f"invalid relative path: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or path == PurePosixPath(".") or ".." in path.parts or path.as_posix() != value:
        raise InstanceBindingError(f"invalid relative path: {value!r}")
    return path


def _inside(base: Path, relative: PurePosixPath) -> Path:
    try:
        resolved = (base / relative).resolve()
    except (OSError, RuntimeError) as exc:
        raise InstanceBindingError(f"cannot resolve registered path {relative}: {exc}") from exc
    if not resolved.is_relative_to(base):
        raise InstanceBindingError(f"registered path escapes its directory: {relative}")
    return resolved


def _read(path: Path, expected_sha256: object) -> bytes:
    try:
        if not path.is_file():
            raise InstanceBindingError(f"cannot read {path}: expected a regular file")
        raw = path.read_bytes()
    except OSError as exc:
        raise InstanceBindingError(f"cannot read {path}: {exc}") from exc
    if expected_sha256 is not None and hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise InstanceBindingError(f"SHA-256 mismatch for {path}")
    return raw


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise InstanceBindingError(f"duplicate JSON member: {key!r}")
        result[key] = value
    return result


def _object(value: object, keys: set[str], label: str) -> dict:
    if not isinstance(value, dict) or set(value) != keys:
        raise InstanceBindingError(f"{label} must have exactly these keys: {', '.join(sorted(keys))}")
    return value


def _name(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.isprintable() or value != value.strip():
        raise InstanceBindingError(f"invalid {label}: {value!r}")
    return value


def _source_hashes(case: dict, directory: PurePosixPath) -> dict[str, str]:
    sources = {}
    records = case.get("source_files", [])
    if not isinstance(records, list) or any(not isinstance(record, dict) for record in records):
        raise InstanceBindingError("manifest case source_files must contain source records")
    for record in records:
        path = _path(record.get("path"))
        if not path.is_relative_to(directory / "buggy") or path.suffix != ".sol":
            raise InstanceBindingError(f"source is outside the case's registered Solidity files: {path}")
        unit = path.relative_to(directory).as_posix()
        digest = record.get("sha256")
        if unit in sources or not isinstance(digest, str) or len(digest) != 64:
            raise InstanceBindingError(f"missing source hash or duplicate registered source: {path}")
        sources[unit] = digest
    return sources


def _source_unit(value: object, sources: dict[str, str]) -> str:
    unit = _path(value).as_posix()
    if unit not in sources:
        raise InstanceBindingError(f"unregistered Solidity source unit: {unit}")
    return unit


def _references(config: dict, sources: dict[str, str]) -> tuple[dict, dict]:
    if type(config["schema_version"]) is not int or config["schema_version"] != 1:
        raise InstanceBindingError("unsupported instance bindings schema_version")
    if not isinstance(config["instances"], dict) or not isinstance(config["bindings"], list):
        raise InstanceBindingError("instances must be an object and bindings must be an array")
    instances = {}
    for instance_id, record in config["instances"].items():
        _name(instance_id, "instance ID")
        if record == {"role": "deployment_signer"}:
            continue
        instance = _object(record, {"source_unit", "contract"}, f"instance {instance_id!r}")
        instances[instance_id] = (
            _source_unit(instance["source_unit"], sources),
            _name(instance["contract"], "contract"),
        )
    bindings = {}
    for index, record in enumerate(config["bindings"]):
        row = _object(record, {"from_instance", "field", "to_instance"}, f"binding {index}")
        origin = _name(row["from_instance"], "from_instance")
        target = _name(row["to_instance"], "to_instance")
        for instance_id in (origin, target):
            if instance_id not in config["instances"]:
                raise InstanceBindingError(f"binding {index} references unknown instance {instance_id!r}")
        if origin not in instances:
            raise InstanceBindingError(f"binding {index} requires a contract as its source")
        field = _object(row["field"], {"source_unit", "declaring_contract", "name"}, f"binding {index} field")
        key = (
            origin,
            _source_unit(field["source_unit"], sources),
            _name(field["declaring_contract"], "declaring contract"),
            _name(field["name"], "field name"),
        )
        if key in bindings:
            kind = "duplicate" if bindings[key] == target else "conflicting"
            raise InstanceBindingError(f"{kind} binding for instance {origin!r} and field {key[1:]}")
        bindings[key] = target
    return instances, bindings


def _compiler_modules() -> dict[tuple[int, ...], Path]:
    modules = {}
    for experiment in _COMPILER_ENVIRONMENTS:
        environment = _EXPERIMENTS / experiment / "environment"
        exact = environment / "solcjs-exact/0.8.1"
        if (exact / "soljson.js").is_file():
            modules.setdefault((0, 8, 1), exact)
        for module in (environment / "solcjs/node_modules").glob("solc-[0-9]*"):
            parts = module.name.split("-")[1:]
            if len(parts) == 3 and all(part.isdecimal() for part in parts) and (module / "soljson.js").is_file():
                version = tuple(map(int, parts))
                if version >= (0, 4, 11):  # Older versions lack standard JSON AST output.
                    modules.setdefault(version, module)
    if not modules:
        raise InstanceBindingError("local Solidity compiler modules from experiments 15–17 are unavailable")
    return modules


def _pinned_version(error: dict, sources: dict[str, str]) -> tuple[int, ...] | None:
    """Use a compiler-reported pragma location to prioritize exact versions."""
    location = error.get("sourceLocation") or {}
    source = sources.get(location.get("file"))
    if source is None:
        return None
    pragma = source.encode()[location["start"]:location["end"]]
    tokens = pragma.partition(b";")[0].split(None, 2)
    if len(tokens) == 3 and tokens[:2] == [b"pragma", b"solidity"]:
        parts = tokens[2].removeprefix(b"=").strip().split(b".")
        if len(parts) == 3 and all(part.isdigit() for part in parts):
            return tuple(map(int, parts))
    return None


def _compile_sources(sources: dict[str, str], entry_units: list[str], *, task_evidence=False) -> dict[str, dict[str, dict]]:
    """Compile each selected source and only its registered import closure."""
    modules = _compiler_modules()
    asts = {}
    for entry in entry_units:
        request = json.dumps({"sources": sources, "entry": entry, "taskEvidence": task_evidence})
        remaining = deque(sorted(modules, reverse=True))
        while remaining:
            module = modules[remaining.popleft()]
            try:
                process = subprocess.run(
                    ["node", str(_COMPILER_ADAPTER), str(module)],
                    input=request, capture_output=True, encoding="utf-8",
                    timeout=60, check=True,
                )
                output = json.loads(process.stdout)
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                raise InstanceBindingError(f"cannot run Solidity AST compiler for {entry}: {exc}") from exc
            errors = output["errors"]
            pragma_errors = [
                error for error in errors
                if (
                    error.get("errorCode") == "5333"
                    or "Source file requires different compiler version" in error.get("message", "")
                )
            ]
            if pragma_errors:
                for error in pragma_errors:
                    pinned = _pinned_version(error, sources)
                    if pinned in remaining:
                        remaining.remove(pinned)
                        remaining.appendleft(pinned)
                continue
            if errors:
                raise InstanceBindingError(f"cannot resolve Solidity declarations for {entry}: {errors[0]['message']}")
            if entry not in output["asts"]:
                raise InstanceBindingError(f"compiler did not provide a resolved Solidity AST for {entry}")
            asts[entry] = output["asts"]
            break
        else:
            raise InstanceBindingError(f"no available Solidity compiler matches the pragmas for {entry}")
    return asts


def _contract(asts: dict[str, dict], unit: str, name: str) -> dict:
    matches = [
        node for node in asts.get(unit, {}).get("nodes", [])
        if node["nodeType"] == "ContractDefinition" and node["name"] == name
    ]
    if len(matches) != 1:
        raise InstanceBindingError(f"no unique Solidity contract declaration for {unit}:{name}")
    return matches[0]


def _is_contract_reference(field: dict, asts: dict[str, dict]) -> bool:
    type_name = field.get("typeName") or {}
    if type_name.get("nodeType") == "ElementaryTypeName":
        return type_name.get("name") == "address"
    if type_name.get("nodeType") != "UserDefinedTypeName":
        return False
    declaration = type_name.get("referencedDeclaration")
    return any(
        node["nodeType"] == "ContractDefinition"
        and node["id"] == declaration
        and node["contractKind"] in {"contract", "interface"}
        for ast in asts.values()
        for node in ast["nodes"]
    )


def _validate_declarations(sources: dict[str, str], instances: dict, bindings: dict) -> None:
    entry_units = sorted({unit for unit, _ in instances.values()})
    asts = _compile_sources(sources, entry_units)
    declarations = {}
    for instance_id, (unit, name) in instances.items():
        node = _contract(asts[unit], unit, name)
        if node["contractKind"] != "contract" or node.get("abstract") or node.get("fullyImplemented") is False:
            raise InstanceBindingError(f"instance {instance_id!r} requires a concrete contract: {unit}:{name}")
        declarations[instance_id] = node
    for (instance_id, field_unit, field_contract, name), target in bindings.items():
        owner_unit, _ = instances[instance_id]
        owner = declarations[instance_id]
        declaring = _contract(asts[owner_unit], field_unit, field_contract)
        if declaring["id"] != owner["id"] and declaring["id"] not in owner.get("linearizedBaseContracts", []):
            raise InstanceBindingError(f"{field_unit}:{field_contract} does not declare a field of instance {instance_id!r}")
        fields = [
            node for node in declaring["nodes"]
            if node["nodeType"] == "VariableDeclaration" and node["stateVariable"] and node["name"] == name
        ]
        if len(fields) != 1:
            raise InstanceBindingError(f"no unique state variable {field_unit}:{field_contract}.{name}")
        if not _is_contract_reference(fields[0], asts[owner_unit]):
            raise InstanceBindingError(f"binding requires a scalar address or contract reference: {field_unit}:{field_contract}.{name}")
        if target not in instances and fields[0]["typeName"]["nodeType"] != "ElementaryTypeName":
            raise InstanceBindingError("a deployment signer target requires an address field")


def _registered_imports(case: dict, case_root: Path, primary: dict) -> dict[str, str]:
    """Compiler-only inputs. Never eligible as instance or field source units."""
    key = f'{case["directory"]}/{IMPORTS_PATH}'
    records = [asset for asset in case.get("assets", []) if asset["path"] == key]
    if not records:
        return {}
    if len(records) != 1 or not records[0].get("sha256"):
        raise InstanceBindingError("missing digest or ambiguous binding import bundle")
    raw = _read(_inside(case_root, PurePosixPath(IMPORTS_PATH)), records[0]["sha256"])
    try:
        bundle = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise InstanceBindingError("invalid binding import bundle JSON") from exc
    _object(bundle, {"language", "sources"}, "binding import bundle")
    if bundle["language"] != "Solidity" or not isinstance(bundle["sources"], dict):
        raise InstanceBindingError("expected Solidity sources in binding import bundle")
    imports = {}
    for name, row in bundle["sources"].items():
        if _path(name).suffix != ".sol" or name in primary:
            raise InstanceBindingError(f"invalid or shadowed binding import: {name}")
        _object(row, {"content"}, "binding import entry")
        if not isinstance(row["content"], str):
            raise InstanceBindingError(f"invalid Solidity content: {name}")
        imports[name] = row["content"]
    return imports


def load_instance_bindings(case: dict, *, root: Path, expected_sha256: str | None = None) -> dict:
    """Read and validate one case's instance declarations and field bindings.

    The caller supplies the selected manifest case and, for frozen runs, the
    registered configuration hash. The compiler only consumes registered source
    bytes with matching hashes. Missing optional configuration is a no-op.
    """
    directory = _path(case.get("directory"))
    case_root = _inside(root.resolve(), directory)
    path = _inside(case_root, PurePosixPath(CONFIG_PATH))
    if expected_sha256 is None and not path.exists() and not (case_root / CONFIG_PATH).is_symlink():
        return {"schema_version": 1, "instances": {}, "bindings": []}
    raw = _read(path, expected_sha256)
    try:
        config = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise InstanceBindingError(f"invalid instance bindings JSON at {path}: {exc}") from exc
    config = _object(config, {"schema_version", "instances", "bindings"}, "instance bindings configuration")
    source_hashes = _source_hashes(case, directory)
    instances, bindings = _references(config, source_hashes)
    if instances:
        sources = {}
        for unit, digest in source_hashes.items():
            source_path = _inside(case_root, PurePosixPath(unit))
            try:
                sources[unit] = _read(source_path, digest).decode("utf-8")
            except UnicodeError as exc:
                raise InstanceBindingError(f"invalid Solidity source encoding at {unit}: {exc}") from exc
        sources.update(_registered_imports(case, case_root, sources))
        _validate_declarations(sources, instances, bindings)
    return config

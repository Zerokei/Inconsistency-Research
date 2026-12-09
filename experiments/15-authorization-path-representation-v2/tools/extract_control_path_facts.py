#!/usr/bin/env python3
"""Extract deterministic control-path facts from Slither without policy judgments."""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.metadata
import json
import os
import subprocess
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Iterable

from crytic_compile import CryticCompile
from crytic_compile.platform.solc_standard_json import SolcStandardJson
from slither.slither import Slither


SCHEMA_VERSION = "control-path-facts-v1"
DEFAULT_LIMITS = {
    "max_functions": 48,
    "max_guards": 128,
    "max_effects": 96,
    "max_call_edges": 160,
    "max_data_edges": 256,
    "max_variables": 256,
    "max_neighbors": 24,
    "max_depth": 8,
    "max_dispatch_candidates": 24,
}


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(directory: Path) -> str:
    """Match experiment 11's stable digest over relative names and file bytes."""
    digest = hashlib.sha256()
    files: list[Path] = []
    for current, dirs, names in os.walk(directory, followlinks=False):
        base = Path(current)
        if any((base / name).is_symlink() for name in dirs + names):
            raise ValueError(f"symlink in source tree: {base}")
        files.extend(base / name for name in names)
    for path in sorted(files, key=lambda item: item.relative_to(directory).as_posix()):
        relative = path.relative_to(directory).as_posix().encode("utf-8")
        payload = path.read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.hexdigest()


def registered_sources_sha256(repo_root: Path, paths: Iterable[str]) -> str:
    digest = hashlib.sha256()
    for value in sorted_unique(clean_path(path) for path in paths):
        relative = value.encode("utf-8")
        payload = (repo_root / value).read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.hexdigest()


def stable_id(kind: str, *parts: Any) -> str:
    digest = sha256_bytes(canonical_bytes(list(parts)))[:20]
    return f"{kind}-{digest}"


def sorted_unique(values: Iterable[str]) -> list[str]:
    return sorted(set(values))


def clean_path(value: str) -> str:
    return Path(value).as_posix().removeprefix("./")


def safe_str(value: Any) -> str:
    if value is None:
        return ""
    try:
        return str(value)
    except Exception:  # pragma: no cover - defensive against third-party objects
        return f"<{type(value).__name__}>"


def stable_type(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(stable_type(item) or "" for item in value) + "]"
    return safe_str(value) or None


class FactExtractor:
    def __init__(self, repo_root: Path, plan_path: Path, plan: dict[str, Any]) -> None:
        self.repo_root = repo_root.resolve()
        self.plan_path = plan_path.resolve()
        self.plan = plan
        self.limits = {**DEFAULT_LIMITS, **plan.get("limits", {})}

        self.adapter = (self.repo_root / plan["compiler_adapter"]).resolve()
        self.tools_dir = self.adapter.parent
        self.hash_cache: dict[Path, str] = {}

        self.compilation_units: list[dict[str, Any]] = []
        self.sources: dict[str, dict[str, Any]] = {}
        self.variables: dict[str, dict[str, Any]] = {}
        self.functions: dict[str, dict[str, Any]] = {}
        self.guards: dict[str, dict[str, Any]] = {}
        self.effects: dict[str, dict[str, Any]] = {}
        self.call_edges: dict[str, dict[str, Any]] = {}
        self.data_edges: dict[str, dict[str, Any]] = {}
        self.lifecycle_facts: dict[str, dict[str, Any]] = {}
        self.unresolved: dict[str, dict[str, Any]] = {}

        self.unit_runtime: dict[str, dict[str, Any]] = {}
        self.function_by_object: dict[tuple[str, int], str] = {}
        self.function_by_canonical: dict[tuple[str, str], str] = {}
        self.function_runtime: dict[str, dict[str, Any]] = {}
        self.variable_by_object: dict[tuple[str, int], str] = {}
        self.guard_nodes: dict[str, Any] = {}
        self.effect_nodes: dict[str, Any] = {}
        self.call_nodes: dict[str, Any] = {}
        self.guard_by_node: dict[tuple[str, int], list[str]] = defaultdict(list)

    def _hash(self, path: Path) -> str:
        resolved = path.resolve()
        if resolved not in self.hash_cache:
            self.hash_cache[resolved] = sha256_file(resolved)
        return self.hash_cache[resolved]

    def _canonical_source_path(self, raw_path: str, unit: dict[str, Any]) -> str:
        normalized = clean_path(raw_path)
        aliases = {clean_path(k): clean_path(v) for k, v in unit.get("source_aliases", {}).items()}
        if normalized in aliases:
            return aliases[normalized]
        for compiled, canonical in sorted(aliases.items(), key=lambda item: -len(item[0])):
            if normalized.endswith("/" + compiled) or normalized == compiled:
                return canonical

        source_dir = Path(unit["source_dir"]).resolve()
        try:
            absolute = Path(raw_path).resolve()
            return clean_path(str(absolute.relative_to(self.repo_root)))
        except (ValueError, OSError):
            pass
        try:
            candidate = (source_dir / raw_path).resolve()
            return clean_path(str(candidate.relative_to(self.repo_root)))
        except (ValueError, OSError):
            return normalized

    def _source_ref(self, value: Any, unit: dict[str, Any]) -> dict[str, Any] | None:
        source_mapping = getattr(value, "source_mapping", value)
        if source_mapping is None:
            return None
        filename = getattr(source_mapping, "filename", None)
        raw_path = None
        for attribute in ("relative", "absolute", "short", "used"):
            candidate = getattr(filename, attribute, None) if filename is not None else None
            if candidate:
                raw_path = safe_str(candidate)
                break
        if not raw_path:
            return None
        path = self._canonical_source_path(raw_path, unit)
        lines = sorted(int(line) for line in (getattr(source_mapping, "lines", []) or []) if int(line) > 0)
        start = int(getattr(source_mapping, "start", 0) or 0)
        length = int(getattr(source_mapping, "length", 0) or 0)

        candidates = [self.repo_root / path, Path(unit["source_dir"]) / raw_path, Path(raw_path)]
        source_hash = None
        for candidate in candidates:
            if candidate.is_file():
                source_hash = self._hash(candidate)
                break
        source_id = stable_id("src", path, source_hash)
        self.sources[source_id] = {"id": source_id, "path": path, "sha256": source_hash}
        return {
            "source_id": source_id,
            "start": start,
            "length": length,
            "line_start": lines[0] if lines else None,
            "line_end": lines[-1] if lines else None,
        }

    def _compile_unit(self, spec: dict[str, Any]) -> None:
        unit_id = spec["unit_id"]
        source_dir = (self.repo_root / spec["source_dir"]).resolve()
        entrypoint = clean_path(spec["entrypoint"])
        entrypoint_path = source_dir / entrypoint
        if not entrypoint_path.is_file():
            raise FileNotFoundError(f"{unit_id}: missing entrypoint {entrypoint_path}")
        actual_entrypoint_hash = self._hash(entrypoint_path)
        if actual_entrypoint_hash != spec["entrypoint_sha256"]:
            raise ValueError(
                f"{unit_id}: entrypoint hash mismatch: {actual_entrypoint_hash} != {spec['entrypoint_sha256']}"
            )

        source_tree_basis = spec.get("source_tree_basis")
        if source_tree_basis == "frozen_directory":
            actual_tree_hash = tree_sha256(source_dir)
        elif source_tree_basis == "registered_sources":
            actual_tree_hash = registered_sources_sha256(self.repo_root, spec["target_source_paths"])
        else:
            raise ValueError(f"{unit_id}: unsupported source_tree_basis {source_tree_basis!r}")
        if actual_tree_hash != spec["source_tree_sha256"]:
            raise ValueError(
                f"{unit_id}: source tree hash mismatch: {actual_tree_hash} != {spec['source_tree_sha256']}"
            )

        module_env = spec["solcjs_module_env"]
        module_path_raw = os.environ.get(module_env)
        if not module_path_raw:
            raise RuntimeError(f"{unit_id}: environment variable {module_env} is not set")
        module_path = Path(module_path_raw).resolve()
        soljson_path = module_path / "soljson.js"
        if not soljson_path.is_file():
            raise FileNotFoundError(f"{unit_id}: missing {soljson_path}")

        compiler_env = dict(os.environ)
        compiler_env["EXP15_SOLCJS_MODULE"] = str(module_path)
        version_result = subprocess.run(
            [str(self.adapter), "--version"],
            check=True,
            capture_output=True,
            text=True,
            env=compiler_env,
        )
        compiler_long_version = version_result.stdout.strip().split("Version:", maxsplit=1)[-1].strip()
        if not compiler_long_version.startswith(spec["compiler_version"] + "+"):
            raise ValueError(
                f"{unit_id}: compiler mismatch: {compiler_long_version} does not match {spec['compiler_version']}"
            )

        previous_module = os.environ.get("EXP15_SOLCJS_MODULE")
        previous_path = os.environ.get("PATH", "")
        os.environ["EXP15_SOLCJS_MODULE"] = str(module_path)
        os.environ["PATH"] = f"{self.tools_dir}:{previous_path}"
        try:
            platform = SolcStandardJson()
            platform.add_source_file(entrypoint)
            crytic = CryticCompile(
                platform,
                solc=str(self.adapter),
                solc_working_dir=str(source_dir),
                solc_remaps=spec.get("remappings", []),
                solc_disable_warnings=True,
            )
            slither = Slither(crytic)
        finally:
            os.environ["PATH"] = previous_path
            if previous_module is None:
                os.environ.pop("EXP15_SOLCJS_MODULE", None)
            else:
                os.environ["EXP15_SOLCJS_MODULE"] = previous_module

        target_source_paths = sorted_unique(clean_path(path) for path in spec["target_source_paths"])
        aliases = {clean_path(k): clean_path(v) for k, v in spec.get("source_aliases", {}).items()}
        for compiled, canonical in aliases.items():
            canonical_path = self.repo_root / canonical
            compiled_path = source_dir / compiled
            if not canonical_path.is_file() or not compiled_path.is_file():
                raise FileNotFoundError(f"{unit_id}: invalid source alias {compiled} -> {canonical}")
            if self._hash(canonical_path) != self._hash(compiled_path):
                raise ValueError(f"{unit_id}: source alias bytes differ for {compiled} -> {canonical}")

        runtime = {
            **spec,
            "source_dir": str(source_dir),
            "entrypoint": entrypoint,
            "target_source_paths": target_source_paths,
            "source_aliases": aliases,
            "slither": slither,
        }
        self.unit_runtime[unit_id] = runtime
        self.compilation_units.append(
            {
                "unit_id": unit_id,
                "compiler_version": spec["compiler_version"],
                "compiler_long_version": compiler_long_version,
                "compiler_module_sha256": self._hash(soljson_path),
                "entrypoint": entrypoint,
                "entrypoint_sha256": actual_entrypoint_hash,
                "source_tree_sha256": spec.get("source_tree_sha256"),
                "source_tree_basis": source_tree_basis,
                "target_source_paths": target_source_paths,
                "remappings": list(spec.get("remappings", [])),
            }
        )

    @staticmethod
    def _function_kind(function: Any, is_modifier: bool) -> str:
        if is_modifier:
            return "modifier"
        if getattr(function, "is_constructor", False):
            return "constructor"
        if getattr(function, "is_fallback", False):
            return "fallback"
        if getattr(function, "is_receive", False):
            return "receive"
        return "function"

    def _index_functions(self) -> None:
        for unit_id, unit in sorted(self.unit_runtime.items()):
            slither = unit["slither"]
            seen: set[int] = set()

            def register_function(
                function: Any,
                *,
                contract: Any | None,
                contract_name: str,
                is_modifier: bool,
                is_interface: bool,
            ) -> None:
                if id(function) in seen:
                    return
                seen.add(id(function))
                source_ref = self._source_ref(function, unit)
                canonical_name = safe_str(getattr(function, "canonical_name", None)) or (
                    f"{contract_name}.{safe_str(getattr(function, 'full_name', function.name))}"
                )
                signature = safe_str(getattr(function, "full_name", None)) or function.name
                visibility = safe_str(getattr(function, "visibility", ""))
                caller_principal_ref = self._context_variable_ref("msg.sender", "address")
                function_id = stable_id(
                    "fn",
                    unit_id,
                    canonical_name,
                    source_ref["source_id"] if source_ref else "",
                    source_ref["start"] if source_ref else 0,
                )
                self.function_by_object[(unit_id, id(function))] = function_id
                self.function_by_canonical[(unit_id, canonical_name)] = function_id
                target_scope = (
                    "target"
                    if source_ref
                    and clean_path(self.sources[source_ref["source_id"]]["path"])
                    in unit["target_source_paths"]
                    else "dependency"
                )
                self.function_runtime[function_id] = {
                    "unit_id": unit_id,
                    "unit": unit,
                    "function": function,
                    "contract": contract,
                    "is_modifier": is_modifier,
                    "is_interface": is_interface,
                }
                self.functions[function_id] = {
                    "id": function_id,
                    "unit_id": unit_id,
                    "contract": contract_name,
                    "canonical_name": canonical_name,
                    "signature": signature,
                    "visibility": visibility,
                    "external_entry": visibility in {"public", "external"},
                    "caller_principal_ref": caller_principal_ref,
                    "function_kind": self._function_kind(function, is_modifier),
                    "implemented": bool(getattr(function, "is_implemented", False)),
                    "target_scope": target_scope,
                    "source_ref": source_ref,
                    "parameters": [],
                    "returns": [],
                    "modifiers": [],
                    "variable_read_refs": [],
                    "state_read_refs": [],
                    "state_write_refs": [],
                    "guard_refs": [],
                    "effect_refs": [],
                    "call_edge_refs": [],
                    "data_edge_refs": [],
                    "unresolved_refs": [],
                }

            for contract in sorted(slither.contracts, key=lambda item: (item.name, safe_str(item.source_mapping))):
                declarations = [(function, False) for function in contract.functions_declared]
                declarations.extend((modifier, True) for modifier in contract.modifiers_declared)
                for function, is_modifier in declarations:
                    register_function(
                        function,
                        contract=contract,
                        contract_name=contract.name,
                        is_modifier=is_modifier,
                        is_interface=bool(getattr(contract, "is_interface", False)),
                    )

            top_level_functions: list[Any] = []
            for compilation_unit in getattr(slither, "compilation_units", []) or []:
                top_level_functions.extend(
                    getattr(compilation_unit, "functions_top_level", []) or []
                )
            for function in sorted(
                top_level_functions,
                key=lambda item: (
                    safe_str(getattr(item, "canonical_name", None)),
                    safe_str(getattr(item, "source_mapping", None)),
                ),
            ):
                register_function(
                    function,
                    contract=None,
                    contract_name="<top-level>",
                    is_modifier=False,
                    is_interface=False,
                )

        for function_id in sorted(self.functions):
            runtime = self.function_runtime[function_id]
            function = runtime["function"]
            record = self.functions[function_id]
            record["parameters"] = [
                {
                    "position": position,
                    "variable_ref": self._variable_ref(variable, function_id),
                    "name": safe_str(getattr(variable, "name", variable)),
                    "type": safe_str(getattr(variable, "type", "")),
                }
                for position, variable in enumerate(getattr(function, "parameters", []) or [])
            ]
            record["returns"] = [
                {
                    "position": position,
                    "variable_ref": self._variable_ref(variable, function_id),
                    "name": safe_str(getattr(variable, "name", variable)),
                    "type": safe_str(getattr(variable, "type", "")),
                }
                for position, variable in enumerate(getattr(function, "returns", []) or [])
            ]

    def _context_variable_ref(self, expression: str, variable_type: str) -> str:
        key = stable_id("var", "context", expression, variable_type)
        if key not in self.variables:
            self.variables[key] = {
                "id": key,
                "name": expression,
                "expression": expression,
                "type": variable_type,
                "origin": "context",
                "function_ref": None,
                "source_ref": None,
            }
        return key

    def _variable_ref(self, variable: Any, function_id: str) -> str:
        class_name = type(variable).__name__
        function = self.function_runtime[function_id]["function"]
        unit = self.function_runtime[function_id]["unit"]
        expression = safe_str(variable)
        name = safe_str(getattr(variable, "name", None)) or expression
        variable_type = stable_type(getattr(variable, "type", None))

        parameters = list(getattr(function, "parameters", []) or [])
        returns = list(getattr(function, "returns", []) or [])
        if any(variable is item for item in parameters):
            origin = "parameter"
        elif any(variable is item for item in returns):
            origin = "return"
        elif class_name == "StateVariable":
            origin = "state"
        elif class_name in {"SolidityVariable", "SolidityVariableComposed"}:
            origin = "context"
        elif class_name == "Constant":
            origin = "constant"
        elif "Temporary" in class_name:
            origin = "temporary"
        elif "Reference" in class_name:
            origin = "reference"
        elif class_name == "LocalVariable":
            origin = "local"
        else:
            origin = "unknown"

        if origin == "state":
            canonical = safe_str(getattr(variable, "canonical_name", None)) or name
            key = stable_id("var", "state", canonical, variable_type)
            owner_ref = None
        elif origin == "context":
            key = stable_id("var", "context", expression, variable_type)
            owner_ref = None
        elif origin == "constant":
            key = stable_id("var", "constant", expression, variable_type)
            owner_ref = None
        else:
            key = stable_id("var", origin, function_id, name, expression, variable_type)
            owner_ref = function_id

        self.variable_by_object[(function_id, id(variable))] = key
        if key not in self.variables:
            self.variables[key] = {
                "id": key,
                "name": name,
                "expression": expression,
                "type": variable_type,
                "origin": origin,
                "function_ref": owner_ref,
                "source_ref": self._source_ref(variable, unit),
            }
        return key

    def _read_variable_refs(self, node: Any, function_id: str) -> list[str]:
        refs: list[str] = []
        for operation in getattr(node, "irs", []) or []:
            for variable in getattr(operation, "read", []) or []:
                refs.append(self._variable_ref(variable, function_id))
        return sorted_unique(refs)

    @staticmethod
    def _call_kind(operation: Any) -> str | None:
        class_name = type(operation).__name__
        if class_name == "InternalCall":
            return "internal"
        if class_name == "LibraryCall":
            return "library"
        if class_name == "HighLevelCall":
            return "external"
        if class_name == "LowLevelCall":
            function_name = safe_str(getattr(operation, "function_name", "")).lower()
            return "delegate" if "delegate" in function_name else "low_level"
        if class_name == "Send":
            return "send"
        if class_name == "Transfer":
            return "transfer"
        if class_name == "NewContract":
            return "create"
        return None

    @staticmethod
    def _caller_context(kind: str) -> str:
        if kind in {"internal", "library", "modifier"}:
            return "preserved"
        if kind == "delegate":
            return "delegate_preserved"
        if kind in {"external", "send", "transfer", "create"}:
            return "changes_to_calling_contract"
        return "unknown"

    def _target_function_ref(self, unit_id: str, operation: Any) -> tuple[str | None, Any | None]:
        target = getattr(operation, "function", None)
        if target is None:
            return None, None
        target_ref = self.function_by_object.get((unit_id, id(target)))
        if target_ref is None:
            canonical_name = safe_str(getattr(target, "canonical_name", None))
            if canonical_name:
                target_ref = self.function_by_canonical.get((unit_id, canonical_name))
        return target_ref, target

    def _add_data_edge(
        self,
        function_id: str,
        kind: str,
        source_refs: Iterable[str],
        target_ref: str,
        source_ref: dict[str, Any] | None,
    ) -> str | None:
        sources = sorted_unique(source_refs)
        if not sources:
            return None
        edge_id = stable_id("flow", function_id, kind, sources, target_ref)
        self.data_edges[edge_id] = {
            "id": edge_id,
            "function_ref": function_id,
            "kind": kind,
            "source_refs": sources,
            "target_ref": target_ref,
            "source_ref": source_ref,
        }
        self.functions[function_id]["data_edge_refs"].append(edge_id)
        return edge_id

    def _add_call_edge(
        self,
        function_id: str,
        operation: Any,
        node: Any,
        ordinal: int,
        kind: str,
    ) -> str:
        runtime = self.function_runtime[function_id]
        unit_id = runtime["unit_id"]
        unit = runtime["unit"]
        target_ref, target = self._target_function_ref(unit_id, operation)
        target_signature = None
        if target is not None:
            target_signature = safe_str(getattr(target, "full_name", None)) or safe_str(target)
        if not target_signature:
            target_signature = safe_str(getattr(operation, "function_name", None)) or None
        destination_value = getattr(operation, "destination", None)
        destination = safe_str(destination_value) or None
        destination_refs = (
            [self._variable_ref(destination_value, function_id)] if destination_value is not None else []
        )
        source_ref = self._source_ref(node, unit)
        edge_id = stable_id(
            "call",
            function_id,
            kind,
            source_ref["source_id"] if source_ref else "",
            source_ref["start"] if source_ref else 0,
            ordinal,
            target_signature,
            destination,
        )

        actuals = list(getattr(operation, "arguments", []) or [])
        formals = list(getattr(target, "parameters", []) or []) if target is not None else []
        bindings: list[dict[str, Any]] = []
        all_actual_refs: list[str] = []
        for position, actual in enumerate(actuals):
            actual_ref = self._variable_ref(actual, function_id)
            all_actual_refs.append(actual_ref)
            formal = formals[position] if position < len(formals) else None
            formal_ref = self._variable_ref(formal, target_ref) if formal is not None and target_ref else None
            bindings.append(
                {
                    "position": position,
                    "formal_ref": formal_ref,
                    "formal_name": safe_str(getattr(formal, "name", None)) or None,
                    "actual_expression": safe_str(actual),
                    "actual_variable_refs": [actual_ref],
                }
            )

        self.call_edges[edge_id] = {
            "id": edge_id,
            "source_function_ref": function_id,
            "kind": kind,
            "target_function_ref": target_ref,
            "target_signature": target_signature,
            "destination_expression": destination,
            "destination_variable_refs": destination_refs,
            "caller_context": self._caller_context(kind),
            "argument_bindings": bindings,
            "dispatch_candidate_refs": [],
            "source_ref": source_ref,
            "unresolved_ref": None,
        }
        self.call_nodes[edge_id] = node
        self.functions[function_id]["call_edge_refs"].append(edge_id)
        self._add_data_edge(function_id, "argument_to_call", all_actual_refs, edge_id, source_ref)
        for binding in bindings:
            if binding["formal_ref"]:
                self._add_data_edge(
                    function_id,
                    "actual_to_formal",
                    binding["actual_variable_refs"],
                    binding["formal_ref"],
                    source_ref,
                )
        self._add_data_edge(function_id, "destination_to_call", destination_refs, edge_id, source_ref)
        return edge_id

    def _add_effect(
        self,
        function_id: str,
        node: Any,
        kind: str,
        target_expression: str | None,
        target_variable_ref: str | None,
        arguments: Iterable[Any],
        variable_refs: Iterable[str],
        call_edge_ref: str | None,
        ordinal: int,
    ) -> str:
        unit = self.function_runtime[function_id]["unit"]
        source_ref = self._source_ref(node, unit)
        argument_expressions = [safe_str(argument) for argument in arguments]
        effect_id = stable_id(
            "effect",
            function_id,
            kind,
            source_ref["source_id"] if source_ref else "",
            source_ref["start"] if source_ref else 0,
            ordinal,
            target_expression,
            target_variable_ref,
        )
        refs = sorted_unique(variable_refs)
        self.effects[effect_id] = {
            "id": effect_id,
            "function_ref": function_id,
            "kind": kind,
            "target_expression": target_expression,
            "target_variable_ref": target_variable_ref,
            "argument_expressions": argument_expressions,
            "variable_refs": refs,
            "call_edge_ref": call_edge_ref,
            "source_ref": source_ref,
        }
        self.effect_nodes[effect_id] = node
        self.functions[function_id]["effect_refs"].append(effect_id)
        self._add_data_edge(function_id, "value_to_effect", refs, effect_id, source_ref)
        return effect_id

    def _extract_guard(self, function_id: str, node: Any) -> None:
        runtime = self.function_runtime[function_id]
        function = runtime["function"]
        unit = runtime["unit"]
        kinds: list[str] = []
        for operation in getattr(node, "irs", []) or []:
            if type(operation).__name__ != "SolidityCall":
                continue
            name = safe_str(getattr(operation, "function", None)).lower()
            if name.startswith("require("):
                kinds.append("require")
            elif name.startswith("assert("):
                kinds.append("assert")
        node_type = safe_str(getattr(node, "type", ""))
        if node_type.endswith(".IF"):
            kinds.append("modifier_condition" if runtime["is_modifier"] else "branch")
        elif node_type.endswith(".IFLOOP"):
            kinds.append("loop_condition")
        if not kinds:
            return

        expression = safe_str(getattr(node, "expression", None))
        variable_refs = self._read_variable_refs(node, function_id)
        source_ref = self._source_ref(node, unit)
        for kind in sorted_unique(kinds):
            guard_id = stable_id(
                "guard",
                function_id,
                kind,
                source_ref["source_id"] if source_ref else "",
                source_ref["start"] if source_ref else 0,
                expression,
            )
            self.guards[guard_id] = {
                "id": guard_id,
                "function_ref": function_id,
                "kind": kind,
                "expression": expression,
                "variable_refs": variable_refs,
                "source_ref": source_ref,
            }
            self.guard_nodes[guard_id] = node
            self.guard_by_node[(function_id, id(node))].append(guard_id)
            self.functions[function_id]["guard_refs"].append(guard_id)
            self._add_data_edge(function_id, "value_to_guard", variable_refs, guard_id, source_ref)

    def _extract_function_facts(self, function_id: str) -> None:
        runtime = self.function_runtime[function_id]
        function = runtime["function"]
        unit = runtime["unit"]
        record = self.functions[function_id]

        record["variable_read_refs"] = sorted_unique(
            self._variable_ref(variable, function_id)
            for variable in (getattr(function, "variables_read", []) or [])
        )
        record["state_read_refs"] = sorted_unique(
            self._variable_ref(variable, function_id)
            for variable in (getattr(function, "state_variables_read", []) or [])
        )
        record["state_write_refs"] = sorted_unique(
            self._variable_ref(variable, function_id)
            for variable in (getattr(function, "state_variables_written", []) or [])
        )

        for node in sorted(
            getattr(function, "nodes", []) or [],
            key=lambda item: (
                (self._source_ref(item, unit) or {}).get("start", 0),
                int(getattr(item, "node_id", 0) or 0),
            ),
        ):
            self._extract_guard(function_id, node)
            node_reads = self._read_variable_refs(node, function_id)
            # Slither exposes this aggregate as a set-backed collection in some
            # versions.  Its iteration order can therefore vary across fresh
            # processes even when the source and compiler are identical.  The
            # source node does not preserve a write sequence here, so order by
            # the stable variable identity before using the ordinal in an ID.
            state_variables_written = sorted(
                getattr(node, "state_variables_written", []) or [],
                key=lambda variable: (
                    self._variable_ref(variable, function_id),
                    safe_str(variable),
                ),
            )
            for ordinal, state_variable in enumerate(state_variables_written):
                state_ref = self._variable_ref(state_variable, function_id)
                self._add_effect(
                    function_id,
                    node,
                    "state_write",
                    safe_str(state_variable),
                    state_ref,
                    [],
                    node_reads,
                    None,
                    ordinal,
                )

            for ordinal, operation in enumerate(getattr(node, "irs", []) or []):
                lvalue = getattr(operation, "lvalue", None)
                if lvalue is not None:
                    target_variable_ref = self._variable_ref(lvalue, function_id)
                    source_variable_refs = [
                        self._variable_ref(variable, function_id)
                        for variable in (getattr(operation, "read", []) or [])
                    ]
                    self._add_data_edge(
                        function_id,
                        "value_definition",
                        source_variable_refs,
                        target_variable_ref,
                        self._source_ref(node, unit),
                    )
                if type(operation).__name__ == "Return":
                    values = list(getattr(operation, "values", []) or getattr(operation, "read", []) or [])
                    refs = [self._variable_ref(value, function_id) for value in values]
                    self._add_effect(
                        function_id,
                        node,
                        "return_value",
                        "return",
                        None,
                        values,
                        refs,
                        None,
                        ordinal,
                    )
                    continue
                kind = self._call_kind(operation)
                if kind is None:
                    if type(operation).__name__ == "SolidityCall":
                        call_name = safe_str(getattr(operation, "function", None)).lower()
                        if call_name.startswith("selfdestruct(") or call_name.startswith("suicide("):
                            arguments = list(getattr(operation, "arguments", []) or [])
                            refs = [self._variable_ref(argument, function_id) for argument in arguments]
                            self._add_effect(
                                function_id,
                                node,
                                "selfdestruct",
                                call_name.split("(", maxsplit=1)[0],
                                None,
                                arguments,
                                refs,
                                None,
                                ordinal,
                            )
                    continue
                edge_id = self._add_call_edge(function_id, operation, node, ordinal, kind)
                if kind not in {"internal", "library"}:
                    if kind == "external":
                        effect_kind = "external_call"
                    elif kind == "delegate":
                        effect_kind = "delegate_call"
                    elif kind == "low_level":
                        effect_kind = "low_level_call"
                    elif kind in {"send", "transfer"}:
                        effect_kind = "asset_send"
                    else:
                        effect_kind = "contract_creation"
                    arguments = list(getattr(operation, "arguments", []) or [])
                    refs = [self._variable_ref(argument, function_id) for argument in arguments]
                    destination = safe_str(getattr(operation, "destination", None)) or None
                    self._add_effect(
                        function_id,
                        node,
                        effect_kind,
                        destination,
                        None,
                        arguments,
                        refs,
                        edge_id,
                        ordinal,
                    )

            if "ASSEMBLY" in safe_str(getattr(node, "type", "")):
                source_ref = self._source_ref(node, unit)
                unresolved_id = stable_id("unresolved", function_id, "assembly_semantics", source_ref)
                self.unresolved[unresolved_id] = {
                    "id": unresolved_id,
                    "kind": "assembly_semantics",
                    "function_ref": function_id,
                    "call_edge_ref": None,
                    "reason": "Inline assembly is indexed but its semantic effects are not expanded.",
                    "required_evidence": "manual_resolution",
                    "source_ref": source_ref,
                }
                record["unresolved_refs"].append(unresolved_id)

        for modifier in getattr(function, "modifiers", []) or []:
            target_ref = self.function_by_object.get((runtime["unit_id"], id(modifier)))
            if target_ref is None:
                modifier_canonical = safe_str(getattr(modifier, "canonical_name", None))
                if modifier_canonical:
                    target_ref = self.function_by_canonical.get(
                        (runtime["unit_id"], modifier_canonical)
                    )
            modifier_name = safe_str(getattr(modifier, "full_name", None)) or safe_str(modifier)
            record["modifiers"].append(
                {"name": modifier_name, "function_ref": target_ref, "argument_expressions": []}
            )
            source_ref = self._source_ref(function, unit)
            edge_id = stable_id("call", function_id, "modifier", modifier_name, target_ref)
            self.call_edges[edge_id] = {
                "id": edge_id,
                "source_function_ref": function_id,
                "kind": "modifier",
                "target_function_ref": target_ref,
                "target_signature": modifier_name,
                "destination_expression": None,
                "destination_variable_refs": [],
                "caller_context": "preserved",
                "argument_bindings": [],
                "dispatch_candidate_refs": [],
                "source_ref": source_ref,
                "unresolved_ref": None,
            }
            self.functions[function_id]["call_edge_refs"].append(edge_id)
            if target_ref is None:
                unresolved_id = stable_id("unresolved", edge_id, "missing_callee")
                self.unresolved[unresolved_id] = {
                    "id": unresolved_id,
                    "kind": "missing_callee",
                    "function_ref": function_id,
                    "call_edge_ref": edge_id,
                    "reason": f"Modifier target could not be resolved: {modifier_name}",
                    "required_evidence": "source",
                    "source_ref": source_ref,
                }
                self.call_edges[edge_id]["unresolved_ref"] = unresolved_id
                record["unresolved_refs"].append(unresolved_id)

    def _add_control_dependencies(self) -> None:
        for target_id, node in sorted({**self.effect_nodes, **self.call_nodes}.items()):
            if target_id in self.effects:
                function_id = self.effects[target_id]["function_ref"]
                kind = "guard_dominates_effect"
                source_ref = self.effects[target_id]["source_ref"]
            else:
                function_id = self.call_edges[target_id]["source_function_ref"]
                kind = "guard_dominates_call"
                source_ref = self.call_edges[target_id]["source_ref"]
            guard_refs: list[str] = []
            for dominator in getattr(node, "dominators", []) or []:
                guard_refs.extend(self.guard_by_node.get((function_id, id(dominator)), []))
            self._add_data_edge(function_id, kind, guard_refs, target_id, source_ref)

    def _resolve_calls(self) -> None:
        concrete_by_signature: dict[str, list[str]] = defaultdict(list)
        for function_id, record in self.functions.items():
            runtime = self.function_runtime[function_id]
            if record["implemented"] and not runtime["is_interface"] and record["function_kind"] != "modifier":
                concrete_by_signature[record["signature"]].append(function_id)

        dispatch_limit = self.limits["max_dispatch_candidates"]
        for edge_id, edge in sorted(self.call_edges.items()):
            function_id = edge["source_function_ref"]
            kind = edge["kind"]
            unresolved_kind = None
            required_evidence = "manual_resolution"
            reason = None
            if kind == "external":
                candidates = sorted_unique(
                    candidate
                    for candidate in concrete_by_signature.get(edge["target_signature"] or "", [])
                    if candidate != edge["target_function_ref"]
                )
                total_candidates = len(candidates)
                edge["dispatch_candidate_refs"] = candidates[:dispatch_limit]
                unresolved_kind = "deployment_binding" if edge["target_function_ref"] else "dynamic_dispatch"
                required_evidence = "deployment"
                reason = (
                    "External dispatch requires the runtime destination binding; "
                    f"{total_candidates} source-compatible implementation candidate(s) were indexed."
                )
            elif kind in {"low_level", "delegate", "send", "transfer"}:
                unresolved_kind = "low_level_target"
                required_evidence = "runtime"
                reason = f"{kind} target and executed code cannot be fixed from this callsite alone."
            elif kind in {"internal", "library", "modifier"} and edge["target_function_ref"] is None:
                unresolved_kind = "missing_callee"
                required_evidence = "source"
                reason = f"Static callee was not resolved for {edge['target_signature']}."

            if unresolved_kind and edge["unresolved_ref"] is None:
                unresolved_id = stable_id("unresolved", edge_id, unresolved_kind)
                self.unresolved[unresolved_id] = {
                    "id": unresolved_id,
                    "kind": unresolved_kind,
                    "function_ref": function_id,
                    "call_edge_ref": edge_id,
                    "reason": reason,
                    "required_evidence": required_evidence,
                    "source_ref": edge["source_ref"],
                }
                edge["unresolved_ref"] = unresolved_id
                self.functions[function_id]["unresolved_refs"].append(unresolved_id)

    def _derive_lifecycle_facts(self) -> None:
        for function_id, function_record in sorted(self.functions.items()):
            guard_by_state: dict[str, list[str]] = defaultdict(list)
            for guard_id in function_record["guard_refs"]:
                for variable_ref in self.guards[guard_id]["variable_refs"]:
                    if self.variables.get(variable_ref, {}).get("origin") == "state":
                        guard_by_state[variable_ref].append(guard_id)
            write_by_state: dict[str, list[str]] = defaultdict(list)
            for effect_id in function_record["effect_refs"]:
                effect = self.effects[effect_id]
                if effect["kind"] == "state_write" and effect["target_variable_ref"]:
                    write_by_state[effect["target_variable_ref"]].append(effect_id)
            for state_ref in sorted(set(guard_by_state) & set(write_by_state)):
                fact_id = stable_id("lifecycle", function_id, state_ref)
                self.lifecycle_facts[fact_id] = {
                    "id": fact_id,
                    "function_ref": function_id,
                    "state_variable_ref": state_ref,
                    "guard_refs": sorted_unique(guard_by_state[state_ref]),
                    "write_effect_refs": sorted_unique(write_by_state[state_ref]),
                    "relation": "guard_read_then_write_in_same_function",
                }

    @staticmethod
    def _record_order(record: dict[str, Any]) -> tuple[Any, ...]:
        source_ref = record.get("source_ref") or {}
        return (source_ref.get("source_id", ""), source_ref.get("start", 0), record.get("id", ""))

    def _focus_function(self, focus: dict[str, Any]) -> str:
        requested = focus["function"]
        unit_id = focus.get("unit_id")
        matches = [
            function_id
            for function_id, record in self.functions.items()
            if (record["canonical_name"] == requested or record["canonical_name"].endswith("." + requested))
            and (unit_id is None or record["unit_id"] == unit_id)
        ]
        if len(matches) != 1:
            raise ValueError(f"focus {requested!r} resolved to {len(matches)} functions: {matches}")
        return matches[0]

    def _edge_targets(self, edge: dict[str, Any]) -> list[str]:
        values = list(edge["dispatch_candidate_refs"])
        if edge["target_function_ref"]:
            values.append(edge["target_function_ref"])
        return sorted_unique(values)

    def _bounded_bfs(
        self,
        starts: Iterable[str],
        adjacency: dict[str, list[str]],
        limit: int,
        depth_limit: int,
    ) -> tuple[list[str], bool]:
        seen: set[str] = set()
        queue = deque((start, 0) for start in sorted_unique(starts))
        truncated = False
        while queue:
            current, depth = queue.popleft()
            if current in seen:
                continue
            if len(seen) >= limit:
                truncated = True
                break
            seen.add(current)
            if depth >= depth_limit:
                if adjacency.get(current):
                    truncated = True
                continue
            for neighbor in sorted_unique(adjacency.get(current, [])):
                if neighbor not in seen:
                    queue.append((neighbor, depth + 1))
        return sorted(seen), truncated

    def _bounded_records(
        self, ids: Iterable[str], records: dict[str, dict[str, Any]], limit: int
    ) -> tuple[list[str], bool, int]:
        ordered = sorted_unique(ids)
        ordered.sort(key=lambda item: self._record_order(records[item]))
        return ordered[:limit], len(ordered) > limit, len(ordered)

    def _build_capsule(self, focus: dict[str, Any]) -> dict[str, Any]:
        focus_ref = self._focus_function(focus)
        forward: dict[str, list[str]] = defaultdict(list)
        reverse: dict[str, list[str]] = defaultdict(list)
        for edge in self.call_edges.values():
            source = edge["source_function_ref"]
            for target in self._edge_targets(edge):
                forward[source].append(target)
                reverse[target].append(source)

        forward_refs, forward_truncated = self._bounded_bfs(
            [focus_ref], forward, self.limits["max_functions"], self.limits["max_depth"]
        )
        remaining = max(1, self.limits["max_functions"] - len(forward_refs))
        reverse_refs, reverse_truncated = self._bounded_bfs(
            [focus_ref], reverse, remaining, self.limits["max_depth"]
        )
        function_refs = sorted_unique(forward_refs + reverse_refs)
        if len(function_refs) > self.limits["max_functions"]:
            function_refs = function_refs[: self.limits["max_functions"]]
            reverse_truncated = True
        function_set = set(function_refs)
        forward_set = set(forward_refs)

        entrypoint_refs = sorted_unique(
            function_id
            for function_id in reverse_refs
            if self.functions[function_id]["visibility"] in {"public", "external"}
            and self.functions[function_id]["target_scope"] == "target"
        )
        if self.functions[focus_ref]["visibility"] in {"public", "external"}:
            entrypoint_refs = sorted_unique(entrypoint_refs + [focus_ref])

        call_candidates: list[str] = []
        neighbor_candidates: list[str] = []
        for edge_id, edge in self.call_edges.items():
            targets = set(self._edge_targets(edge))
            source = edge["source_function_ref"]
            if source in function_set and (not targets or targets & function_set or source in forward_set):
                call_candidates.append(edge_id)
            elif source not in function_set and focus_ref in targets:
                neighbor_candidates.append(edge_id)
        call_refs, call_truncated, call_total = self._bounded_records(
            call_candidates, self.call_edges, self.limits["max_call_edges"]
        )
        neighbor_refs, neighbor_truncated, neighbor_total = self._bounded_records(
            neighbor_candidates, self.call_edges, self.limits["max_neighbors"]
        )

        effect_candidates = [
            effect_id
            for function_id in forward_refs
            for effect_id in self.functions[function_id]["effect_refs"]
        ]
        effect_refs, effect_truncated, effect_total = self._bounded_records(
            effect_candidates, self.effects, self.limits["max_effects"]
        )

        guard_candidates: list[str] = []
        guard_seen: set[str] = set()
        prioritized_functions = [focus_ref] + entrypoint_refs + forward_refs + function_refs
        for function_id in prioritized_functions:
            for guard_id in self.functions[function_id]["guard_refs"]:
                if guard_id not in guard_seen:
                    guard_seen.add(guard_id)
                    guard_candidates.append(guard_id)
        guard_total = len(guard_candidates)
        guard_truncated = guard_total > self.limits["max_guards"]
        guard_refs = guard_candidates[: self.limits["max_guards"]]

        selected_targets = set(effect_refs) | set(call_refs) | set(neighbor_refs) | set(guard_refs)
        focus_record = self.functions[focus_ref]
        focus_targets = sorted_unique(
            [reference for reference in focus_record["guard_refs"] if reference in selected_targets]
            + [reference for reference in focus_record["effect_refs"] if reference in selected_targets]
            + [reference for reference in focus_record["call_edge_refs"] if reference in selected_targets]
        )
        prioritized_targets = focus_targets + sorted(selected_targets - set(focus_targets))
        data_by_target: dict[str, list[str]] = defaultdict(list)
        for data_id, edge in self.data_edges.items():
            data_by_target[edge["target_ref"]].append(data_id)
        for target in data_by_target:
            data_by_target[target].sort(key=lambda item: self._record_order(self.data_edges[item]))
        data_candidates: list[str] = []
        data_candidate_set: set[str] = set()

        def expand_backward(seeds: Iterable[str], edge_budget: int | None = None) -> None:
            seen_targets: set[str] = set()
            target_queue = deque(seeds)
            added = 0
            while target_queue:
                target = target_queue.popleft()
                if target in seen_targets:
                    continue
                seen_targets.add(target)
                for data_id in data_by_target.get(target, []):
                    edge = self.data_edges[data_id]
                    if data_id not in data_candidate_set:
                        data_candidate_set.add(data_id)
                        data_candidates.append(data_id)
                        added += 1
                    for source_ref in edge["source_refs"]:
                        if (
                            source_ref in self.variables or source_ref in self.guards
                        ) and source_ref not in seen_targets:
                            target_queue.append(source_ref)
                    if edge_budget is not None and added >= edge_budget:
                        return

        if focus_targets:
            per_focus_budget = max(
                8,
                self.limits["max_data_edges"] // len(focus_targets),
            )
            for target in focus_targets:
                expand_backward([target], per_focus_budget)
        expand_backward(prioritized_targets)
        data_total = len(data_candidates)
        data_truncated = data_total > self.limits["max_data_edges"]
        data_refs = data_candidates[: self.limits["max_data_edges"]]
        variable_candidates: list[str] = []
        for function_id in function_refs:
            variable_candidates.append(self.functions[function_id]["caller_principal_ref"])
        for data_id in data_refs:
            data_edge = self.data_edges[data_id]
            variable_candidates.extend(
                source_ref for source_ref in data_edge["source_refs"] if source_ref in self.variables
            )
            if data_edge["target_ref"] in self.variables:
                variable_candidates.append(data_edge["target_ref"])
        for guard_id in guard_refs:
            variable_candidates.extend(self.guards[guard_id]["variable_refs"])
        for effect_id in effect_refs:
            effect = self.effects[effect_id]
            variable_candidates.extend(effect["variable_refs"])
            if effect["target_variable_ref"]:
                variable_candidates.append(effect["target_variable_ref"])
        for edge_id in call_refs + neighbor_refs:
            for binding in self.call_edges[edge_id]["argument_bindings"]:
                variable_candidates.extend(binding["actual_variable_refs"])
                if binding["formal_ref"]:
                    variable_candidates.append(binding["formal_ref"])
        variable_refs = sorted_unique(variable_candidates)
        variable_truncated = len(variable_refs) > self.limits["max_variables"]
        variable_total = len(variable_refs)
        variable_refs = variable_refs[: self.limits["max_variables"]]

        lifecycle_refs = sorted_unique(
            fact_id
            for fact_id, fact in self.lifecycle_facts.items()
            if fact["function_ref"] in function_set
        )
        unresolved_refs = sorted_unique(
            unresolved_id
            for unresolved_id, unresolved in self.unresolved.items()
            if unresolved.get("call_edge_ref") in set(call_refs + neighbor_refs)
            or unresolved.get("function_ref") in function_set
        )

        omissions: list[str] = []
        if forward_truncated:
            omissions.append("forward function expansion reached max_functions or max_depth")
        if reverse_truncated:
            omissions.append("reverse caller expansion reached max_functions or max_depth")
        if call_truncated:
            omissions.append(f"call edges limited: kept {len(call_refs)} of {call_total}")
        if neighbor_truncated:
            omissions.append(f"neighbor call edges limited: kept {len(neighbor_refs)} of {neighbor_total}")
        if effect_truncated:
            omissions.append(f"effects limited: kept {len(effect_refs)} of {effect_total}")
        if guard_truncated:
            omissions.append(f"guards limited: kept {len(guard_refs)} of {guard_total}")
        if data_truncated:
            omissions.append(f"data edges limited: kept {len(data_refs)} of {data_total}")
        if variable_truncated:
            omissions.append(f"variables limited: kept {len(variable_refs)} of {variable_total}")

        status = "truncated" if omissions else ("complete" if effect_refs else "not_expanded")
        if not effect_refs:
            omissions.append("no supported effect was reachable from the focus function")
        capsule_id = stable_id("capsule", focus_ref, self.limits)
        if status == "truncated":
            unresolved_id = stable_id("unresolved", capsule_id, "truncation")
            self.unresolved[unresolved_id] = {
                "id": unresolved_id,
                "kind": "truncation",
                "function_ref": focus_ref,
                "call_edge_ref": None,
                "reason": "; ".join(omissions),
                "required_evidence": "manual_resolution",
                "source_ref": self.functions[focus_ref]["source_ref"],
            }
            unresolved_refs.append(unresolved_id)

        counts = {
            "entrypoints": len(entrypoint_refs),
            "functions": len(function_refs),
            "neighbors": len(neighbor_refs),
            "guards": len(guard_refs),
            "effects": len(effect_refs),
            "call_edges": len(call_refs),
            "data_edges": len(data_refs),
            "lifecycle_facts": len(lifecycle_refs),
            "variables": len(variable_refs),
            "unresolved": len(unresolved_refs),
        }
        return {
            "id": capsule_id,
            "focus_function_ref": focus_ref,
            "status": status,
            "entrypoint_refs": entrypoint_refs,
            "function_refs": function_refs,
            "neighbor_call_edge_refs": neighbor_refs,
            "guard_refs": guard_refs,
            "effect_refs": effect_refs,
            "call_edge_refs": call_refs,
            "data_edge_refs": data_refs,
            "lifecycle_fact_refs": lifecycle_refs,
            "variable_refs": variable_refs,
            "unresolved_refs": sorted_unique(unresolved_refs),
            "limits": dict(sorted(self.limits.items())),
            "counts": counts,
            "omissions": omissions,
        }

    def _sort_function_refs(self) -> None:
        for record in self.functions.values():
            for field in (
                "variable_read_refs",
                "state_read_refs",
                "state_write_refs",
                "guard_refs",
                "effect_refs",
                "call_edge_refs",
                "data_edge_refs",
                "unresolved_refs",
            ):
                record[field] = sorted_unique(record[field])
            record["modifiers"] = sorted(
                record["modifiers"], key=lambda item: (item["name"], item["function_ref"] or "")
            )

    def _function_index(self) -> list[dict[str, Any]]:
        index: list[dict[str, Any]] = []
        for record in self.functions.values():
            index.append(
                {
                    "id": record["id"],
                    "unit_id": record["unit_id"],
                    "contract": record["contract"],
                    "canonical_name": record["canonical_name"],
                    "signature": record["signature"],
                    "visibility": record["visibility"],
                    "external_entry": record["external_entry"],
                    "caller_principal_ref": record["caller_principal_ref"],
                    "function_kind": record["function_kind"],
                    "implemented": record["implemented"],
                    "target_scope": record["target_scope"],
                    "source_ref": record["source_ref"],
                    "summary_counts": {
                        "parameters": len(record["parameters"]),
                        "returns": len(record["returns"]),
                        "modifiers": len(record["modifiers"]),
                        "variable_reads": len(record["variable_read_refs"]),
                        "state_reads": len(record["state_read_refs"]),
                        "state_writes": len(record["state_write_refs"]),
                        "guards": len(record["guard_refs"]),
                        "effects": len(record["effect_refs"]),
                        "call_edges": len(record["call_edge_refs"]),
                        "data_edges": len(record["data_edge_refs"]),
                        "unresolved": len(record["unresolved_refs"]),
                    },
                }
            )
        return sorted(index, key=lambda item: item["id"])

    def _project_output(self, capsules: list[dict[str, Any]]) -> dict[str, Any]:
        function_ids = set(
            function_id for capsule in capsules for function_id in capsule["function_refs"]
        )
        call_ids = set(
            edge_id
            for capsule in capsules
            for edge_id in capsule["call_edge_refs"] + capsule["neighbor_call_edge_refs"]
        )
        effect_ids = set(effect_id for capsule in capsules for effect_id in capsule["effect_refs"])
        data_ids = set(data_id for capsule in capsules for data_id in capsule["data_edge_refs"])
        guard_ids = set(guard_id for capsule in capsules for guard_id in capsule["guard_refs"])
        lifecycle_ids = set(
            fact_id for capsule in capsules for fact_id in capsule["lifecycle_fact_refs"]
        )
        unresolved_ids = set(
            unresolved_id for capsule in capsules for unresolved_id in capsule["unresolved_refs"]
        )

        for edge_id in call_ids:
            edge = self.call_edges[edge_id]
            function_ids.add(edge["source_function_ref"])
            if edge["target_function_ref"]:
                function_ids.add(edge["target_function_ref"])

        variable_ids: set[str] = set(
            variable_id for capsule in capsules for variable_id in capsule["variable_refs"]
        )
        for guard_id in guard_ids:
            variable_ids.update(self.guards[guard_id]["variable_refs"])
        for effect_id in effect_ids:
            effect = self.effects[effect_id]
            variable_ids.update(effect["variable_refs"])
            if effect["target_variable_ref"]:
                variable_ids.add(effect["target_variable_ref"])
        for edge_id in call_ids:
            edge = self.call_edges[edge_id]
            variable_ids.update(edge["destination_variable_refs"])
            for binding in edge["argument_bindings"]:
                variable_ids.update(binding["actual_variable_refs"])
                if binding["formal_ref"]:
                    variable_ids.add(binding["formal_ref"])
        for data_id in data_ids:
            data_edge = self.data_edges[data_id]
            variable_ids.update(
                reference for reference in data_edge["source_refs"] if reference in self.variables
            )
            if data_edge["target_ref"] in self.variables:
                variable_ids.add(data_edge["target_ref"])
        for fact_id in lifecycle_ids:
            variable_ids.add(self.lifecycle_facts[fact_id]["state_variable_ref"])

        detailed_functions: list[dict[str, Any]] = []
        ref_fields = {
            "guard_refs": guard_ids,
            "effect_refs": effect_ids,
            "call_edge_refs": call_ids,
            "data_edge_refs": data_ids,
            "unresolved_refs": unresolved_ids,
        }
        for function_id in sorted(function_ids):
            original = self.functions[function_id]
            record = copy.deepcopy(original)
            omitted: dict[str, int] = {}
            for field, selected in ref_fields.items():
                kept = [reference for reference in original[field] if reference in selected]
                omitted[field] = len(original[field]) - len(kept)
                record[field] = kept
            for parameter in original["parameters"] + original["returns"]:
                variable_ids.add(parameter["variable_ref"])
            variable_ids.add(original["caller_principal_ref"])
            variable_ids.update(original["state_read_refs"])
            variable_ids.update(original["state_write_refs"])
            compact_reads = [
                reference
                for reference in original["variable_read_refs"]
                if reference in variable_ids
                or self.variables.get(reference, {}).get("origin") in {"parameter", "state", "context"}
            ]
            omitted["variable_read_refs"] = len(original["variable_read_refs"]) - len(compact_reads)
            record["variable_read_refs"] = sorted_unique(compact_reads)
            variable_ids.update(record["variable_read_refs"])
            record["detail_status"] = "expanded_for_capsule"
            record["omitted_fact_counts"] = dict(sorted(omitted.items()))
            detailed_functions.append(record)

        emitted_variables = [
            self.variables[variable_id] for variable_id in sorted(variable_ids) if variable_id in self.variables
        ]
        return {
            "function_index": self._function_index(),
            "variables": emitted_variables,
            "functions": detailed_functions,
            "guards": [self.guards[item] for item in sorted(guard_ids)],
            "effects": [self.effects[item] for item in sorted(effect_ids)],
            "call_edges": [self.call_edges[item] for item in sorted(call_ids)],
            "data_edges": [self.data_edges[item] for item in sorted(data_ids)],
            "lifecycle_facts": [self.lifecycle_facts[item] for item in sorted(lifecycle_ids)],
            "unresolved": [self.unresolved[item] for item in sorted(unresolved_ids)],
        }

    def extract(self) -> dict[str, Any]:
        if self.plan.get("schema_version") != 1:
            raise ValueError("plan schema_version must be 1")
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
        capsules = [self._build_capsule(focus) for focus in self.plan["focus"]]
        projection = self._project_output(capsules)

        output: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "case_id": self.plan["case_id"],
            "provenance": {
                "plan_sha256": self._hash(self.plan_path),
                "extractor_sha256": self._hash(Path(__file__)),
                "adapter_sha256": self._hash(self.adapter),
                "slither_version": importlib.metadata.version("slither-analyzer"),
                "crytic_compile_version": importlib.metadata.version("crytic-compile"),
                "jsonschema_version": importlib.metadata.version("jsonschema"),
            },
            "compilation_units": sorted(self.compilation_units, key=lambda item: item["unit_id"]),
            "sources": sorted(self.sources.values(), key=lambda item: item["id"]),
            **projection,
            "capsules": sorted(capsules, key=lambda item: item["id"]),
            "metrics": {
                "compilation_units": len(self.compilation_units),
                "emitted_sources": len(self.sources),
                "indexed_functions": len(self.functions),
                "indexed_target_functions": sum(
                    1 for function in self.functions.values() if function["target_scope"] == "target"
                ),
                "analyzed_guards": len(self.guards),
                "analyzed_effects": len(self.effects),
                "analyzed_call_edges": len(self.call_edges),
                "analyzed_data_edges": len(self.data_edges),
                "emitted_functions": len(projection["functions"]),
                "emitted_variables": len(projection["variables"]),
                "emitted_guards": len(projection["guards"]),
                "emitted_effects": len(projection["effects"]),
                "emitted_call_edges": len(projection["call_edges"]),
                "emitted_data_edges": len(projection["data_edges"]),
                "emitted_lifecycle_facts": len(projection["lifecycle_facts"]),
                "emitted_unresolved": len(projection["unresolved"]),
                "capsules": len(capsules),
                "serialized_bytes": 0,
            },
        }
        for _ in range(8):
            size = len(canonical_bytes(output))
            if output["metrics"]["serialized_bytes"] == size:
                break
            output["metrics"]["serialized_bytes"] = size
        return output


def validate_references(output: dict[str, Any]) -> None:
    indexes = {
        key: {item["id"] for item in output[key]}
        for key in (
            "variables",
            "guards",
            "effects",
            "call_edges",
            "data_edges",
            "lifecycle_facts",
            "unresolved",
            "capsules",
        )
    }
    function_index = {item["id"] for item in output["function_index"]}
    source_index = {item["id"] for item in output["sources"]}
    detailed_functions = {item["id"] for item in output["functions"]}
    if detailed_functions - function_index:
        raise ValueError("expanded functions are missing from function_index")
    all_ids = set().union(*indexes.values())
    if sum(len(values) for values in indexes.values()) != len(all_ids):
        raise ValueError("fact IDs are not globally unique")
    for function in output["functions"]:
        for field, index_name in (
            ("guard_refs", "guards"),
            ("effect_refs", "effects"),
            ("call_edge_refs", "call_edges"),
            ("data_edge_refs", "data_edges"),
            ("unresolved_refs", "unresolved"),
        ):
            missing = set(function[field]) - indexes[index_name]
            if missing:
                raise ValueError(f"{function['id']} has missing {field}: {sorted(missing)}")
    for edge in output["call_edges"]:
        function_refs = [edge["source_function_ref"], edge["target_function_ref"]]
        function_refs.extend(edge["dispatch_candidate_refs"])
        missing = {reference for reference in function_refs if reference and reference not in function_index}
        if missing:
            raise ValueError(f"{edge['id']} has missing function refs: {sorted(missing)}")
    variable_index = indexes["variables"]
    for function in output["functions"]:
        refs = set(function["variable_read_refs"] + function["state_read_refs"] + function["state_write_refs"])
        refs.update(item["variable_ref"] for item in function["parameters"] + function["returns"])
        missing = refs - variable_index
        if missing:
            raise ValueError(f"{function['id']} has missing variable refs: {sorted(missing)}")
    for edge in output["call_edges"]:
        refs = set(edge["destination_variable_refs"])
        for binding in edge["argument_bindings"]:
            refs.update(binding["actual_variable_refs"])
            if binding["formal_ref"]:
                refs.add(binding["formal_ref"])
        missing = refs - variable_index
        if missing:
            raise ValueError(f"{edge['id']} has missing variable refs: {sorted(missing)}")
    for edge in output["data_edges"]:
        variable_refs = {reference for reference in edge["source_refs"] if reference.startswith("var-")}
        if edge["target_ref"].startswith("var-"):
            variable_refs.add(edge["target_ref"])
        missing = variable_refs - variable_index
        if missing:
            raise ValueError(f"{edge['id']} has missing variable refs: {sorted(missing)}")
    forbidden = {"expected_authorization", "observed_authorization", "violation", "direction"}
    if forbidden & set(output):
        raise ValueError("judgment fields are forbidden in control-path facts")

    def check_source_refs(value: Any) -> None:
        if isinstance(value, dict):
            source_ref = value.get("source_ref")
            if source_ref is not None and source_ref["source_id"] not in source_index:
                raise ValueError(f"missing source {source_ref['source_id']}")
            for child in value.values():
                check_source_refs(child)
        elif isinstance(value, list):
            for child in value:
                check_source_refs(child)

    check_source_refs(output)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    repo_root = Path(__file__).resolve().parents[3]
    plan_path = args.plan if args.plan.is_absolute() else repo_root / args.plan
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    extractor = FactExtractor(repo_root, plan_path, plan)
    output = extractor.extract()
    validate_references(output)
    from jsonschema import Draft202012Validator

    schema_path = repo_root / "experiments/15-authorization-path-representation-v2/schemas/control-path-facts-v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(output)
    output_path = args.output if args.output.is_absolute() else repo_root / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(canonical_bytes(output))
    print(json.dumps(output["metrics"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

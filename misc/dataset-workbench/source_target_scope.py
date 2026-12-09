"""Hash-bound neutral target roles; compilation dependencies remain readable context."""
from copy import deepcopy
from pathlib import Path
import hashlib
import re

MARKER = re.compile(rb"^// File:? ([^\r\n]+)\r?\n?$", re.M)
TYPES = re.compile(rb"^\s*(?:abstract\s+)?(?:contract|library|interface)\s+(\w+)", re.M)
TEST_PATH = re.compile(r"(?:^|/)(?:mock|mocks|test|tests)(?:/|$)", re.I)


def sections(raw):
    lines = raw.splitlines(keepends=True)
    markers = [(i, m.group(1).decode()) for i, line in enumerate(lines) if (m := MARKER.fullmatch(line))]
    result = []
    for i, (start, name) in enumerate(markers):
        end = markers[i + 1][0] if i + 1 < len(markers) else len(lines)
        data = b"".join(lines[start:end])
        result.append({"original_path": name, "start_line": start + 1, "end_line": end,
            "sha256": hashlib.sha256(data).hexdigest(), "contracts": [n.decode() for n in TYPES.findall(data)]})
    return result


def validate_scope(raw, scope):
    if scope is None:
        return None
    if not isinstance(scope, dict) or set(scope) != {"schema_version", "source_sha256", "dependency_only_sections"}:
        raise ValueError("Invalid neutral target-scope fields")
    if scope["schema_version"] != 1 or scope["source_sha256"] != hashlib.sha256(raw).hexdigest():
        raise ValueError("Target-scope source binding differs")
    rows = scope["dependency_only_sections"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Explicit dependency sections are required")
    actual = sections(raw)
    names = set()
    for row in rows:
        if not isinstance(row, dict) or row not in actual or row["original_path"] in names:
            raise ValueError("Dependency section bytes or coordinates differ")
        names.add(row["original_path"])
    return deepcopy(scope)


def require_scope_coverage(raw, scope):
    validated = validate_scope(raw, scope)
    dependencies = {r["original_path"] for r in validated["dependency_only_sections"]} if validated else set()
    unclassified = [r["original_path"] for r in sections(raw) if TEST_PATH.search(r["original_path"]) and r["original_path"] not in dependencies]
    if unclassified:
        raise ValueError("Mock/test source sections lack a target role: " + ", ".join(unclassified))
    return validated


def select_contracts(contracts, scope, source_name):
    if scope is None:
        return list(contracts), []
    selected, excluded, found = [], [], set()
    expected = {name for s in scope["dependency_only_sections"] for name in s["contracts"]}
    for contract in contracts:
        mapping = contract.source_mapping
        if mapping.filename.short != source_name:
            selected.append(contract); continue
        lines = mapping.lines
        if not lines:
            raise ValueError("Contract source coordinates are missing")
        start, end = min(lines), max(lines)
        dependency = None
        for row in scope["dependency_only_sections"]:
            if max(start, row["start_line"]) <= min(end, row["end_line"]):
                if not (row["start_line"] <= start <= end <= row["end_line"] and contract.name in row["contracts"]):
                    raise ValueError("Contract straddles a dependency boundary")
                dependency = row; break
        if dependency:
            found.add(contract.name)
            excluded.append({"contract": contract.name, "start_line": start, "end_line": end})
        else:
            selected.append(contract)
    if found != expected:
        raise ValueError("Compiled dependency declarations do not match the bound scope")
    return selected, excluded


def scope_slither(instance, scope, source_name, result):
    scope = require_scope_coverage(Path(source_name).read_bytes(), scope)
    if scope is None:
        return instance
    selected, excluded = select_contracts(instance.contracts, scope, source_name)
    result["compiled_contract_count"] = len(instance.contracts)
    result["target_scope_excluded_contracts"] = excluded
    excluded_names = {r["contract"] for r in excluded}
    for row in result.get("slither_contract_inventory", []):
        if row["filename_short"] == source_name and row["contract"] in excluded_names:
            row["pre_scope_skip_reason"] = row["upstream_skip_reason"]
            row.update(upstream_skip_reason="dependency_only", upstream_eligible=False)
    result["compiled_entrypoint_eligible_count"] = result.get("upstream_entrypoint_eligible_count")
    result["upstream_entrypoint_eligible_count"] = sum(r["upstream_eligible"] for r in result.get("slither_contract_inventory", []))
    class View:
        def __init__(self):
            self.contracts = selected
        def __getattr__(self, name):
            return getattr(instance, name)
    return View()

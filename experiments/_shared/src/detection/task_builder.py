"""Attach source evidence for a concrete lookup in a synthetic audit fixture."""
import argparse
from bisect import bisect_right
from collections import defaultdict
from copy import deepcopy
import gzip
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
import sys

from .instance_bindings import (
    InstanceBindingError, _compile_sources, _contract, _inside, _path, _read, _source_hashes,
)


COMMENTS = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""")
_SCOPE = spec_from_file_location("source_target_scope", Path(__file__).resolve().parents[4]
                                 / "misc/dataset-workbench/source_target_scope.py")
scope_rules = module_from_spec(_SCOPE)
_SCOPE.loader.exec_module(scope_rules)


def _addr(value):
    if not isinstance(value, str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}", value):
        raise InstanceBindingError("invalid fixture address")
    return value.lower()


class Source:
    def __init__(self, raw):
        self.line_starts = [0, *(m.end() for m in re.finditer(b"\n", raw))]
        # solc spans are bytes. Strip comments only after locating the source lines.
        stripped = COMMENTS.sub(lambda m: re.sub(r"[^\n]", " ", m[0]) if m[0].startswith("/") else m[0],
                                raw.decode())
        self.lines = stripped.split("\n")

    def span(self, node):
        start, length, _ = map(int, node["src"].split(":"))
        return range(bisect_right(self.line_starts, start),
                     bisect_right(self.line_starts, start + length - 1) + 1)


def _hierarchy(asts, contract):
    # Declaration IDs are meaningful only inside this compilation (including its imports).
    by_id = {n["id"]: (u, n) for u, ast in asts.items() for n in ast["nodes"]}
    return [by_id[i] for i in contract["linearizedBaseContracts"]]


def _address_result(method):
    returns = method.get("returns", [])
    return len(returns) == 1 and (returns[0] in ("address", "address payable") or returns[0].startswith("contract "))


def _lookup_sites(hierarchy, entry, field_id, signature, selector, arguments, visible, sources, asts):
    functions = {f["id"]: (u, f) for u, c in hierarchy for f in c["methods"] if f["implemented"]}
    # Direct internal calls may dispatch to an override. Do not infer a path through a shadowed body.
    overridden = {base for _, fn in functions.values() for base in fn["overrides"]}
    declarations = {f["id"]: f for ast in asts.values() for c in ast["nodes"]
                    if c["selectors"].get(signature) == selector for f in c["methods"]}
    pending, seen, sites = [entry], set(), []
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        unit, fn = functions[current]
        for call in fn["calls"]:
            span = sources[unit].span(call)
            if not any(i in visible.get(unit, ()) for i in span):
                continue
            target = call.get("declaration")
            if "receiver" not in call and target in functions and target not in overridden:
                pending.append(target)
            called = declarations.get(target, {})
            if call.get("receiver") != field_id or called.get("selector") != selector or not _address_result(called):
                continue
            literal_args = call["literalArgs"]
            if len(literal_args) == len(arguments) and all(
                const is None or str(const).lower() == str(arg).lower() for const, arg in zip(literal_args, arguments)
            ):
                sites.append([unit, span.start])
    return sorted(sites)


def build_fixture_task(task, *, case, root, fixture=None):
    """Return (task, assembly record). A missing or unrelated fixture adds no evidence.

    A resolved relation is always conditional on the lookup arguments in the fixture.
    Use only neutral archived entry packets and case-relative, registered source files.
    """
    def unchanged(reason):
        return deepcopy(task), {"status": "unresolved", "reason": reason}

    if fixture is None:
        return unchanged("no fixture selected")
    if fixture.get("kind") != "synthetic_audit_fixture" or fixture.get("case_id") != case["case_id"]:
        raise InstanceBindingError("wrong fixture kind or case")
    directory = _path(case["directory"])
    hashes = _source_hashes(case, directory)
    default = fixture["source_unit"]
    if default not in hashes or hashes[default] != fixture["source_sha256"]:
        raise InstanceBindingError("fixture source does not match the registry")
    by_addr = {}
    display_instances = {}
    for name, instance in fixture["instances"].items():
        address = _addr(instance["address"])
        unit = instance.get("source_unit", default)
        if address in by_addr or unit not in hashes:
            raise InstanceBindingError("ambiguous address or unregistered fixture source")
        fields = {k: _addr(v) for k, v in instance.get("immutables", {}).items()}
        display_instances[name] = {"address": address, "contract": instance["contract"], "file": hashes[unit][:10]}
        if fields:
            display_instances[name]["immutables"] = fields
        by_addr[address] = (unit, instance["contract"], fields)
    lookup = fixture["lookup"]
    receiver, result = _addr(lookup["receiver"]), _addr(lookup["returns"])
    if receiver not in by_addr or result not in by_addr or int(result, 16) == 0:
        return unchanged("lookup receiver or nonzero return has no unique source instance")
    receiver_unit, receiver_name, _ = by_addr[receiver]
    target_unit, target_name, _ = by_addr[result]
    owners = [(address, unit, name, field) for address, (unit, name, fields) in by_addr.items()
              for field, value in fields.items() if value == receiver]
    if not owners:
        return unchanged("no bound immutable points to the lookup receiver")
    case_root = _inside(root.resolve(), directory)
    raw = {u: _read(_inside(case_root, _path(u)), h) for u, h in hashes.items()}
    file_id, line, _ = task["observations"]["entry"]
    for record in case["source_files"]:
        u = _path(record["path"]).relative_to(directory).as_posix()
        scope = scope_rules.require_scope_coverage(raw[u], record.get("target_scope"))
        if scope and hashes[u][:10] == file_id and any(
            s["start_line"] <= line <= s["end_line"] for s in scope["dependency_only_sections"]
        ):
            raise InstanceBindingError("entry is outside the registered target scope")
    sources = {u: Source(b) for u, b in raw.items()}
    asts = _compile_sources({u: b.decode() for u, b in raw.items()},
                            sorted({receiver_unit, target_unit, *(u for _, u, _, _ in owners)}), task_evidence=True)

    def concrete(unit, name):
        c = _contract(asts[unit], unit, name)
        if c["contractKind"] != "contract" or c.get("abstract") or c.get("fullyImplemented") is False:
            raise InstanceBindingError(f"expected a concrete instance for {unit}:{name}")
        return c

    receiver_contract = concrete(receiver_unit, receiver_name)
    target_contract = concrete(target_unit, target_name)
    selector = receiver_contract["selectors"].get(lookup["signature"])
    if not selector:
        return unchanged("lookup signature absent from the receiver ABI")
    implementation = next((fn for _, c in _hierarchy(asts[receiver_unit], receiver_contract)
                           for fn in c["methods"] if fn.get("selector") == selector and fn["implemented"]), {})
    if not _address_result(implementation):
        return unchanged("no address-returning method implementation for lookup")
    units = defaultdict(list)
    for unit, digest in hashes.items():
        units[digest[:10]].append(unit)
    visible = {}
    for doc in task["documents"]:
        candidates = units[doc["file"]]
        if len(candidates) != 1 or candidates[0] in visible:
            raise InstanceBindingError("ambiguous task document identity")
        unit, = candidates
        lines = {}
        for value in doc["lines"]:
            num, text = value.split(" ", 1)
            i = int(num)
            if not 1 <= i <= len(sources[unit].lines) or sources[unit].lines[i-1].strip() != text:
                raise InstanceBindingError("archived task line differs from registered source")
            lines[i] = text
        visible[unit] = lines
    matches = []
    for owner, unit, name, field_name in owners:
        hierarchy = _hierarchy(asts[unit], concrete(unit, name))
        entries = [f for u, c in hierarchy if hashes[u][:10] == file_id and line in visible.get(u, {})
                   for f in c["methods"] if f["implemented"] and line in sources[u].span(f)]
        fields = [(u, c, f) for u, c in hierarchy for f in c["fields"]
                  if f["name"] == field_name and f.get("mutability") == "immutable"]
        if len(entries) != 1 or len(fields) != 1:
            continue
        declaring_unit, declaring, field = fields[0]
        sites = _lookup_sites(hierarchy, entries[0]["id"], field["id"], lookup["signature"], selector, lookup["arguments"],
                              visible, sources, asts[unit])
        if sites:
            matches.append((owner, declaring_unit, declaring, field, sites))
    if len(matches) != 1:
        return unchanged("no unique lookup on the bound field reachable in the entry packet")
    owner, declaring_unit, declaring, field, sites = matches[0]
    selected = {u: set(lines) for u, lines in visible.items()}
    contracts = []
    for unit, declaration in ((receiver_unit, receiver_contract), (target_unit, target_contract)):
        for u, c in _hierarchy(asts[unit], declaration):
            if c["contractKind"] != "contract" or [u, c["name"]] in contracts:
                continue
            contracts.append([u, c["name"]])
            selected.setdefault(u, set()).update(sources[u].span(c))
    owner_lines = selected.setdefault(declaring_unit, set())
    owner_lines.add(sources[declaring_unit].span(declaring).start)
    owner_lines.update(sources[declaring_unit].span(field))
    for fn in declaring["methods"]:
        if fn["kind"] == "constructor":
            owner_lines.update(sources[declaring_unit].span(fn))
    built = deepcopy(task)
    if any(len(units[hashes[u][:10]]) != 1 for u in selected):
        raise InstanceBindingError("ambiguous source identity for expanded document")
    built["documents"] = [{"file": hashes[u][:10],
                           "lines": [f"{i} {sources[u].lines[i-1].strip()}" for i in sorted(numbers)
                                     if sources[u].lines[i-1].strip()]} for u, numbers in selected.items()]
    relevant = {name: {k: v for k, v in data.items() if k != "immutables"}
                for name, data in display_instances.items() if data["address"] in (owner, receiver, result)}
    for data in relevant.values():
        if data["address"] == owner:
            data["immutables"] = {field["name"]: receiver}
    built["audit_fixture"] = {"scope": "synthetic local address resolution for the specified lookup arguments only",
                             "instances": relevant,
                             "lookup": {k: lookup[k] for k in ("receiver", "signature", "arguments", "returns")}}
    return built, {"status": "resolved", "compilers": {u: tree[u]["compiler"] for u, tree in asts.items()},
                   "lookup_sites": sites, "field": [declaring_unit, declaring["name"], field["name"]],
                   "receiver": [receiver_unit, receiver_name], "target": [target_unit, target_name],
                   "implementation_contracts": contracts}


def select_audit_fixture(case, root, relative=None):
    """Use the case's sole fixture by default. Multiple scenarios require an explicit choice."""
    case_root = _inside(root.resolve(), _path(case["directory"]))
    directory = _path("description/assets/audit-fixtures")
    if relative is None:
        choices = sorted(_inside(case_root, directory).glob("*.json"))
        if not choices:
            return None
        if len(choices) != 1:
            raise InstanceBindingError("multiple synthetic scenarios; select one with --fixture")
        relative = str(directory / choices[0].name)
    relative = _path(relative)
    if relative.parent != directory or relative.suffix != ".json":
        raise InstanceBindingError("expected one case audit-fixtures JSON file")
    return _inside(case_root, relative)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True, help="Frozen dataset manifest, JSON or JSON.gz")
    parser.add_argument("--case", required=True, help="Registered case ID")
    parser.add_argument("--tasks", type=Path, required=True, help="Archived neutral tasks keyed by ID")
    parser.add_argument("--task-id", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fixture", help="Select a case-relative fixture when multiple scenarios are available")
    mode.add_argument("--storage-snapshot", help="Case-relative registered snapshot for delegate-code context")
    parser.add_argument("--from-instance", help="Storage-holding instance at the selected snapshot")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[4]
    raw = args.registry.read_bytes()
    registry = json.loads(gzip.decompress(raw) if args.registry.suffix == ".gz" else raw)
    case, = (c for c in registry["cases"] if c["case_id"] == args.case)
    original = json.loads(args.tasks.read_bytes())[args.task_id]
    if bool(args.storage_snapshot) != bool(args.from_instance):
        parser.error("--storage-snapshot and --from-instance must be selected together")
    if args.storage_snapshot:
        from .curated import CuratedRegistry
        from .delegate_context import attach_delegate_context
        selected_registry = CuratedRegistry(args.registry, registry, [case])
        task = attach_delegate_context(selected_registry, args.case, original, root=root,
                                       snapshot_path=args.storage_snapshot, from_instance=args.from_instance)
        record = {"delegate_context": task.get("delegate_context", [])}
    else:
        selected = select_audit_fixture(case, root, args.fixture)
        fixture = json.loads(selected.read_bytes()) if selected else None
        task, record = build_fixture_task(original, case=case, root=root, fixture=fixture)
    print(json.dumps({args.task_id: task}, ensure_ascii=False, indent=2))
    print(json.dumps(record, ensure_ascii=False), file=sys.stderr)


if __name__ == "__main__":
    main()

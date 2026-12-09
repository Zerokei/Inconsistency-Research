from bisect import bisect_right
from collections import defaultdict
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess

InstanceBindingError=ValueError
COMMENTS = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""")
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


def _contract(asts: dict[str, dict], unit: str, name: str) -> dict:
    matches = [
        node for node in asts.get(unit, {}).get("nodes", [])
        if node["nodeType"] == "ContractDefinition" and node["name"] == name
    ]
    if len(matches) != 1:
        raise InstanceBindingError(f"no unique Solidity contract declaration for {unit}:{name}")
    return matches[0]


def apply(task, files, fixture, compiler):
    """Verify declared immutable bindings and attach only the matched lookup evidence."""
    def unchanged(reason):
        return task, {"status":"unresolved","reason":reason}

    hashes={s["path"]:s["sha256"] for s in files}
    raw={s["path"]:s["text"].encode() for s in files}
    default=fixture["source_unit"]
    if fixture["kind"]!="synthetic_audit_fixture" or hashes.get(default)!=fixture["source_sha256"]:
        raise ValueError("实例绑定的来源或源码指纹不符")
    for unit in [default,*(v.get("source_unit",default) for v in fixture["instances"].values())]:
        if unit not in hashes: raise ValueError("实例源码未纳入本次编译 "+unit)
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
    file_id,line,_=task["observations"]["entry"]
    matching=[s for s in files if s["sha256"][:10]==file_id and s["role"]=="production"]
    if len(matching)!=1: return unchanged("入口源码身份有歧义")
    if any(t["start_line"]<=line<=t["end_line"] for t in matching[0]["target_scope"]["dependency_only_sections"]):
        return unchanged("入口位于依赖范围")
    sources={u:Source(b) for u,b in raw.items()}
    asts={}
    for entry in sorted({receiver_unit,target_unit,*(u for _,u,_,_ in owners)}):
        data={"entry":entry,"sources":{s["path"]:s["text"] for s in files},"taskEvidence":True}
        proc=subprocess.run(["node",str(Path(__file__).with_name("fixture_ast.cjs")),compiler or "solc"],
                            input=json.dumps(data),text=True,capture_output=True,timeout=90)
        if proc.returncode: return unchanged("实例上下文编译失败")
        output=json.loads(proc.stdout)
        if output["errors"] or entry not in output["asts"]: return unchanged("无法用本次编译器解析实例 "+entry)
        asts[entry]=output["asts"]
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



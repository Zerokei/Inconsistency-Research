"""Experiment 71. Preserve the call-site provenance of converging forwarding paths."""

from collections import deque
from dataclasses import dataclass
from importlib import import_module
import json
from pathlib import Path
import re
import sys
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))
v2 = import_module("experiments.71-forwarding-census.v2.flows")
v1 = v2.v1
MAX_HOPS = 16  # Same helper-call depth as the frozen reader.


class Frame(NamedTuple):
    declaration: str
    function: str
    line: int
    start_offset: int


@dataclass
class Context:
    index: int
    origins: dict
    payloads: dict

    def key(self):
        origins = tuple(sorted((name, tuple(sorted(values))) for name, values in self.origins.items()))
        return self.index, origins, tuple(sorted(self.payloads.items()))


def _dynamic_data(type_name: str) -> bool:
    return v1._is_payload_type(type_name) and not re.match(r"^bytes\d+\b", type_name.strip())


def _initial_context(index, fn):
    origins = {}
    payloads = {}
    for position, parameter in enumerate(fn.get("parameters", [])):
        name = parameter.get("name")
        if name:
            origin = v1.Origin(position, name, "")
            origins[name] = {origin}
            if _dynamic_data(str(parameter.get("type", ""))):
                payloads[name] = v1.Payload((origin,), (origin,), ("raw_bytes",))
    return Context(index, origins, payloads)


class SourceUnit:
    def __init__(self, source: str):
        declarations = v1.parse(source).get("contracts", [])
        by_name = {item["name"]: item for item in declarations}
        self.lineages = {name: [base["name"] for base in v1.family(name, by_name)] for name in by_name}
        self.libraries = {name for name, item in by_name.items() if item.get("kind") == "library"}
        using_for = v1._using_for_directives(source, by_name)
        self.structs = v1._struct_members(source)
        self.functions = []
        self.function_ids = {}
        for declaration in declarations:
            name = declaration["name"]
            for fn in declaration.get("functions", []):
                if not fn.get("has_body"):
                    continue
                body = v1._body_tokens(source, fn)
                type_map = v1._parameter_types(fn)
                for base in self.lineages[name]:
                    if base in by_name:
                        type_map.update(v1._state_types(by_name[base]))
                types = v2.FunctionTypes(type_map, body)
                key = (name, fn["name"], len(fn.get("parameters", [])))
                self.function_ids.setdefault(key, []).append(len(self.functions))
                self.functions.append({
                    "declaration": name, "decl_kind": declaration.get("kind"), "fn": fn, "tokens": body,
                    "types": types, "calls": v1._call_sites(body),
                    "local_calls": v2._local_calls(body, by_name, types, using_for),
                })

    def terminals(self, current, aliases, local_env, payloads):
        fn = current["fn"]
        for site in current["calls"]:
            if site["kind"] != "call" or not site["data_expr"]:
                continue
            types = current["types"].at(site["start_offset"])
            if not v2._is_low_level_call(site, types, self.structs):
                continue
            selector, data, encodings = v1._selector_sources(
                site["data_expr"], local_env, aliases, payloads, type_map=types, structs=self.structs)
            if not selector:
                continue
            frame = Frame(current["declaration"], fn["signature"], site["line"], site["start_offset"])
            yield frame, {
                "call": {**frame._asdict(), "end_offset": site["end_offset"], "target_expr": site["target_expr"],
                         "data_expr": site["data_text"]},
                "selector": {"controlled": True, "source_parameters": v1._source_rows(selector),
                             "data_parameters": v1._source_rows(data), "encoding_forms": sorted(set(encodings))},
                "target_sources": v1._source_rows(v1._expression_origins(
                    v1._tokenize(site["target_expr"]), local_env, aliases)),
                "target_constraints": [],
            }

    def successors(self, current, aliases, local_env, payloads):
        for edge in current["local_calls"]:
            qualifier = edge["qualifier"]
            if qualifier in self.libraries:
                declarations = [qualifier]
            elif qualifier is None:
                declarations = self.lineages[current["declaration"]]
            else:
                continue
            frame = Frame(current["declaration"], current["fn"]["signature"], edge["line"], edge["start_offset"])
            for declaration in declarations:
                key = (declaration, edge["name"], len(edge["args"]))
                for index in self.function_ids.get(key, []):
                    fn = self.functions[index]["fn"]
                    if fn["kind"] != "function" or (fn["visibility"] == "private" and declaration != current["declaration"]):
                        continue
                    origins = {}
                    bound_payloads = {}
                    for parameter, argument in zip(fn.get("parameters", []), edge["args"]):
                        name = parameter.get("name")
                        if not name:
                            continue
                        sources = v1._expression_origins(argument, local_env, aliases)
                        if sources:
                            origins[name] = sources
                        if _dynamic_data(str(parameter.get("type", ""))):
                            selector, data, forms = v1._selector_sources(
                                argument, local_env, aliases, payloads,
                                type_map=current["types"].at(edge["start_offset"]), structs=self.structs)
                            bound_payloads[name] = v1.Payload(
                                tuple(sorted(selector)), tuple(sorted(data)), tuple(sorted(set(forms))))
                    if origins:
                        yield frame, Context(index, origins, bound_payloads)


def _prefixes(node: int, parents: list[set[tuple[int, Frame]]], distances: list[int]):
    """Walk only ancestors of a selected terminal. Omit repeated abstract states on a witness."""
    stack = [(node, (), frozenset({node}))]
    while stack:
        current, suffix, visited = stack.pop()
        if current == 0:
            yield suffix
            continue
        for parent, frame in sorted(parents[current]):
            if parent in visited or distances[parent] + 1 + len(suffix) > MAX_HOPS:
                continue
            stack.append((parent, (frame, *suffix), visited | {parent}))


def _entry_evidence(unit: SourceUnit, index: int, all_incoming: bool):
    fn = unit.functions[index]["fn"]
    entry = {"declaration": unit.functions[index]["declaration"],
             **{name: fn[name] for name in ("signature", "start_line", "end_line", "start_offset", "end_offset")}}
    initial = _initial_context(index, fn)
    ids = {initial.key(): 0}
    parents: list[set[tuple[int, Frame]]] = [set()]
    distances = [0]
    queue = deque([(0, initial)])
    terminals = {}
    while queue:
        node, context = queue.popleft()
        current = unit.functions[context.index]
        aliases, local_env = v1._prepare_locals(current["tokens"], context.origins)
        endings = list(unit.terminals(current, aliases, local_env, context.payloads))
        if endings:
            terminals[node] = endings
        if distances[node] == MAX_HOPS:
            continue
        for frame, child in unit.successors(current, aliases, local_env, context.payloads):
            key = child.key()
            child_id = ids.get(key)
            if child_id is None:
                child_id = ids[key] = len(ids)
                parents.append({(node, frame)})
                distances.append(distances[node] + 1)
                queue.append((child_id, child))
            elif all_incoming:
                parents[child_id].add((node, frame))

    for node, endings in terminals.items():
        for prefix in _prefixes(node, parents, distances):
            for final, fact in endings:
                path = (*prefix, final)
                yield {"entry": entry, **fact,
                       "selector": {**fact["selector"], "evidence_lines": sorted({entry["start_line"], *(f.line for f in path)})},
                       "call_path": [frame._asdict() for frame in path]}


def analyze_source(source: str, *, all_incoming: bool = False) -> list[dict]:
    """Keep v2's first witness to each abstract state. The ablation retains every predecessor."""
    unit = SourceUnit(source)
    rows = {}
    for index, function in enumerate(unit.functions):
        fn = function["fn"]
        if (function["decl_kind"] != "contract" or fn["kind"] in {"constructor", "modifier"}
                or fn["readonly"] or fn["visibility"] not in {"public", "external"}):
            continue
        for fact in _entry_evidence(unit, index, all_incoming):
            # Identical complete witnesses may arise from different intermediate summaries.
            rows[json.dumps(fact, sort_keys=True)] = fact
    return sorted(rows.values(), key=lambda row: (
        row["entry"]["start_offset"], row["call"]["start_offset"], row["entry"]["signature"],
        tuple(frame["start_offset"] for frame in row["call_path"])))

"""Extend v3 witnesses across typed interfaces, preserving file and binding provenance."""

from collections import defaultdict, deque
from dataclasses import dataclass
from importlib import import_module

abi = import_module("experiments.71-forwarding-census.v4.interface_index")
v3, v1 = abi.v3, abi.v1


@dataclass
class Edge:
    target: tuple
    frame: dict
    args: list
    dispatch: dict | None = None


def local_frame(sha, current, line, offset):
    return {"source_sha256": sha, "declaration": current["declaration"], "function": current["fn"]["signature"],
            "line": line, "start_offset": offset}


def reverse_closure(parents, seeds):
    seen = set(seeds)
    queue = deque(seen)
    while queue:
        for parent in parents.get(queue.popleft(), ()):
            if parent not in seen:
                seen.add(parent)
                queue.append(parent)
    return seen


def bind(function, target, edge, aliases, env, payloads, structs):
    origins, bound = {}, {}
    actual_types = function["types"].at(edge.frame["start_offset"])
    for parameter, argument in zip(target["fn"]["parameters"], edge.args):
        name = parameter["name"]
        if not name:
            continue
        sources = v1._expression_origins(argument, env, aliases)
        if sources:
            origins[name] = sources
        if v3._dynamic_data(parameter["type"]):
            select, data, forms = v1._selector_sources(argument, env, aliases, payloads,
                                                        type_map=actual_types, structs=structs)
            bound[name] = v1.Payload(tuple(sorted(select)), tuple(sorted(data)), tuple(sorted(set(forms))))
    return v3.Context(edge.target[1], origins, bound) if origins else None


class Graph:
    def __init__(self, sources):
        self.index = abi.InterfaceIndex(sources)
        self.nodes = {(s.sha, i): fn for s in sources for i, fn in enumerate(s.unit.functions)}
        self.edges = defaultdict(list)
        parents = defaultdict(set)
        terminals = set()
        for node, current in self.nodes.items():
            src = self.index.sources[node[0]]
            for site in current["calls"]:
                if (site["kind"] == "call" and site["data_expr"]
                        and v3.v2._is_low_level_call(site, current["types"].at(site["start_offset"]), src.unit.structs)):
                    terminals.add(node)
                    break
            for edge in self._edges(src, current):
                self.edges[node].append(edge)
                parents[edge.target].add(node)
        self.reaches_call = reverse_closure(parents, terminals)
        boundary_sources = {n for n, edges in self.edges.items()
                            if any(e.dispatch and e.target in self.reaches_call for e in edges)}
        self.reaches_boundary = reverse_closure(parents, boundary_sources)

    def _edges(self, src, current):
        for edge in current["local_calls"]:
            qualifier = edge["qualifier"]
            if qualifier in src.unit.libraries:
                owners = [qualifier]
            elif qualifier is None:
                owners = src.unit.lineages[current["declaration"]]
            else:
                continue
            for owner in owners:
                indices = src.unit.function_ids.get((owner, edge["name"], len(edge["args"])), [])
                for index in indices:
                    fn = src.unit.functions[index]["fn"]
                    if fn["kind"] != "function" or (fn["visibility"] == "private" and owner != current["declaration"]):
                        continue
                    if len(indices) > 1:
                        types = current["types"].at(edge["start_offset"])
                        hints = [self.index._arg_type(src, current["declaration"], a, types) for a in edge["args"]]
                        formals = [self.index.abi_type(src.sha, owner, p["type"]) for p in fn["parameters"]]
                        if any(f and not abi.can_convert(h, f) for h, f in zip(hints, formals)):
                            continue
                    yield Edge((src.sha, index), local_frame(src.sha, current, edge["line"], edge["start_offset"]), edge["args"])
        for dispatch in self.index.dispatches(src, current):
            note = dispatch.evidence
            frame = local_frame(src.sha, current, note["line"], note["start_offset"])
            yield Edge((dispatch.target.sha, dispatch.target.index), frame, dispatch.args, note)

    def cross_paths(self, start):
        """Only new interface-traversing paths. v3 is replayed separately for local paths."""
        if start not in self.reaches_boundary:
            return
        entry = self.nodes[start]
        initial = v3._initial_context(start[1], entry["fn"])
        queue = deque([(start, initial, (), (), frozenset({start}))])
        seen = {(start[0], initial.key(), ())}
        while queue:
            node, ctx, prefix, boundaries, ancestors = queue.popleft()
            src = self.index.sources[node[0]]
            current = self.nodes[node]
            aliases, env = v1._prepare_locals(current["tokens"], ctx.origins)
            if boundaries:
                for final, fact in src.unit.terminals(current, aliases, env, ctx.payloads):
                    path = [*prefix, {"source_sha256": src.sha, **final._asdict()}]
                    yield {**fact, "call": {**fact["call"], "source_sha256": src.sha},
                           "selector": {**fact["selector"], "evidence_refs":
                                [{"source_sha256": f["source_sha256"], "line": f["line"]} for f in path]},
                           "call_path": path}
            if len(prefix) >= v3.MAX_HOPS:
                continue
            for edge in self.edges[node]:
                if edge.target in ancestors or edge.target not in self.reaches_call:
                    continue
                if not (boundaries or edge.dispatch or edge.target in self.reaches_boundary):
                    continue
                child = bind(current, self.nodes[edge.target], edge, aliases, env, ctx.payloads, src.unit.structs)
                if child is None:
                    continue
                next_boundaries = boundaries
                frame = edge.frame
                if edge.dispatch:
                    ident = (node, frame["start_offset"], edge.target, edge.dispatch["implementation_contract"],
                             edge.dispatch["implementation_contract_source"])
                    next_boundaries = (*boundaries, ident)
                    frame = {**frame, "dispatch": edge.dispatch}
                key = (edge.target[0], child.key(), next_boundaries)
                if key in seen:
                    continue
                seen.add(key)
                queue.append((edge.target, child, (*prefix, frame), next_boundaries, ancestors | {edge.target}))

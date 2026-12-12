"""Exact single-path Q1 analysis over finite observations of equality and flags.

An unresolved equality splits the remaining models into two disjoint sets.
A leaf has the same answer under *every* completion of its branch decisions.
Unused addresses and flags therefore need no enumeration.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
import re
from typing import Any, Literal

from .graph import AuthorizationGraph
from .schema import (
    And, AuthEdge, Constraint, EdgeShield, Eq, Flag, MoneyAction, MoneyEdge, Neq, NodeKind, Not,
    Or, PersonAuthKind, CustodyReleaseShield, RejectedEvidence, ShieldMode, _record, asset_matches,
)

Decision = bool | Eq | Flag
Verdict = Literal["PATH_INFEASIBLE", "SUSPICIOUS", "SAFE"]
EdgeStatus = Literal["SUSPICIOUS", "EDGE_INFEASIBLE", "COVERED_REACH", "COVERED_SHIELD"]


@dataclass(frozen=True)
class Counterexample:
    partitions: tuple[tuple[str, ...], ...]
    flags: dict[str, bool]
    reach: tuple[str, ...]
    missing_reason: str


@dataclass(frozen=True)
class CoverageProof:
    when: tuple[Constraint, ...]
    rule: str
    auth_chain: tuple[str, ...] = ()
    shield_id: str | None = None
    counter_edge_path: tuple[str, ...] = ()


@dataclass(frozen=True)
class CustodyReleaseProof(CoverageProof):
    delivery_edge_id: str = ""


@dataclass(frozen=True)
class EdgeAnalysis:
    edge_id: str
    status: EdgeStatus
    coverage_proof: tuple[CoverageProof, ...] = ()
    counterexample: Counterexample | None = None
    diagnostic_breaks: tuple[RejectedEvidence, ...] = ()


@dataclass(frozen=True)
class NonQ1Edge:
    edge_id: str
    status: str = "Q3_OUT_OF_Q1_ALARM_SCOPE"


@dataclass(frozen=True)
class AnalysisReport:
    verdict: Verdict
    checked_edges: tuple[EdgeAnalysis, ...]
    non_q1_edges: tuple[NonQ1Edge, ...]

    def to_dict(self) -> dict[str, Any]:
        return _record(self)


_CODE_DOMAINS = {"code": frozenset({True}), "no_code": frozenset({False}), "either": frozenset({True, False})}


@dataclass
class _Model:
    # Domain of the address class, independent of its role in the graph.
    domains: dict[str, frozenset[bool]]
    parents: dict[str, str] = field(default_factory=dict)
    distinct: frozenset[tuple[str, str]] = frozenset()
    flags: dict[str, bool] = field(default_factory=dict)
    when: tuple[Constraint, ...] = ()
    complete: bool = False

    def root(self, symbol: str) -> str:
        if _ADDRESS.fullmatch(symbol):
            symbol = symbol.lower()
        while symbol in self.parents:
            symbol = self.parents[symbol]
        return symbol

    def domain(self, representative):
        return self.domains.get(representative, _CODE_DOMAINS["either"])

    def equal(self, lhs: str, rhs: str) -> Decision:
        a, b = self.root(lhs), self.root(rhs)
        if a == b:
            return True
        if tuple(sorted((a, b))) in self.distinct:
            return False
        if _ADDRESS.fullmatch(a) and _ADDRESS.fullmatch(b):
            return False
        if self.domain(a).isdisjoint(self.domain(b)):
            return False
        return False if self.complete else Eq(lhs, rhs)

    def decide(self, atom: Eq | Flag, answer: bool) -> _Model:
        if isinstance(atom, Flag):
            chosen = Flag(atom.name, answer)
            return _Model(self.domains, self.parents, self.distinct,
                          {**self.flags, atom.name: answer}, self.when + (chosen,))
        a, b = sorted((self.root(atom.lhs), self.root(atom.rhs)))
        if not answer:
            return _Model(self.domains, self.parents, self.distinct | {(a, b)}, self.flags,
                          self.when + (Neq(atom.lhs, atom.rhs),))
        # Keep a typed representative whenever the class contains a typed node.
        if _ADDRESS.fullmatch(b) or (not _ADDRESS.fullmatch(a) and b in self.domains and a not in self.domains):
            a, b = b, a
        intersection = self.domain(a) & self.domain(b)
        if not intersection:
            raise ValueError("cannot merge disjoint address domains")
        domains = {**self.domains, a: intersection}
        distinct = frozenset(tuple(sorted((a if x == b else x, a if y == b else y)))
                             for x, y in self.distinct)
        return _Model(domains, {**self.parents, b: a}, distinct, self.flags,
                      self.when + (atom,))


_ADDRESS = re.compile(r"0[xX][0-9a-fA-F]{40}")


def _initial_model(graph: AuthorizationGraph) -> _Model:
    roles = {NodeKind.USER: "no_code", NodeKind.CONTRACT: "code", NodeKind.CALLER: graph.caller_code_domain}
    return _Model({(key.lower() if _ADDRESS.fullmatch(key) else key): _CODE_DOMAINS[roles[node.kind]]
                   for key, node in graph.nodes.items()})


def _combine(parts: Iterable[Decision], *, conjunction: bool = True) -> Decision:
    pending = None
    for part in parts:
        if isinstance(part, bool):
            if part != conjunction:
                return part
        elif pending is None:
            pending = part
    return conjunction if pending is None else pending


def _eval(model: _Model, condition: Constraint) -> Decision:
    match condition:
        case Eq(a, b):
            return model.equal(a, b)
        case Neq(a, b):
            result = model.equal(a, b)
            return not result if isinstance(result, bool) else result
        case Flag(name, expected):
            if name in model.flags:
                return model.flags[name] == expected
            return Flag(name)
        case Not(clause):
            result = _eval(model, clause)
            return not result if isinstance(result, bool) else result
        case And(clauses) | Or(clauses):
            return _combine((_eval(model, c) for c in clauses), conjunction=isinstance(condition, And))
    raise TypeError(f"Unknown constraint: {condition!r}")


def _feasible(initial: _Model, requirements: Constraint) -> Iterator[_Model]:
    stack = [initial]
    while stack:
        model = stack.pop()
        result = _eval(model, requirements)
        if result is True:
            yield model
        elif result is not False:
            stack.extend((model.decide(result, False), model.decide(result, True)))


def _reach(model: _Model, caller: str, target: MoneyEdge, auths: tuple[AuthEdge, ...]
           ) -> tuple[CoverageProof | Eq | Flag | None, set[str]]:
    # Only proven transitions enter the queue. Delay unknowns until all known
    # chains are exhausted; an unconditional proof needs no irrelevant splits.
    queue = deque([(caller, ())])
    reached = {model.root(caller)}
    pending = None
    while queue:
        current, chain = queue.popleft()
        at_source = model.equal(current, target.src)
        if at_source is True:
            return CoverageProof(model.when, "R1" if chain else "R0", chain), reached
        if at_source is not False and pending is None:
            pending = at_source
        for auth in auths:
            owner = model.root(auth.owner)
            if owner in reached:
                continue
            step = _combine((model.equal(current, auth.grantee), _eval(model, And(auth.guard))))
            if step is True:
                reached.add(owner)
                queue.append((auth.owner, chain + (auth.edge_id,)))
            elif step is not False and pending is None:
                pending = step
    return pending, reached


def _counter_path(graph: AuthorizationGraph, model: _Model, shield: EdgeShield,
                  path: tuple[str, ...]) -> Decision:
    if len(path) not in (1, 2) or len(set(path)) != len(path) or shield.target_edge_id in path:
        return False
    edges = [graph.money_edges[key] for key in path]
    # The fact author attests the asset/price terms by naming the settlement
    # edges. Every intermediate hop must pass through a protocol contract.
    if (graph.nodes[edges[0].src].kind == NodeKind.CONTRACT
            or any(e.asset != edges[0].asset or e.action in (MoneyAction.BURN, MoneyAction.MINT)
                   for e in edges)
            or any(graph.nodes[e.dst].kind != NodeKind.CONTRACT for e in edges[:-1])):
        return False
    checks = [model.equal(edges[-1].dst, shield.bound_payee or shield.principal)]
    checks.extend(model.equal(a.dst, b.src) for a, b in zip(edges, edges[1:]))
    checks.extend(_eval(model, And(e.guard)) for e in edges)
    return _combine(checks)


def _shield(graph: AuthorizationGraph, model: _Model, caller: str, target: MoneyEdge,
            shield: EdgeShield) -> CoverageProof | Eq | Flag | None:
    common = _combine((model.equal(shield.principal, target.src), _eval(model, And(shield.guard))))
    if common is False:
        return None
    path: tuple[str, ...] = ()
    if isinstance(shield, CustodyReleaseShield):
        for edge_id in shield.delivery_edges:
            delivery = graph.money_edges[edge_id]
            active = _combine((common, _eval(model, And(delivery.guard)),
                               model.equal(delivery.dst, shield.bound_recipient)))
            if active is True:
                return CustodyReleaseProof(model.when, shield.mode.value, shield_id=shield.shield_id,
                                          delivery_edge_id=edge_id)
            if active is not False:
                return active
        return None
    if shield.mode == ShieldMode.A2_NAMED_CALLER:
        term = shield.named_caller is not None and model.equal(shield.named_caller, caller)
    elif shield.mode in (ShieldMode.A2_FIXED_RECIPIENT, ShieldMode.A3_FIXED_RECIPIENT):
        term = shield.bound_recipient is not None and model.equal(shield.bound_recipient, target.dst)
    else:
        term: Decision = False
        for candidate in shield.counter_edge_paths:
            active = _counter_path(graph, model, shield, candidate)
            if active is True:
                term, path = True, candidate
                break
            if active is not False and term is False:
                term = active
    result = _combine((common, term))
    if result is True:
        return CoverageProof(model.when, shield.mode.value, shield_id=shield.shield_id,
                             counter_edge_path=path)
    return None if result is False else result


def _witness(graph: AuthorizationGraph, model: _Model, reached: set[str],
             target: MoneyEdge) -> tuple[Counterexample, tuple[RejectedEvidence, ...]]:
    # Complete the partial partition with fresh, distinct classes and false flags.
    # Include unused symbols in the exported witness so it can be replayed.
    groups: dict[str, list[str]] = {}
    symbols = set(graph.nodes)
    flags = dict(model.flags)
    constraints = list(graph.path_constraints)
    for rejection in graph.rejected_evidence:
        constraints.extend(rejection.guard)
    for collection in (graph.auth_edges, graph.money_edges, graph.edge_shields):
        for record in collection.values():
            constraints.extend(record.guard)
    while constraints:
        match constraints.pop():
            case Eq(lhs, rhs) | Neq(lhs, rhs):
                symbols.update((lhs, rhs))
            case Flag(name, _):
                flags.setdefault(name, False)
            case Not(clause):
                constraints.append(clause)
            case And(clauses) | Or(clauses):
                constraints.extend(clauses)
    for symbol in sorted(symbols):
        groups.setdefault(model.root(symbol), []).append(symbol)
    partitions = tuple(tuple(group) for group in groups.values())
    reason = f"{target.src} is outside caller reach for {target.asset} and has no matching active edge shield."
    example = Counterexample(partitions, flags, tuple(sorted(reached)), reason)
    witness_model = replace(model, flags=flags, complete=True)
    diagnostics = tuple(
        rejection for rejection in graph.rejected_evidence
        if _eval(witness_model, And(rejection.guard)) is True
        and (rejection.target_edge_id == target.edge_id
        or (rejection.target_edge_id is None and rejection.subject is not None
            and model.root(rejection.subject) == model.root(target.src)
            and asset_matches(rejection.meta.get("asset", "*"), target.asset)))
    )
    return example, diagnostics


def _analyze_edge(graph: AuthorizationGraph, initial: _Model, caller: str,
                  target: MoneyEdge) -> EdgeAnalysis:
    auths = tuple(a for a in graph.auth_edges.values() if a.enforced
                  and (not graph.execution_context or
                       graph.execution_context["compiled_origins"]["items"][a.edge_id]["target"] == target.edge_id)
                  and (a.auth_kind != PersonAuthKind.DELEGATION or a.meta["target"] == target.edge_id)
                  and asset_matches(a.asset, target.asset)
                  and (a.amount is None or a.amount == target.amount))
    shields = tuple(s for s in graph.edge_shields.values()
                    if s.target_edge_id == target.edge_id and asset_matches(s.asset, target.asset))
    requirements = And(tuple(graph.path_constraints) + target.guard)
    proofs: list[CoverageProof] = []
    for feasible in _feasible(initial, requirements):
        stack = [feasible]
        while stack:
            model = stack.pop()
            # Classify self coverage separately even when an unconditional A1 exists.
            self_debit = model.equal(caller, target.src)
            if isinstance(self_debit, Eq):
                stack.extend((model.decide(self_debit, False), model.decide(self_debit, True)))
                continue
            coverage, reached = _reach(model, caller, target, auths)
            if not isinstance(coverage, CoverageProof):
                pending = coverage
                for shield in shields:
                    result = _shield(graph, model, caller, target, shield)
                    if isinstance(result, CoverageProof):
                        coverage = result
                        break
                    if pending is None:
                        pending = result
                else:
                    coverage = pending
            if isinstance(coverage, CoverageProof):
                proofs.append(coverage)
            elif coverage is not None:
                # Try independent principals and disabled guards first when
                # looking for a counterexample to universal coverage.
                stack.extend((model.decide(coverage, True), model.decide(coverage, False)))
            else:
                witness, diagnostics = _witness(graph, model, reached, target)
                return EdgeAnalysis(target.edge_id, "SUSPICIOUS", counterexample=witness,
                                    diagnostic_breaks=diagnostics)
    if not proofs:
        return EdgeAnalysis(target.edge_id, "EDGE_INFEASIBLE")
    status = "COVERED_SHIELD" if any(p.shield_id is not None for p in proofs) else "COVERED_REACH"
    return EdgeAnalysis(target.edge_id, status, tuple(proofs))


def analyze_q1(graph: AuthorizationGraph) -> AnalysisReport:
    errors = graph.validate()
    if errors:
        raise ValueError("Invalid authorization graph: " + ", ".join(errors))
    initial = _initial_model(graph)
    caller = next(n.node_id for n in graph.nodes.values() if n.kind == NodeKind.CALLER)
    non_q1 = tuple(NonQ1Edge(e.edge_id) for e in graph.money_edges.values()
                   if graph.nodes[e.src].kind == NodeKind.CONTRACT)
    targets = [e for e in graph.money_edges.values() if graph.nodes[e.src].kind != NodeKind.CONTRACT]
    if next(_feasible(initial, And(tuple(graph.path_constraints))), None) is None:
        return AnalysisReport("PATH_INFEASIBLE",
                              tuple(EdgeAnalysis(e.edge_id, "EDGE_INFEASIBLE") for e in targets), non_q1)
    checked = tuple(_analyze_edge(graph, initial, caller, e) for e in targets)
    verdict = "SUSPICIOUS" if any(e.status == "SUSPICIOUS" for e in checked) else "SAFE"
    return AnalysisReport(verdict, checked, non_q1)

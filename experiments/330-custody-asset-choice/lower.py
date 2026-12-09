"""Lower source facts to the existing anonymous decision and basis interface."""
from scanner.authorization.graph import Graph
from scanner.authorization.terms import path
from choices import facts


def decisions(model):
    for fact in facts(model):
        graph = Graph(model,fact.effect,[fact.source,fact.recipient],fact.asset)
        if fact.route:
            graph.path.append(graph.predicate(path(fact.route)))
        for axis,bound,evidence in fact.bindings:
            graph.basis(axis,bound,evidence)
        yield fact.effect,graph

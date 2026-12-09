"""Source-backed choices collected per compiled host, then projected at their actual effect."""
from collections import defaultdict
import subprocess

from . import asset_choice, scalar_claim, registered_roles, record_delivery
from .claim_arithmetic import bind_return, certificate
from .claim_graph import graph_for
from .extract import Extractor
from .graph import Graph
from .influence import selected
from .immutable import required_roles
from .reserve_graph import reserve_decisions
from .reserves import domains, pairs
from .terms import path


def claim_decisions(models, table, returns):
    if not table:
        return
    uses = scalar_claim.unique_uses(models, table)
    for model in models:
        for change in scalar_claim.movements(model, table, uses):
            evaluated = scalar_claim.internal_source(model, change.surplus_key, change.debit)
            if evaluated:
                frame_id, frame = evaluated
                loc = frame['def']
                template = returns.get((loc[0], *loc[3:]))
                expression = bind_return(template, model, frame_id) if template else None
            else:
                expression = ['value', change.surplus]
            if expression is None:
                continue
            numeric = certificate(change, expression)
            if numeric['answers'][0] != 'sat' or numeric['answers'][2] != 'unsat':
                continue
            source = scalar_claim.source_evidence(model, change.surplus_key, change.debit)
            funding = scalar_claim.receipt_links(model, change, expression, source)
            graph = graph_for(model, change, funding)
            evidence = dict(debit=change.debit['at'], credit=change.credit['at'],
                            origin=change.origin.receipt, recipient=change.recipient.receipt,
                            arithmetic=numeric, funding=[p['at'] for p, _ in funding],
                            source=source, surplus=change.surplus, quantity=change.quantity)
            yield model, change.debit, graph, evidence


def reserve_choices(group):
    partitions = [d for m in group for d in domains(m)]
    if partitions:
        payouts = [p for m in group for p in pairs(m)]
        for payout, graph, evidence in reserve_decisions(partitions, payouts):
            yield payout.m, payout.payment, graph, evidence


def host_facts(models, stages, data):
    decisions = defaultdict(list)
    table = scalar_claim.offsets(data.get('deltas', {}))
    returns = {(file, *row['span']): row['body']
               for file, rows in data.get('returns', {}).items() for row in rows}
    for (file, host), group in models.items():
        routes = []
        if 'C1' in stages:
            routes.append(('C1', 'registered instruction', registered_roles.decisions(group, 'dispatch')))
        if 'C2' in stages:
            routes.append(('C2', 'registered policy selection', registered_roles.decisions(group, 'grant')))
        if 'E3' in stages:
            routes.append(('E3', 'registered record delivery', record_delivery.decisions(group)))
        if 'E1' in stages:
            routes.append(('E1', 'scalar claim transfer', claim_decisions(group, table, returns)))
        if 'E2' in stages:
            routes.append(('E2', 'reserve payout asset', reserve_choices(group)))
        for family, kind, facts in routes:
            try:
                for model, effect, graph, evidence in facts:
                    decisions[model].append((family, kind, effect, graph, evidence))
            except (KeyError, ValueError, IndexError, TypeError, RecursionError, subprocess.SubprocessError) as error:
                stages[family]['issues'].append(f'{file} · {host} · {kind}: {error}')
    return decisions


def custody_decisions(model):
    for fact in asset_choice.facts(model):
        graph = Graph(model, fact.effect, [fact.source, fact.recipient], fact.asset)
        selected(graph,fact.effect,'asset dispatched from custody',fact.effect.get('asset'))
        if fact.route:
            graph.path.append(graph.predicate(path(fact.route)))
        for axis, bound, source in fact.bindings:
            if axis == 'object':
                graph.configured_asset(bound, source)
            else:
                graph.designated(axis, bound, source)
        # Preserve the guards on related uses of the same dispatched asset for independent review.
        onward = []
        for call in model.own:
            if (call['i'] > fact.effect['i'] and call['k'] == 'external_call'
                    and model.val(call.get('target')) == fact.recipient
                    and fact.asset in (model.val(i) for i in call.get('args', []))):
                onward.append(dict(site=call['at'], method=call['method'],
                                   condition=graph.predicate(model.guards_for(call))))
        yield 'E2', 'custody asset choice', fact.effect, graph, dict(onward=onward)


def path_decisions(row, model, selected, bindings, immutable):
    if 'E2' in selected and not model.ir['limits']['truncated'] and model.root_end is not None and not row.get('wireIssue'):
        view = model
        if 'wire' in row:
            view = Extractor(row['wire'], model.entry, model.state, bindings, model.source, model.decider,
                             references=row.get('wireReferences'))
            view.entry_owner = getattr(model,'entry_owner',None)
        if not view.ir['limits']['truncated'] and view.root_end is not None:
            yield from custody_decisions(view)
    variant = row.get('arrayPath') or {}
    if 'E3' not in selected or 'ir' not in variant:
        return
    sliced = model.empty_array_model
    for family, kind, effect, graph in sliced.facts({'E3'}):
        for arg in variant['args']:
            graph.path.append(graph.predicate(('=', f'length(A{arg})', '0')))
        yield family, kind, effect, graph, dict(empty_arrays=variant['args'], trace=variant['trace'])
    model.semantic_sites.extend(s for s in sliced.semantic_sites if s not in model.semantic_sites)

"""Authority to direct an account transfer on the host's own balance ledger."""
from functools import lru_cache
from collections import defaultdict

from .terms import FALSE, TRUE, both, either, path


def grant_routes(unit, upper, owner, epoch):
    """Return the paths on which the checked limit came from allowance[owner][caller]."""
    terms = unit.terms
    term = terms[upper]
    arms = term[1] if term and term[0] == 'choice' else [(upper, [])]
    accepted, other = [], []
    for ref, guards in arms:
        value = terms[ref]
        # The grant must predate this call. A grant just created by the caller
        # cannot authorize the caller's own instruction.
        cell = terms[value[1]] if value and value[0] == 'snapshot' and value[2:] == [0, epoch] else None
        source = terms[cell[1]] if cell and cell[0] == 'index' and terms[cell[2]] == ['caller'] else None
        authorized = (source and source[0] == 'index' and source[2] == owner
                      and terms[source[1]] == ['state', unit.allowance])
        (accepted if authorized else other).append(path(guards))
    if accepted:
        return both(either(*accepted), ('not', either(*other))) if other else either(*accepted)


def committed_grant(unit, debit, credit, owner, amount, epoch):
    """A successful local call commits its mandatory checks, including checks after the writes."""
    model = unit.model
    if not unit.allowance:
        return FALSE, []
    if epoch and any(e['k'] == 'low_level_call' or
                     (e.get('method') or e.get('dispatch')) in ('delegatecall','callcode')
                     for e in model.effects if e['i'] < debit['i']):
        return FALSE, []
    checked_spends = []
    for write in model.effects:
        if write.get('slot', {}).get('id') != unit.allowance:
            continue
        change = unit.leg(write, unit.allowance, 2, after_hook=True)
        if (not change or change.sign != '-' or not change.bounded or change.amount != amount
                or change.keys[0] != owner or unit.terms[change.keys[1]] != ['caller']
                or unit.terms[change.store['prior']][2:] != [0, epoch]):
            if write['i'] < credit['i']:
                return FALSE, []
            continue
        # All three effects commit in the same transaction; the grant snapshot
        # must still be the original version in the balance epoch.
        if not write.get('caught') and not write.get('conditional'):
            checked_spends.append(write)

    sites = {}
    maximum = ['num', str(2**256 - 1)]

    @lru_cache(None)
    def evidence(guard):
        condition = model.ir['conds'][guard]
        if 'or' in condition:
            return either(*(both(path(arm), either(*(evidence(g) for g in arm))) for arm in condition['or']))
        checks = []
        for op, left, right in unit.tests([guard]):
            for limit, lower, ordered in ((left, right, op in ('>', '>=', '==')),
                                          (right, left, op in ('<', '<=', '=='))):
                if not ordered or (lower != amount and unit.terms[lower] != maximum):
                    continue
                # A mandatory decision already made before a hook remains part
                # of this instruction. Testing a pre-hook cached value after it does not.
                observed_epoch = unit.refs['guardEpochs'].get(str(guard))
                when = grant_routes(unit, limit, owner, observed_epoch)
                if when is not None:
                    checks.append(both(path([guard]), when))
                    sites[guard] = condition['at']
        return either(*checks)

    routes = [evidence(g) for g in dict.fromkeys([*debit['c'], *model.root_end])]
    opposite = unit.refs.get('oppositeBranches', {})
    for spend in checked_spends:
        routes.append(path(spend['c']))
        sites[('write',spend['i'])] = spend['at']
        for guard in spend['c']:
            other = opposite.get(str(guard))
            if other:
                routes.append(both(evidence(other),path(g for g in spend['c'] if g != guard)))
    covered = either(*routes)
    return covered, list(sites.values())


def instructions(model, unit):
    writes = [w for w in model.effects if w.get('slot', {}).get('id') == unit.slot]
    routes = defaultdict(list)
    for write in writes:
        routes[frozenset(write['c']).difference(model.root_end)].append(write)
    opposite = unit.refs.get('oppositeBranches', {})
    for route, legs in routes.items():
        if len(legs) != 2 or any(w.get('conditional') or w.get('caught') for w in legs):
            continue
        # Count both legs on this execution. Discard a competing ledger write
        # only when the frontend observed opposite outcomes of one evaluation.
        excluded = {opposite.get(str(g)) for g in route}
        if any(route != other and excluded.isdisjoint(other) for other in routes):
            continue
        yield from transfer_pair(model, unit, *legs)


def transfer_pair(model, unit, debit, credit):
    plus = unit.leg(credit, unit.slot, 1, after_hook=True)
    if not plus or plus.sign != '+':
        return
    pair = model.writeback_pairs.get(credit['i'])
    if pair and pair['debit'] == debit['at']:
        store, = unit.stores[debit['f'], tuple(debit['at'])]
        cell = unit.terms[store['ref']]
        if cell[0] != 'index' or unit.terms[cell[1]] != ['state', unit.slot]:
            return
        owner = cell[2]
    else:
        minus = unit.leg(debit, unit.slot, 1, after_hook=True)
        if not minus or minus.sign != '-' or not minus.bounded or minus.amount != plus.amount:
            return
        owner, = minus.keys
    if owner == plus.keys[0] or any(e['k'] in ('external_call','low_level_call','contract_creation')
                                    for e in model.effects if debit['i'] < e['i'] < credit['i']):
        return
    account = unit.terms[owner]
    if account == ['caller']:
        role = 'U'
    elif account[0] == 'arg' and account[1] in model.inputs:
        role = model.inputs[account[1]][0]
    else:
        return
    # The source may select its recipient. A delegate also needs a checked
    # grant from this source, naming this caller, for this transfer.
    epoch = unit.terms[plus.store['prior']][3]
    delegated, checks = committed_grant(unit, debit, credit, owner, plus.amount, epoch)
    evidence = dict(ledger=unit.slot, debit_effect=debit['i'], credit_effect=credit['i'], debit=debit['at'], credit=credit['at'], source=role,
                    target=model.principal(credit), allowance_checks=checks)
    bases = [('U', 'source allowance for caller', delegated)] if delegated != FALSE else []
    if bases:
        yield debit['i'], (bases, evidence)
    yield credit['i'], ([(role, 'transfer source', TRUE), *bases], evidence)

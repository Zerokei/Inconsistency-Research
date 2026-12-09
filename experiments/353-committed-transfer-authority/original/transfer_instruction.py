"""Authority to direct an account transfer on the host's own balance ledger."""
from .terms import TRUE, both, either, path


def grant_routes(unit, upper, owner):
    """Return the paths on which the checked limit came from allowance[owner][caller]."""
    terms = unit.terms
    term = terms[upper]
    arms = term[1] if term and term[0] == 'choice' else [(upper, [])]
    accepted, other = [], []
    for ref, guards in arms:
        value = terms[ref]
        # The grant must predate this call. A grant just created by the caller
        # cannot authorize the caller's own instruction.
        cell = terms[value[1]] if value and value[0] == 'snapshot' and value[2:] == [0, 0] else None
        source = terms[cell[1]] if cell and cell[0] == 'index' and terms[cell[2]] == ['caller'] else None
        authorized = (source and source[0] == 'index' and source[2] == owner
                      and terms[source[1]] == ['state', unit.allowance])
        (accepted if authorized else other).append(path(guards))
    if accepted:
        return both(either(*accepted), ('not', either(*other))) if other else either(*accepted)


def instructions(model, unit):
    # The simple transfer has one source and one destination. Split transfers
    # retain their separate debit/fee accounting in TransferFunding.
    writes = [w for w in model.effects if w.get('slot', {}).get('id') == unit.slot]
    if len(writes) != 2 or any(w.get('conditional') or w.get('caught') for w in writes):
        return
    debit, credit = writes
    if (debit['f'], debit['c']) != (credit['f'], credit['c']):
        return
    plus = unit.leg(credit, unit.slot, 1)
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
        minus = unit.leg(debit, unit.slot, 1)
        if not minus or minus.sign != '-' or not minus.bounded or minus.amount != plus.amount:
            return
        owner, = minus.keys
    if owner == plus.keys[0] or any(e['k'] in ('external_call','low_level_call','contract_creation')
                                    for e in model.effects[debit['i']+1:credit['i']]):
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
    delegated, checks = [], []
    if unit.allowance and not any(w.get('slot', {}).get('id') == unit.allowance
                                  for w in model.effects[:credit['i']]):
        for guard in debit['c']:
            for op, left, right in unit.tests([guard]):
                if left == plus.amount and op in ('<=','<','=='):
                    limit = right
                elif right == plus.amount and op in ('>=','>','=='):
                    limit = left
                else:
                    continue
                when = grant_routes(unit, limit, owner)
                if when is not None:
                    delegated.append(both(path([guard]), when))
                    checks.append(model.ir['conds'][guard]['at'])
    evidence = dict(ledger=unit.slot, debit=debit['at'], credit=credit['at'], source=role,
                    target=model.principal(credit), allowance_checks=checks)
    bases = [('U', 'source allowance for caller', either(*delegated))] if delegated else []
    if bases:
        yield debit['i'], (bases, evidence)
    yield credit['i'], ([(role, 'transfer source', TRUE), *bases], evidence)

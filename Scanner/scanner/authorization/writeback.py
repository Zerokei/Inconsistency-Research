"""Recover a write's value relative to a particular read of the same account cell."""
from collections import defaultdict

from .immutable import local_frame


def account_cell(terms, ref, ledger):
    # A repeated spelling of a mutable address expression does not fix its value.
    while ref:
        term = terms[ref]
        if term[0] == 'state':
            return term[1] == ledger
        if term[0] == 'index':
            if terms[term[2]][0] not in ('arg', 'caller', 'self', 'num'):
                return False
        elif term[0] != 'field':
            return False
        ref = term[1]
    return False


def snapshot_debits(unit):
    model, terms = unit.model, unit.terms
    reads = defaultdict(list)
    for read in unit.refs['reads']:
        if read.get('snapshot') and local_frame(model, read['f']):
            reads[read['snapshot']].append(read)
    for write in model.writes:
        if model.principal(write) is None or not local_frame(model, write['f']):
            continue
        stores = unit.stores[write['f'], tuple(write['at'] or ())]
        if len(stores) != 1 or not unit.intact_locals(write):
            continue
        store, = stores
        if store['syntax'] != '=' or not account_cell(terms, store['ref'], write['slot']['id']):
            continue
        value = terms[store['value']]
        helper = store.get('helper')
        static = value and value[:3] == ['op', '-', 'uint256']
        if static:
            old, amount, unchecked = value[3:]
        elif helper and (not value or value[0] == 'choice'):
            old, amount = helper['args']
            unchecked = True  # The helper question assumes the amount is bounded.
        else:
            continue
        if not old or not amount or terms[old][:2] != ['snapshot', store['ref']]:
            continue
        if terms[amount][0] not in ('arg', 'num', 'snapshot'):
            continue
        sites = [r['at'] for r in reads[old] if r['seq'] < store['seq']]
        if not sites:
            continue
        guards = [g for g in write['c'] if old != amount and unit.refs['guardOrder'][str(g)] < store['seq'] and
                  unit.at_most(amount, old, [g])]
        if not (unit.checked and not unchecked or guards or old == amount):
            continue
        proof = dict(ledger=write['slot']['id'], holder=model.principal(write), reads=sites,
                     write=write['at'], guards=[model.ir['conds'][g]['at'] for g in guards],
                     arithmetic='typed subtraction',
                     bound='checked arithmetic' if unit.checked and not unchecked else
                           'identical operands' if old == amount else 'path guard',
                     current_value='proven' if store['prior'] == old else 'unproven')
        prior = terms[store['prior']]
        if prior and old != store['prior']:
            if prior[2] != terms[old][2]:
                proof['intervening_ledger_write'] = True
            if prior[3] != terms[old][3]:
                proof['intervening_opaque_effect'] = True
        if helper:
            proof['helper'] = model.frames[helper['frame']]['def']
        if not static:
            file, _, _, start, end = proof['helper']
            context = dict(function=model.source[file][start:end].decode(), arithmetic='uint256',
                           compiler_checked_default=unit.checked)
            receipt = model.decider.difference(context)
            model.semantic_sites.append(dict(at=write['at'], kind='snapshot difference', **receipt))
            if receipt['choice'] != 'yes':
                continue
            proof.update(arithmetic='helper receipt', request_sha256=receipt['request_sha256'])
        term = terms[amount]
        quantity = model.inputs[term[1]][0] if term[0] == 'arg' else term[1] if term[0] == 'num' else None
        proof['amount'] = quantity
        yield write, amount, proof


def bind_writebacks(model, unit):
    """Keep the observed movement separate from a certificate of funded transfer."""
    debits = defaultdict(list)
    for write, amount, proof in snapshot_debits(unit):
        model.snapshot_debits[write['i']] = proof
        if proof['current_value'] == 'unproven' and write['op'] == 'subtract':
            # Normalization of a direct old-x assignment can look like -= to
            # sibling analyses. A stale write cannot be used as a current charge.
            write['op'] = 'set'
            write.pop('delta', None)
        debits[write['slot']['id'], write['f'], tuple(write['c']), amount].append(write)
    if not debits:
        return
    credits = defaultdict(list)
    for write in model.writes:
        slot = write['slot']['id']
        if len(write['slot']['seg']) != 1 or model.principal(write) is None:
            continue
        leg = unit.leg(write, slot, 1)
        if leg and leg.sign == '+':
            credits[slot, write['f'], tuple(write['c']), leg.amount].append(write)
    for key, matches in credits.items():
        sources = debits.get(key, [])
        if len(matches) == len(sources) == 1:
            credit, debit = matches[0], sources[0]
            intervening = model.effects[debit['i']+1:credit['i']]
            if (debit['i'] < credit['i'] and model.principal(debit) != model.principal(credit)
                    and not any(e.get('slot', {}).get('id') == key[0] or
                                e['k'] in ('external_call', 'low_level_call', 'contract_creation') for e in intervening)):
                model.writeback_pairs[credit['i']] = dict(debit=debit['at'], credit=credit['at'],
                    source=model.principal(debit), target=model.principal(credit),
                    amount=model.snapshot_debits[debit['i']]['amount'],
                    current_value=model.snapshot_debits[debit['i']]['current_value'])

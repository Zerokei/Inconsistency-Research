"""Bind a caller's checked account consumption to its particular settlement."""
from collections import defaultdict

from .account_arithmetic import AccountArithmetic
from .field_use import matching_stores, payouts
from .immutable import local_frame


def location(terms, ref):
    """Keep field declarations distinct, and treat array/mapping indices as potentially aliasing."""
    path = []
    while ref:
        node = terms[ref]
        if node[0] == 'state':
            return node[1], tuple(reversed(path))
        if node[0] not in ('index', 'field'):
            break
        path.append((node[0], node[2]))
        ref = node[1]
    return None, ()


def aliases(left, right):
    # A write to a whole struct can overwrite any of its members.
    return all(a == b or a[0] == b[0] == 'index' for a, b in zip(left, right))


def checked_operands(terms, ref, operator):
    node = terms[ref] if ref else ()
    if len(node) == 6 and node[:2] == ['op', operator] and not node[5]:
        return node[3], node[4]
    return ()


def stable_quantity(terms, amount, consumed, mutations):
    """A snapshot and a subsequent read may have the same storage expression."""
    pending = [amount]
    seen = set()
    while pending:
        ref = pending.pop()
        if ref == consumed or ref in seen:
            continue
        seen.add(ref)
        node = terms[ref]
        if node[0] == 'op':
            pending.extend(node[3:5])
        elif node[0] not in ('arg', 'num', 'external', 'caller', 'self'):
            root, path = location(terms, ref)
            if root is None or any(aliases(path, p) for _, p in mutations[root]):
                return False
            pending.extend(v for tag, v in path if tag == 'index')
    return True


def bounds(model, move, caller, mutations):
    refs = model.references
    terms = refs['terms']
    cell, amount = move.store['ref'], move.amount
    for guard in reversed(move.effect['c']):
        seq = refs['guardOrder'].get(str(guard))
        if not seq or seq >= move.store['seq'] or not local_frame(model, model.ir['conds'][guard]['f']):
            continue
        for test in refs['useGuards'].get(str(guard), ()):
            lo, hi = test['lower'], test['upper']
            if move.sign == '-' and (lo, hi) == (amount, cell):
                yield guard, cell
            if (move.sign != '+' or not model.compiler_version.startswith('0.8.')
                    or not move.bounded or move.store['unchecked']):
                continue
            # The tested sum or difference must use checked arithmetic.
            if checked_operands(terms, lo, '+') in ((cell, amount), (amount, cell)):
                cap = hi
            else:
                diff = checked_operands(terms, hi, '-')
                if not diff or (lo, diff[1]) not in ((amount, cell), (cell, amount)):
                    continue
                cap = diff[0]
            if cap:
                root, path = location(terms, cap)
                keys = [v for tag, v in path if tag == 'index']
                if terms[cap][0] == 'num' or (root is not None and keys in ([], [caller])
                                              and not any(aliases(path, p) for _, p in mutations[root])):
                    yield guard, cap


def settlements(model):
    refs = model.references
    if not refs.get('terms') or model.ir['limits']['truncated'] or model.root_end is None:
        return
    terms = refs['terms']
    stores = matching_stores(model)
    mutations = defaultdict(list)
    arithmetic = AccountArithmetic(refs)
    for effect in model.effects:
        if 'slot' in effect:
            records = stores[effect['f'], tuple(effect['at'] or ())]
            path = location(terms, records[0]['ref'])[1] if len(records) == 1 else ()
            mutations[effect['slot']['id']].append((effect['i'], path))

    changes = []
    for w in model.writes:
        records = stores[w['f'], tuple(w['at'] or ())]
        if not local_frame(model, w['f']) or len(records) != 1:
            continue
        store = records[0]
        root, path = location(terms, store['ref'])
        keys = tuple(v for tag, v in path if tag == 'index')
        if len(keys) != 1 or terms[keys[0]] != ['caller'] or root != w['slot']['id']:
            continue
        if any(i != w['i'] and aliases(path, p) for i, p in mutations[root]):
            continue
        move = arithmetic.movement(model, w, store, keys, [w])
        if (move.sign and move.amount and terms[move.amount] != ['num', '0']
                and stable_quantity(terms, move.amount, store['ref'], mutations)):
            changes.extend((move, g, cap) for g, cap in bounds(model, move, keys[0], mutations))
    if not changes:
        return

    # Unknown calls or writes may invalidate a bound or change a quantity between uses.
    barriers = []
    for e in model.effects:
        if 'slot' in e or e['k'] in ('external_call', 'low_level_call', 'asset_transfer_intent',
                                     'native_transfer_intent', 'contract_creation'):
            barriers.append((e['i'], refs['effects'].get(str(e['i']), {}).get('seq')))
    for pay, quantity in payouts(model):
        obs = refs['effects'].get(str(pay['i']), {})
        if not obs.get('to') or terms[obs['to']] != ['caller'] or not obs.get('from') or terms[obs['from']] != ['self']:
            continue
        asset = obs.get('asset')
        if not asset or terms[asset][0] != 'state' or mutations[terms[asset][1]]:
            continue
        for move, guard, cap in changes:
            w = move.effect
            if (w['i'] >= pay['i'] or obs['quantity'] != move.amount or set(w['c']) != set(pay['c'])):
                continue
            if terms[move.amount][0] not in ('arg', 'num') and w.get('delta') != quantity:
                continue
            start, end = refs['guardOrder'][str(guard)], obs['seq']
            if any(start <= g['after'] < end for g in refs.get('gaps', ())):
                continue
            if any(idx != w['i'] and (seq is None or start < seq < end) for idx, seq in barriers):
                continue
            if any(r['ref'] == move.store['ref'] and move.store['seq'] < r['seq'] < end for r in refs['reads']):
                continue
            yield w, pay, dict(guard=model.ir['conds'][guard]['at'], consume=w['at'], payout=pay['at'],
                               ledger=w['slot']['id'], asset=terms[asset][1], holder='U', movement=move.sign,
                               bound_ref=cap, quantity_ref=move.amount)
            break

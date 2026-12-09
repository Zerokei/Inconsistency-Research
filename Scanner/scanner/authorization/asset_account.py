"""Bind deposits and redemptions to the currency coordinate of the same account cell."""
from ..static_facts import local_frame
from ..claim_checkpoint import observation_start
from .account_arithmetic import AccountArithmetic
from .field_use import matching_stores, payouts
from .quota import location
from .terms import both


def fungible(payment, observation):
    return payment['k'] == 'asset_transfer_intent' and not payment.get('caught') and (
        payment.get('family') == 'erc20' or payment.get('family') is None and observation.get('booleanReturn'))

def current_read(refs, store):
    if store['syntax'] != '=':
        return True
    start = observation_start(store, refs.get('numericAliases', ()))
    # A saved value from before an external call may have been superseded.
    return (not any(start <= g['after'] < store['seq'] for g in refs.get('gaps', ()))
            and not any(start < s['seq'] < store['seq'] for s in refs['stores'] if s is not store))


def competing_credit(terms, other, amount):
    if other.get('operand') == amount or other.get('value') == amount or other['op'] == '+=':
        return True
    rhs = terms[other['value']] if other['value'] else ()
    return bool(rhs and rhs[0]=='op' and rhs[1]=='+' and other['ref'] in rhs[3:5])



def comparisons(model, terms, ref, other, equal):
    for key, term in model.references['tests'].items():
        guard = int(key)
        cond = model.ir['conds'][guard]
        node = terms[term]
        if (node[0] == 'op' and (node[1], cond['yes']) in
                ({('==', True), ('!=', False)} if equal else {('==', False), ('!=', True)})
                and set(node[3:5]) == {ref, other} and local_frame(model, cond['f'])):
            yield guard


def receipts(model):
    refs = model.references
    terms = refs.get('terms', [])
    if (['callValue'] not in terms or ['num', '0'] not in terms
            or model.ir['limits']['truncated'] or model.root_end is None):
        return
    # Value dispatched by this invocation, or a repeated operation, can spend the receipt again.
    if refs.get('explicitCallValue') or any(e['k'] in ('native_transfer_intent', 'low_level_call', 'contract_creation')
           or e.get('value') and 'slot' not in e for e in model.effects):
        return
    if any('loop' in c['k'] for c in model.ir['conds'][1:]):
        return
    if any(g['reason'] not in ('external_target_implementation_unbound','external_instance_identity_unverified')
           for g in refs.get('gaps', ())):
        return
    zero, value = terms.index(['num', '0']), terms.index(['callValue'])
    effects = refs['effects']
    arithmetic = AccountArithmetic(refs)
    stores = matching_stores(model)
    for w in model.writes:
        if not local_frame(model, w['f']):
            continue
        records = stores[w['f'], tuple(w['at'] or ())]
        if len(records) != 1:
            continue
        store, = records
        root, path = location(terms, store['ref'])
        keys = [v for tag, v in path if tag == 'index']
        coordinates = model.keys(w)
        if (root != w['slot']['id'] or len(keys) != 2 or len(coordinates) != 2
                or not all(t.startswith(('address','contract ')) for t,_ in coordinates)):
            continue
        move = arithmetic.movement(model, w, store, keys, [w])
        amount = move.amount
        if move.sign != '+' or not amount or terms[amount][0] != 'arg' or not current_read(refs,store):
            continue
        # Two distinct credits cannot each spend the same native receipt.
        if any(s is not store and competing_credit(terms,s,amount) for s in refs['stores']):
            continue
        if any('mint' in e['k'] for e in model.effects):
            continue
        for p in model.pulls:
            obs = effects.get(str(p['i']), {})
            asset = obs.get('asset')
            if (not fungible(p, obs) or p['i'] >= w['i'] or not asset or keys.count(asset) != 1 or terms[asset][0] != 'arg'
                    or not obs.get('from') or terms[obs['from']] != ['caller']
                    or not obs.get('to') or terms[obs['to']] != ['self'] or obs.get('quantity') != amount):
                continue
            if not set(comparisons(model, terms, asset, zero, False)).intersection(p['c']):
                continue
            for currency in comparisons(model, terms, asset, zero, True):
                for payment in comparisons(model, terms, value, amount, True):
                    # A successful alternative reaching this specific write must require both tests.
                    if not any({currency, payment}.issubset(arm) for k in w['c']
                               for arm in model.ir['conds'][k].get('or', [])):
                        continue
                    proof = dict(currency_test=model.ir['conds'][currency]['at'],
                                 payment_test=model.ir['conds'][payment]['at'], alternative_receipt=p['at'],
                                 credit=w['at'], ledger=root, currency_index=keys.index(asset),
                                 holder=coordinates[1-keys.index(asset)][1],
                                 layout=[field if tag=='field' else None for tag, field in path])
                    yield w['i'], both(('g', currency), ('g', payment)), proof


def redemptions(model, deposits):
    refs = model.references
    terms = refs.get('terms', [])
    if (not deposits or ['num','0'] not in terms or any('loop' in c['k'] for c in model.ir['conds'][1:])
            or not model.compiler_version.startswith('0.8.')):
        return
    payments = [p for p, _ in payouts(model)]
    if not 1 <= len(payments) <= 2:
        return
    obs = refs['effects']
    stores = matching_stores(model)
    for w in model.writes:
        root = w['slot']['id']
        records = stores[w['f'],tuple(w['at'] or ())]
        if (root not in deposits or len(records) != 1 or not local_frame(model,w['f'])
                or sum(other['slot']['id']==root for other in model.writes) != 1):
            continue
        store, = records
        base, path = location(terms, store['ref'])
        keys = [v for tag, v in path if tag=='index']
        layout = [field if tag=='field' else None for tag, field in path]
        if base != root or len(keys) != 2 or store['unchecked']:
            continue
        move = AccountArithmetic(refs).movement(model,w,store,keys,[w])
        if move.sign != '-' or not move.bounded or terms[move.amount][0] != 'arg' or not current_read(refs,store):
            continue
        end = max(obs.get(str(p['i']),{}).get('seq') or 0 for p in payments)
        outputs = {p['i'] for p in payments}
        if any(e['i'] > w['i'] and e['i'] not in outputs and
               ('slot' not in e or e['slot']['id']==root) for e in model.effects):
            continue
        call_sites = {obs[str(i)]['seq'] for i in outputs}
        if any(store['seq'] < g['after'] <= end and (g['after'] not in call_sites or
               g['reason'] not in ('external_target_implementation_unbound','low_level_target_implementation_unbound'))
               for g in refs.get('gaps',())):
            continue
        for receipt in deposits[root]:
            if layout != receipt['layout']:
                continue
            pos = receipt['currency_index']
            asset = keys[pos]
            if terms[keys[1-pos]] != ['caller'] or terms[asset][0]!='arg':
                continue
            # At most one payment can use this debit. Each asset arm has the opposite discriminator.
            seen = set()
            for p in payments:
                payment = obs[str(p['i'])]
                native = p['k']=='native_transfer_intent'
                if (p['i'] <= w['i'] or not set(w['c']).issubset(p['c']) or native in seen
                        or not payment['to'] or terms[payment['to']] != ['caller']
                        or not payment['from'] or terms[payment['from']] != ['self']
                        or payment['quantity'] != move.amount
                        or not native and (not fungible(p, payment) or payment['asset'] != asset)
                        or not set(comparisons(model,terms,asset,terms.index(['num','0']),native)).intersection(p['c'])):
                    break
                seen.add(native)
            else:
                for p in payments:
                    yield p['i'], dict(deposit=receipt['credit'], debit=w['at'], payout=p['at'],
                                       ledger=root, currency_index=pos, holder='U')
                break


def bind_redemptions(models):
    deposits = {}
    for m in models:
        for _, proof in m.native_receipts.values():
            deposits.setdefault(proof['ledger'], []).append(proof)
    for m in models:
        m.asset_redemptions = dict(redemptions(m, deposits))
    # An observed debit followed by redemption identifies the business use of
    # this exact storage layout across entries on the same compiled host.
    redeemed = {(p['ledger'], tuple(r['layout'])) for m in models for p in m.asset_redemptions.values()
                for r in deposits[p['ledger']] if r['credit'] == p['deposit']}
    for m in models:
        m.redeemed_layouts = redeemed

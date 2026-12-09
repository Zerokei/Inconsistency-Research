"""Discharge a specific account cell, or refund the remainder of one prepayment."""
from collections import defaultdict

from ..static_facts import local_frame
from .account_arithmetic import AccountArithmetic
from .asset_account import current_read
from .exchange import Projection, register
from .exchange_payment import asset_role, balance_delta, committed, observation, stable_amount
from .field_use import matching_stores
from .quota import checked_operands, location
from .terms import FALSE, TRUE, MINT, both, path


def in_loop(model, effect):
    return any('loop' in model.ir['conds'][guard]['k'] for guard in effect['c'])


def paid_assets(models):
    assets = defaultdict(set)
    changed = {w['slot']['id'] for m in models for w in m.writes}
    for m in models:
        for w in m.writes:
            ledger = w['slot']['id']
            if w['op'] in ('delete','subtract') or w['op']=='set' and m.val(w.get('value'))=='0':
                continue
            group = m.exchange_projections.get((w['i'],'ledger credit'), ())
            if not group or m.proposals and not m.proposals.accepted_write(w,'credit'):
                assets[ledger].add(None)
                continue
            for _, cert in group:
                if cert.operation_kind != 'principal exchange':
                    continue
                exact = (cert.evidence.get('credit_term') in cert.evidence.get('principal_terms', ()) or
                         cert.evidence.get('net_receipt'))
                asset = cert.assets[0] if len(cert.assets)==1 and exact else None
                if asset and asset != 'native' and (
                        not asset.startswith('R') or not asset[1:].isdecimal() or int(asset[1:]) in changed):
                    asset = None
                assets[ledger].add(asset)
    return assets


def account_changes(model):
    refs = model.references
    stores = matching_stores(model)
    arithmetic = AccountArithmetic(refs)
    terms = refs['terms']
    for w in model.writes:
        if not local_frame(model,w['f']) or in_loop(model,w):
            continue
        hits = stores[w['f'], tuple(w['at'] or ())]
        if len(hits)!=1:
            continue
        store, = hits
        ledger, layout = location(terms, store['ref'])
        if ledger != w['slot']['id'] or not current_read(refs,store):
            continue
        if model.proposals and not model.proposals.accepted_write(w,'debit'):
            continue
        clear = w['op']=='delete' or (store['syntax']=='=' and store['value'] and terms[store['value']]==['num','0'])
        move = arithmetic.movement(model,w,store,(),[w])
        if clear or (move.sign=='-' and move.bounded):
            yield w, store, layout, store['ref'] if clear else move.amount, bool(clear)


def payout_conditions(model, pay):
    # Preconditions inside an all-or-revert wrapper can only make the whole
    # invocation revert. Outside branches still have to dominate both effects.
    verified = set(observation(model,pay).get('checkedBytes', ()))
    return [g for g in pay['c'] if model.ir['conds'][g]['f'] not in verified]


def mutual_path(model, a, b):
    guards = set(payout_conditions(model,b))
    return (set(a['c']) <= guards.union(model.root_end) and
            guards <= set(a['c']).union(model.root_end))


def live_snapshot(model, store, pay, ref):
    refs = model.references
    end = observation(model,pay)['seq']
    reads = [r['seq'] for r in refs['reads'] if r['ref']==ref and r['seq']<=end]
    if not reads or max(reads)>=store['seq']:
        return False
    ledger, _ = location(refs['terms'], ref)
    return not any(min(reads)<s['seq']<end and s is not store and location(refs['terms'],s['ref'])[0]==ledger
                   for s in refs['stores']) and not any(min(reads)<g['after']<end for g in refs.get('gaps',()))


def bind_claims(model, backing):
    terms = model.references['terms']
    payments = [p for p in model.pulls if model.val(p.get('from'))=='S']
    if len(payments)!=1:
        return
    pay, = payments
    if in_loop(model,pay):
        return
    success = committed(model,pay,pay)
    obs = observation(model,pay)
    asset = asset_role(model,pay)
    recipient = model.val(pay.get('to'))
    if success == FALSE or not obs.get('quantity') or recipient not in {'U', *(v[0] for v in model.inputs.values())}:
        return
    matches = []
    for w,store,layout,quantity,clear in account_changes(model):
        holder = model.principal(w)
        if not holder or holder != 'U' and holder != recipient or not mutual_path(model,w,pay):
            continue
        ledger = w['slot']['id']
        # Explicit asset coordinate or a separate deposit linking this ledger to one currency.
        # A full clearing payout cannot itself establish a previously unknown exchange rate.
        keys = [k for tag,k in layout if tag=='index']
        coordinates = model.keys(w)
        by_asset = (len(keys)==len(coordinates)==2 and len(layout)==2 and obs.get('asset')==keys[1] and
                    coordinates[1][1]==asset and keys[0]!=keys[1])
        if not by_asset and (len(layout)!=1 or backing.get(ledger) != {asset}):
            continue
        if not clear and sum(other['slot']['id']==ledger for other in model.writes)!=1:
            continue
        if clear:
            exact = (quantity == obs['quantity'] and w['i'] < pay['i'] and
                     live_snapshot(model,store,pay,quantity))
        elif w['i'] < pay['i']:
            exact = quantity == obs['quantity'] and stable_amount(terms,quantity)
        else:
            # A post-call read and checked -= consume the current position, including
            # after callbacks. A cached pre-call position is never used for writeback.
            exact = store['syntax']=='-=' and balance_delta(model,quantity,pay,False)
        if exact:
            matches.append((w,holder))
    if len(matches)!=1:
        return
    w,holder = matches[0]
    ledger = w['slot']['id']
    projections = [Projection(pay['i'], 'destination', (asset,'S'), recipient)]
    kind = 'own position redemption'
    if holder != 'U':
        kind = 'same-account settlement'
        projections.extend(Projection(w['i'], d, ('R'+str(ledger),), holder) for d in ('debit','redeemable debit'))
    register(model,w,kind,holder,recipient,[asset],ledger,[pay['i']],w['i'],
             both(path(w['c']),path(payout_conditions(model,pay)),success),projections,dict(debit=w['at'],payout=pay['at']))


def refund_allocation(model, cost):
    """Any additional monetary credit needs its own allocation of the payer's funds."""
    stores = matching_stores(model)
    arithmetic = AccountArithmetic(model.references)
    for w in model.writes:
        if not model.keys(w) or w['op'] in ('delete','subtract') or w['slot']['type'].endswith('=> bool)'):
            continue
        rows = stores[w['f'],tuple(w['at'] or ())]
        if len(rows)!=1 or arithmetic.movement(model,w,rows[0],(),[w]).amount!=cost:
            return False
    return not any(e['k'] in MINT and (e.get('amount') or e.get('shares') or e.get('assets'))
                   for e in model.own)


def bind_refunds(model, stable_assets):
    refs = model.references
    terms = refs['terms']
    if not model.compiler_version.startswith('0.8.') or any(
            e['k'] in ('low_level_call','contract_creation') or (e.get('dispatch') in ('delegatecall','callcode'))
            for e in model.effects):
        return
    for pay in model.pulls:
        if model.val(pay.get('from'))!='S' or model.val(pay.get('to'))!='U' or in_loop(model,pay):
            continue
        asset = asset_role(model,pay)
        amount = observation(model,pay).get('quantity')
        operands = checked_operands(terms,amount,'-')
        if not operands:
            continue
        prepaid, cost = operands
        if not refund_allocation(model,cost):
            continue
        if asset == 'native':
            if terms[prepaid]!=['callValue'] or refs.get('explicitCallValue'):
                continue
            incoming, success = None, TRUE
        else:
            inputs = [p for p in model.pulls if p['i']<pay['i'] and model.val(p.get('from'))=='U'
                      and model.val(p.get('to'))=='S' and asset_role(model,p)==asset
                      and observation(model,p).get('quantity')==prepaid and not in_loop(model,p)]
            if len(inputs)!=1 or asset not in stable_assets or not stable_amount(terms,prepaid):
                continue
            incoming, = inputs
            success = both(path(incoming['c']),committed(model,incoming,pay))
        others = [e for e in model.pulls if e is not pay and asset_role(model,e)==asset and model.val(e.get('from'))=='S']
        if len(others)>1 or any(e['i']>=pay['i'] or in_loop(model,e) or observation(model,e).get('quantity')!=cost
                                for e in others):
            continue
        if asset!='native' and any(e['k']=='external_call' and observation(model,e).get('mutability') not in ('view','pure')
                                   for e in model.effects):
            continue
        if any(g['reason'] not in ('external_target_implementation_unbound','external_instance_identity_unverified')
               and not (g['reason']=='low_level_target_implementation_unbound' and any(
                   p['f']==g['frame'] and p['k']=='native_transfer_intent' and p.get('dispatch')=='transfer' for p in model.pulls))
               and not (asset=='native' and g['reason']=='loop_repetitions_unmodeled' and
                        not any(in_loop(model,p) for p in model.pulls))
               and not (g['reason']=='inline_assembly_not_fully_modeled' and any(
                   p['f']==g['frame'] and observation(model,p).get('checkedWrapper') for p in model.pulls))
               for g in refs.get('gaps',())):
            continue
        when = both(success, path(pay['c']), committed(model,pay,pay))
        projections = [Projection(pay['i'],'destination',(asset,'S'),'U')]
        register(model,pay,'prepayment refund','U','U',[asset],None,[incoming['i'] if incoming else None],
                 None,when,projections,dict(refund=pay['at'],prepaid_term=prepaid,cost_term=cost,refund_term=amount))


def bind_exchanges(models, complete, stable_slots):
    backing = paid_assets(models) if complete else {}
    stable_assets = {'R'+str(k) for k in stable_slots}
    backing = {k:v for k,v in backing.items() if v <= stable_assets | {'native'}}
    for model in models:
        if not model.references.get('terms') or model.references.get('opaqueStorage'):
            continue
        bind_claims(model,backing)
        bind_refunds(model,stable_assets)

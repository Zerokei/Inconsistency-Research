"""Bind actual payment quantities to the account increment they finance."""
from ..static_facts import local_frame
from .account_arithmetic import AccountArithmetic
from .asset_account import current_read, fungible
from .field_use import matching_stores
from .terms import MINT, FALSE, TRUE, both, path
from .exchange import Projection, register
from .exchange_payment import asset_role, balance_delta, committed, observation, stable_amount
from .payment_result import success_at
from .quota import location


def entry_mutexes(model):
    """Recognize a bool latch tested before the first observable mutation or call."""
    effects = [e for e in model.effects if 'slot' in e or e['k'] in
               ('external_call','low_level_call','contract_creation','native_transfer_intent')]
    if model.references.get('opaqueStorage') or any(g['reason'] not in (
            'external_target_implementation_unbound','external_instance_identity_unverified')
            for g in model.references.get('gaps', ())):
        return set()
    if not effects:
        return None
    lock = effects[0]
    if (lock.get('caught') or lock.get('conditional') or lock.get('slot', {}).get('type') != 'bool' or lock['slot']['seg'] or lock['op'] != 'set'
            or model.val(lock.get('value')) != 'true' or not local_frame(model,lock['f'])):
        return set()
    slot = lock['slot']['id']
    terms = model.references['terms']
    for g in lock['c']:
        ref = model.references['tests'].get(str(g))
        if not ref:
            continue
        node = terms[ref]
        holds = model.ir['conds'][g]['yes']
        if node[0] == 'not':
            node, holds = terms[node[1]], not holds
        if (node == ['state',slot] and not holds and
                all(g in e['c'] for e in effects)):
            return {slot}
    return set()


def atomic_postpayment(model, credit, payment, mutexes):
    if (not mutexes or payment.get('conditional') or payment.get('caught') or
            not set(payment['c']).issubset((*credit['c'], *model.root_end)) or
            success_at(model, payment, credit) == FALSE):
        return False
    # The pull itself calls out. All externally reachable mutating entries must
    # reject reentry while this latch is held, including cross-function callbacks.
    first = next(w for w in model.writes if w['slot']['id'] in mutexes)
    if not first['i'] < credit['i'] < payment['i']:
        return False
    for e in model.effects:
        if not first['i'] < e['i'] <= payment['i']:
            continue
        if e.get('slot',{}).get('id') in mutexes:
            return False
        if e['f'] == payment['f']:
            continue
        if e['k'] in ('external_call','low_level_call','native_transfer_intent','contract_creation') or not local_frame(model,e['f']):
            return False
    return True


def protocol_rate(terms, ref):
    if not ref:
        return False
    node = terms[ref]
    if node[0] in ('num', 'state'):
        return True
    return node[0] == 'balance' and terms[node[1]][0] == 'state' and terms[node[2]] == ['self']


def financed(terms, result, inputs):
    """Identify all principal legs consumed in a zero-preserving conversion."""
    if not result:
        return set()
    if result in inputs:
        return {result}
    node = terms[result]
    if node[0] == 'choice':
        arms = [financed(terms, ref, inputs) for ref, _ in node[1]]
        return arms[0] if arms and all(a == arms[0] for a in arms) else set()
    if node[0] in ('floor','ceil') and all(protocol_rate(terms, ref) for ref in node[2:4]):
        return financed(terms, node[1], inputs)
    if node[0] != 'op' or node[2] != 'uint256':
        return set()
    left, right = node[3:5]
    if node[1] == '+':
        a, b = financed(terms, left, inputs), financed(terms, right, inputs)
        return a | b if a and b and a.isdisjoint(b) else set()
    if node[1] == '*' and protocol_rate(terms, left):
        left, right = right, left
    if node[1] in ('*','/') and protocol_rate(terms, right):
        return financed(terms, left, inputs)
    return set()


def positive(model, ref, effect):
    terms = model.references['terms']
    arithmetic = AccountArithmetic(model.references)
    for guard in (*effect['c'], *model.root_end):
        term = model.references['tests'].get(str(guard))
        if term:
            for op,a,b in arithmetic.comparisons(model,guard,term):
                if (a == ref and terms[b] == ['num','0'] and op in ('!=','>') or
                        b == ref and terms[a] == ['num','0'] and op in ('!=','<')):
                    return True
    return False


def bind_payments(model, mutexes=(), fixed_assets=()):
    refs = model.references
    terms = refs.get('terms', [])
    if not terms or model.ir['limits']['truncated'] or model.root_end is None or refs.get('opaqueStorage'):
        return
    if any('loop' in c['k'] for c in model.ir['conds'][1:]):
        return
    allowed_frames = {e['f'] for e in model.pulls if observation(model,e).get('checkedWrapper')}
    allowed_frames.update(f for e in model.pulls for f in observation(model,e).get('checkedBytes', ()))
    allowed_frames.update(n[-1] for n in terms if n and n[0] in ('floor','ceil','balance'))
    if any(g['reason'] not in ('external_target_implementation_unbound','external_instance_identity_unverified')
           and not (g['reason'] in ('inline_assembly_not_fully_modeled','low_level_target_implementation_unbound') and g['frame'] in allowed_frames)
           for g in refs.get('gaps', ())):
        return
    stores = matching_stores(model)
    arithmetic = AccountArithmetic(refs)
    credits = []
    for w in model.writes:
        if not model.keys(w) or not local_frame(model,w['f']):
            continue
        settlement = model.operations.settlements.get(w['i'], {})
        earned = (settlement.get('role') == 'accrual' and settlement.get('position_use') and
                  w['i'] in model.economic_writes)
        checkpoint = settlement.get('role') == 'checkpoint' and settlement.get('offset_proof')
        if checkpoint and model.proposals:
            checkpoint = model.proposals.writes.get(w['i'], {}).get('outcome') == 'rejected'
        if earned or checkpoint:
            # This effect consumes a separate previously accrued entitlement or
            # commits its checkpoint. The new deposit cannot finance it again.
            continue
        records = stores[w['f'],tuple(w['at'] or ())]
        if len(records) != 1:
            return
        store, = records
        move = arithmetic.movement(model,w,store,(),[w])
        if move.sign == '-' or w['op'] == 'delete':
            continue
        if move.sign != '+' or not move.amount or not current_read(refs,store):
            return
        credits.append((w,move.amount))

    # Disjoint inputs can fund distinct credits. Two claims on the same payment
    # need an allocation proof. A local issuance derived from a write is its projection.
    match_sets = []
    for credit, amount in credits:
        holder = model.principal(credit)
        if holder not in {'U', *(v[0] for v in model.inputs.values())}:
            continue
        projections = [Projection(credit['i'], 'ledger credit', ('R'+str(credit['slot']['id']),), holder)]
        for e in model.own:
            if e['k'] not in MINT:
                continue
            receiver = model.val(e.get('receiver') or e.get('share_receiver'))
            if e.get('creditEffect') == credit['i'] and receiver == holder and e['f'] == credit['f']:
                projections.append(Projection(e['i'], 'issuance', (model.val(e['asset']),), holder))
            elif e['k'] != 'issuance' and receiver != 'S':
                return

        legs = []
        accounts = [role for typ,role in model.keys(credit) if typ.startswith(('address','contract '))]
        if len(accounts)==1 and ['callValue'] in terms and not refs.get('explicitCallValue') and not any(
                e['k'] in ('native_transfer_intent','low_level_call','contract_creation') for e in model.effects):
            legs.append((terms.index(['callValue']),None,TRUE,'native'))
        for p in model.pulls:
            obs = observation(model,p)
            q = obs.get('quantity')
            asset = asset_role(model,p)
            if (not q or not (fungible(p,obs) or obs.get('checkedWrapper')) or
                    model.val(p['from']) != 'U' or model.val(p.get('to')) != 'S' or
                    len(accounts)==1 and model.actor(asset) or
                    len(accounts)>1 and accounts != [holder, asset] or
                    any(model.val(o.get('from'))=='S' and asset_role(model,o)==asset for o in model.pulls)):
                continue
            when = committed(model,p,credit)
            if when == FALSE:
                continue
            if p['i'] > credit['i']:
                token = model.values[p.get('asset') or p['target']]
                if (q != amount or not stable_amount(terms,q) or not obs.get('booleanReturn') or
                        len(accounts)==1 and token.get('d') not in fixed_assets or
                        not atomic_postpayment(model,credit,p,mutexes)):
                    continue
            legs.append((q,p['i'],both(path(p['c']),when),asset))
        paid = {q for q, *_ in legs if stable_amount(terms,q)}
        used = financed(terms, amount, paid)
        if not used:
            for q, i, _, _ in legs:
                # Exact same computed return, measured net receipt, or an explicit
                # successful comparison to a stable principal.
                if i is not None and balance_delta(model, amount, model.effects_by_id[i], True):
                    used.add(q)
                elif stable_amount(terms,q) and any(
                        op=='==' and {a,b}=={q,amount} for k in credit['c'] if (t:=refs['tests'].get(str(k)))
                        for op,a,b in arithmetic.comparisons(model,k,t)):
                    used.add(q)
                elif (stable_amount(terms,amount) and financed(terms,q,{amount})
                      and positive(model,q,credit)):
                    used.add(q)
        chosen = [leg for leg in legs if leg[0] in used]
        if chosen and len({q for q,*_ in chosen}) == len(chosen):
            match_sets.append((credit,amount,holder,projections,chosen))
    # Unknown allocation to a further local credit is not independent.
    if len(match_sets) != len(credits):
        return
    for credit,amount,holder,projections,legs in match_sets:
        ids = [i for _,i,_,_ in legs]
        if any(set(ids).intersection(i for _,i,_,_ in other) for w,_,_,_,other in match_sets if w is not credit):
            continue
        if len(legs)>1 and len({asset for *_,asset in legs}) != len(legs):
            continue
        when = both(path(credit['c']), *(cond for _,_,cond,_ in legs))
        net = len(legs)==1 and ids[0] is not None and balance_delta(model,amount,model.effects_by_id[ids[0]],True)
        evidence = dict(net_receipt=bool(net),credit=credit['at'], ledger=credit['slot']['id'], holder=holder, payer='U',
                        recipient='S', credit_term=amount, principal_terms=[q for q,*_ in legs],
                        payment_sites=[model.effects_by_id[i]['at'] if i is not None else model.frames[1]['def'] for i in ids])
        register(model, credit, 'principal exchange','U',holder,[asset for *_,asset in legs],credit['slot']['id'],
                 ids,None,when,projections,evidence)


def bind_pool_payments(model, stable_slots):
    """Use the AST-verified pool/slot binding with the same per-projection interface."""
    groups = {}
    for effect_id, bindings in model.payee_edges.items():
        e = model.effects_by_id[effect_id]
        credit_id = e.get('creditEffect', effect_id)
        if 'slot' in e:
            holder, resource, kind = model.principal(e), 'R'+str(e['slot']['id']), 'ledger credit'
        else:
            holder = model.val(e.get('receiver') or e.get('share_receiver'))
            resource, kind = model.val(e.get('vault') or e.get('asset')), 'issuance'
        if holder != 'U':
            continue
        for ids, guards in bindings:
            key = credit_id, ids, guards
            groups.setdefault(key, []).append(Projection(effect_id,kind,(resource,),holder))
    for (credit_id,ids,guards), projections in groups.items():
        anchor = model.effects_by_id[credit_id]
        payments = [model.effects_by_id[i] for i in ids]
        terms = model.references.get('terms', ())
        if not terms or any(location(terms,observation(model,p).get('to'))[0] not in stable_slots for p in payments):
            continue
        when = both(path(guards), *(committed(model,p,anchor) for p in payments))
        register(model,anchor,'principal exchange','U','U',[asset_role(model,p) for p in payments],
                 anchor.get('slot',{}).get('id'),ids,None,when,projections,
                 dict(payment_sites=[p['at'] for p in payments],credit=anchor['at'],
                      recipients=[model.val(p['to']) for p in payments],allocation='bound pool'))

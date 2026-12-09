"""Bind actual payment quantities to the account increment they finance."""
from ..static_facts import local_frame
from .account_arithmetic import AccountArithmetic
from .asset_account import current_read, fungible
from .field_use import matching_stores
from .terms import MINT, path


def single_fraction(terms, value, source):
    """A fixed unit conversion preserves provenance and maps zero principal to zero credit."""
    if not value or not source:
        return False
    while value != source:
        node = terms[value]
        if node[0] != 'op' or node[1] not in ('*','/') or node[2] != 'uint256':
            return False
        left, right = node[3:5]
        if node[1] == '*' and terms[left][0] == 'num':
            left, right = right, left
        if terms[right][0] != 'num' or not int(terms[right][1]):
            return False
        value = left
    return True


def bind_payments(model):
    refs = model.references
    terms = refs.get('terms', [])
    if (not terms or model.ir['limits']['truncated'] or model.root_end is None or refs.get('opaqueStorage')
            or any('loop' in c['k'] for c in model.ir['conds'][1:])
            or any(g['reason'] not in ('external_target_implementation_unbound','external_instance_identity_unverified')
                   for g in refs.get('gaps', ()))):
        return
    stores = matching_stores(model)
    arithmetic = AccountArithmetic(refs)
    credits = []
    for w in model.writes:
        records = stores[w['f'],tuple(w['at'] or ())]
        if not model.keys(w):
            continue
        if len(records) != 1 or not local_frame(model,w['f']):
            return
        store, = records
        move = arithmetic.movement(model,w,store,(),[w])
        if move.sign == '-' or w['op']=='delete':
            continue
        if move.sign != '+' or not current_read(refs,store):
            return
        credits.append((w,move.amount))
    # Reuse needs a separate allocation proof. A derived issuance of this very write is one effect.
    if len(credits) != 1:
        return
    credit, amount = credits[0]
    if not amount:
        return
    covered = [credit]
    for e in model.effects:
        if e['k'] in MINT:
            if not (e['k']=='issuance' and e['at']==credit['at'] and e['f']==credit['f']):
                return
            covered.append(e)
    accounts = [role for typ,role in model.keys(credit) if typ.startswith(('address','contract '))]
    if not accounts:
        return
    candidates = []
    if len(accounts)==1 and ['callValue'] in terms and not refs.get('explicitCallValue') and not any(
            e['k'] in ('native_transfer_intent','low_level_call','contract_creation') for e in model.effects):
        candidates.append((terms.index(['callValue']),(),dict(asset='native',payer='U',recipient='S',payment=model.frames[1]['def'])))
    for p in model.pulls:
        obs = refs['effects'].get(str(p['i']),{})
        if (p['i'] < credit['i'] and fungible(p,obs) and model.val(p['from'])=='U' and model.val(p['to'])=='S'
                and local_frame(model,model.frames[p['f']]['p']) and obs.get('quantity')):
            asset = model.val(p.get('asset') or p.get('target'))
            if len(accounts)==1 and model.actor(asset):
                continue
            if len(accounts)>1 and (len(accounts)!=2 or accounts[1]!=asset or accounts[0]==asset):
                continue
            if any(model.val(other.get('from'))=='S' and model.val(other.get('asset') or other.get('target'))==asset
                   for other in model.pulls):
                continue
            candidates.append((obs['quantity'],p['c'],dict(asset=asset,payer='U',recipient='S',payment=p['at'],payment_id=p['i'])))
    for quantity, conditions, evidence in candidates:
        guards = list(conditions)
        if not single_fraction(terms,amount,quantity):
            # A dominated successful equality may bind the actual receipt to the credit operand.
            comparison = next((k for k in credit['c'] if (term:=refs['tests'].get(str(k)))
                               and any(op=='==' and {a,b}=={quantity,amount}
                                       for op,a,b in arithmetic.comparisons(model,k,term))),None)
            if comparison is None:
                continue
            guards.append(comparison)
        for e in covered:
            proof = dict(evidence,credit=credit['at'],ledger=credit['slot']['id'],holder=model.principal(credit),
                         principal_term=quantity,credit_term=amount,guards=guards)
            model.principal_payments.setdefault(e['i'],[]).append((path(guards),proof))

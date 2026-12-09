"""Pair a funded account ledger with a later payout in the same compiled host."""
from collections import defaultdict
from dataclasses import dataclass

from .account_arithmetic import AccountArithmetic
from .immutable import local_frame


@dataclass
class Payment:
    effect: dict
    asset: int
    payer: tuple
    recipient: tuple
    amount: int


@dataclass
class Change:
    effect: dict
    ledger: int
    owner: tuple
    amount: int
    sign: str
    bounded: bool


def view(model):
    arithmetic = AccountArithmetic(model.references)
    terms = arithmetic.terms
    observations = model.references.get('effects', {})
    stores = defaultdict(list)
    for store in model.references.get('stores', ()):
        stores[store['f'], tuple(store['at'])].append(store)
    writes = defaultdict(list)
    for effect in model.writes:
        writes[effect['slot']['id']].append(effect)
    payments, changes = [], []
    for effect in model.own:
        if effect['k']=='asset_transfer_intent':
            obs = observations.get(str(effect['i']), {})
            if not obs.get('booleanReturn') or model.frames[effect['f']]['n'] not in (
                    'transferFrom(address,address,uint256)', 'transfer(address,uint256)'):
                continue
            ids = [obs.get(k) for k in ('asset','from','to','quantity')]
            if not all(ids) or not local_frame(model, model.frames[effect['f']]['p']):
                continue
            asset, payer, recipient, amount = (terms[i] for i in ids)
            if asset[0]=='state' and amount[0] in ('arg','index') and model.frames[effect['f']]['k']=='external':
                payments.append(Payment(effect,asset[1],tuple(payer),tuple(recipient),ids[-1]))
        elif 'slot' in effect and local_frame(model,effect['f']):
            slot = effect['slot']['id']
            hits = stores[effect['f'],tuple(effect['at'] or ())]
            if len(hits)!=1 or effect['slot']['type']!='mapping(address => uint256)':
                continue
            store = hits[0]
            cell = terms[store['ref']]
            if cell[0]!='index' or terms[cell[1]]!=['state',slot]:
                continue
            owner = tuple(terms[cell[2]])
            if owner[0] not in ('caller','arg'):
                continue
            if store['syntax']=='delete' or (store['syntax']=='=' and store['value'] and terms[store['value']]==['num','0']):
                changes.append(Change(effect,slot,owner,store['ref'],'-',True))
                continue
            move = arithmetic.movement(model,effect,store,(cell[2],),writes[slot])
            if move.sign and (store['syntax']=='=' or not move.bounded or store['unchecked'] or
                              not model.compiler_version.startswith('0.8.')):
                reads = [r['seq'] for r in model.references['reads']
                         if r['ref']==store['ref'] and r['seq']<store['seq']]
                if reads and any(min(reads)<observations.get(str(x['i']),{}).get('seq',0)<store['seq']
                                 for x in model.effects if x['k'] in
                                 ('external_call','asset_transfer_intent','low_level_call','contract_creation','native_transfer_intent')):
                    continue
            if move.sign and move.amount:
                changes.append(Change(effect,slot,owner,move.amount,move.sign,move.bounded))
    return payments,changes


def contains_guards(first, second, model):
    return set(first['c']).issubset(set(second['c']).union(model.root_end))


def checked_receipt(model, payment, credit):
    from .payment_result import success_guards
    return next(iter(success_guards(model, payment, credit)), None)


def uninterrupted(model, first, last, ledger):
    if first['i']>=last['i']:
        return False
    for effect in model.effects:
        if first['i']<effect['i']<last['i'] and (
                effect.get('slot',{}).get('id')==ledger or
                effect['k'] in ('external_call','low_level_call','contract_creation','native_transfer_intent','asset_transfer_intent')):
            return False
    return True


def stable_quantity(model, debit, payment):
    ref = model.references
    term = ref['terms'][payment.amount]
    if term[0]=='arg':
        return True
    if (term[0]!='index' or ref['terms'][term[1]]!=['state',debit.ledger] or
            tuple(ref['terms'][term[2]])!=debit.owner):
        return False
    start = ref['effects'][str(debit.effect['i'])]['seq']
    end = ref['effects'][str(payment.effect['i'])]['seq']
    reads = [r['seq'] for r in ref['reads'] if r['ref']==payment.amount and r['seq']<end]
    if not reads or max(reads)>=start:
        return False
    for e in model.effects:
        if e['i']==debit.effect['i'] or e['i']>=payment.effect['i']:
            continue
        if (e.get('slot',{}).get('id')==debit.ledger or e['k'] in
                ('external_call','asset_transfer_intent','native_transfer_intent','low_level_call','contract_creation')):
            seq = ref['effects'].get(str(e['i']),{}).get('seq')
            if seq is None or min(reads)<seq<end:
                return False
    return True


def local_payouts(models):
    """Recover slot/asset pairs and consume each debit at most once per path."""
    # External ERC20 interface calls have defined nominal transfer semantics.
    # Unknown storage mutation, loops or internal dispatch invalidate a host summary.
    if any(not m.references.get('terms') or m.ir['limits']['truncated'] or m.root_end is None or
           set(m.ir['unknown'])-{'external_target_implementation_unbound'} or
           any(f['k']=='low_level' for f in m.frames[1:]) for m in models):
        return
    views = {m:view(m) for m in models}
    written = {w['slot']['id'] for m in models for w in m.writes}
    domains = defaultdict(list)
    invalid = set()
    for m,(payments,changes) in views.items():
        funding = [p for p in payments if p.recipient==('self',) and p.asset not in written]
        positive = {c.effect['i']:c for c in changes if c.sign=='+'}
        decreases = {c.effect['i'] for c in changes if c.sign=='-' and c.bounded}
        for w in m.writes:
            slot = w['slot']['id']
            if w['i'] in decreases:
                continue
            c = positive.get(w['i'])
            if not c:
                invalid.add(slot)
                continue
            pairs = [(p,checked_receipt(m,p.effect,w)) for p in funding if p.payer==('caller',) and
                     p.amount==c.amount and m.references['terms'][p.amount][0]=='arg' and contains_guards(p.effect,w,m) and uninterrupted(m,p.effect,w,slot)]
            if len(pairs)!=1 or pairs[0][1] is None:
                invalid.add(slot)
                continue
            receipt, guard = pairs[0]
            # One payment cannot establish independently redeemable claims in two ledgers.
            if sum(x.sign=='+' and x.amount==receipt.amount for x in changes)!=1:
                invalid.add(slot)
                continue
            domains[slot].append((receipt.asset,dict(entry=m.entry,receipt=receipt.effect['at'],
                success=m.ir['conds'][guard]['at'],credit=w['at'])))
    backing = {slot:(rows[0][0],[proof for _,proof in rows]) for slot,rows in domains.items()
               if slot not in invalid and len({asset for asset,_ in rows})==1}
    for m,(payments,changes) in views.items():
        outgoing = [p for p in payments if p.payer==('self',)]
        for payment in outgoing:
            matches = [c for c in changes if c.sign=='-' and c.bounded and c.ledger in backing
                       and backing[c.ledger][0]==payment.asset and c.amount==payment.amount
                       and uninterrupted(m,c.effect,payment.effect,c.ledger) and stable_quantity(m,c,payment)]
            if len(matches)!=1:
                continue
            debit, = matches
            # Count all outflows, including another quantity or an opaque recipient.
            # Separate effects can share the same input amount or debit.
            if sum(e['k']=='asset_transfer_intent' and m.val(e.get('from'))=='S'
                   for e in m.own)!=1:
                continue
            role = 'U' if debit.owner==('caller',) else m.inputs.get(debit.owner[1],(None,))[0]
            if role:
                yield m,payment.effect['i'],dict(holder=role,guards=debit.effect['c'],
                    ledger=debit.ledger,asset=payment.asset,origin=backing[debit.ledger][1],
                    debit=debit.effect['at'],payout=payment.effect['at'])


def bind(models):
    for model,effect,proof in local_payouts(models):
        model.claim_payouts[effect]=proof

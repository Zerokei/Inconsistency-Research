"""Identify an offset reset from the account calculation that precedes it."""
from functools import lru_cache

from .static_facts import local_frame


def cell(terms, ref):
    """Return declaration and all ordered keys, following typed storage aliases."""
    keys = []
    field = None
    while ref:
        node = terms[ref]
        if node[0] == 'field':
            field = field or node[2]
        elif node[0] == 'index':
            keys.append(node[2])
        elif node[0] == 'state':
            return field or node[1], tuple(reversed(keys))
        else:
            break
        ref = node[1]
    return None, ()


class Unsupported(Exception):
    pass


ZERO = ('num', '0')


def arithmetic(op, left, right):
    if op == '-':
        if left == right:
            return ZERO
        if left[0] == '+' and right in left[1:]:
            return left[2] if left[1] == right else left[1]
    if op == '+' and ZERO in (left, right):
        return right if left == ZERO else left
    if (op == '*' and ZERO in (left, right)) or (op == '/' and left == ZERO):
        return ZERO  # Only normal Solidity returns reach the write.
    return op, left, right


def footprint(obs, model, ref):
    """All storage reads, including branches and their predicates, for a pure expression."""
    terms = obs['terms']
    seen, cells, work = set(), set(), [ref]
    while work:
        i = work.pop()
        if i in seen:
            continue
        seen.add(i)
        node = terms[i]
        if not node or len(seen) > 192:
            raise Unsupported
        tag = node[0]
        if tag in ('state', 'index', 'field'):
            if not cell(terms, i)[0]:
                raise Unsupported
            cells.add(i)
        elif tag == 'op' and len(node) == 6 and not node[5]:
            work.extend(node[3:5])
        elif tag == 'choice':
            _, _, guard = alternatives(obs, model, node)
            work.extend([guard, *(arm for arm, _ in node[1])])
        elif tag not in ('num', 'block'):
            raise Unsupported
    return cells


def alternatives(obs, model, node):
    arms = node[1]
    if len(arms) != 2:
        raise Unsupported
    (a, x), (b, y) = arms
    common = set(x) & set(y)
    x, y = set(x)-common, set(y)-common
    if len(x) != 1 or len(y) != 1:
        raise Unsupported
    x, y = x.pop(), y.pop()
    conds, tests = model.ir['conds'], obs['tests']
    ref = tests.get(str(x))
    if not ref or ref != tests.get(str(y)) or conds[x]['yes'] == conds[y]['yes']:
        raise Unsupported
    return (a,b,ref) if conds[x]['yes'] else (b,a,ref)


def expression(obs, model, substitutions):
    @lru_cache(None)
    def reduce(ref):
        if ref in substitutions:
            return substitutions[ref]
        node = obs['terms'][ref]
        if not node:
            raise Unsupported
        if node[0] == 'op':
            return arithmetic(node[1], reduce(node[3]), reduce(node[4]))
        if node[0] == 'choice':
            a,b,test = alternatives(obs, model, node)
            left,right = reduce(a),reduce(b)
            return left if left == right else ('if',reduce(test),left,right)
        if node[0] in ('num','block'):
            return tuple(node)
        return ('read',ref)
    return reduce


def negative_offset(obs, ref, cursor):
    """The old offset must occur subtractively in the actual posted value."""
    terms = obs['terms']
    while ref:
        node = terms[ref]
        if not node or node[0] != 'op' or not node[2].startswith('uint') or node[5]:
            return False
        op,left,right = node[1],node[3],node[4]
        if op == '-':
            return right == cursor
        if op == '/':
            ref = left
        elif op in ('+','*'):
            return negative_offset(obs,left,cursor) or negative_offset(obs,right,cursor)
        else:
            return False
    return False


def guard_literals(obs, model, guards):
    """Decompose only the conjuncts guaranteed by a branch."""
    result = set()
    def add(ref, yes):
        if not ref or (ref,yes) in result:
            return
        result.add((ref,yes))
        node = obs['terms'][ref]
        if node[0] == 'not':
            add(node[1],not yes)
        if node[:2] == ['op','&&' if yes else '||']:
            add(node[3],yes)
            add(node[4],yes)
    for guard in guards:
        add(obs['tests'].get(str(guard)),model.ir['conds'][guard]['yes'])
    return result


def covered(obs, model, credit, reset, stores, hazards):
    """Every guard on the posting is implied, or has an exact zero-clamp sibling."""
    out = []
    for guard in set(credit['c']) - set(reset['c']):
        test = obs['tests'].get(str(guard))
        if not test:
            return None
        yes = model.ir['conds'][guard]['yes']
        node = obs['terms'][test]
        order = obs['guardOrder'][str(guard)]
        available = []
        for g in reset['c']:
            t = obs['guardOrder'][str(g)]
            if t <= order and not any(t < seq < order for seq in hazards):
                available.append(g)
        facts = guard_literals(obs,model,available)
        if (test,yes) in facts:
            continue
        if not yes and node[:2] == ['op','=='] and obs['terms'][node[4]] == list(ZERO):
            if any(truth and obs['terms'][term][:5] == ['op','>',node[2],node[3],node[4]] for term,truth in facts):
                continue
        val = obs['terms'][credit['value']]
        if yes or node[:2] != ['op','<'] or val[:2] != ['op','-'] or node[3:5] != val[3:5]:
            return None
        base = set(credit['c']) - {guard}
        for s in stores:
            extra = set(s['c'])-base
            if (s['ref'] == credit['ref'] and s['syntax']=='=' and obs['terms'][s['value']]==list(ZERO)
                    and s['f']==credit['f'] and s['seq']<reset['seq'] and len(extra)==1 and base <= set(s['c'])):
                other, = extra
                if obs['tests'].get(str(other))==test and model.ir['conds'][other]['yes']:
                    out.append(s)
                    break
        else:
            return None
    return out


def stable_key(terms, ref):
    node = terms[ref]
    return node and (node[0] in ('caller','arg','addressResult','num') or
                     node[0]=='index' and terms[node[1]][0]=='arg' and stable_key(terms,node[2]))


def observation_start(store, aliases):
    # Follow numeric local initializers backwards. A formal without a local
    # origin extends the interval to entry. Reassignments only widen the bound.
    start = store['start']
    for read,source in reversed(aliases):
        if start <= read < store['seq']:
            start = min(start,source)
    return start


def offset_role(model, credit, reset):
    obs, terms = model.references, model.references['terms']
    slot, keys = cell(terms,reset['ref'])
    posted, account = cell(terms,credit['ref'])
    if not keys or not all(stable_key(terms,k) for k in keys) or account != keys or posted == slot:
        return
    amount = credit['operand'] if credit['syntax']=='+=' else credit['value']
    if not amount or not negative_offset(obs,amount,reset['ref']):
        return
    deps = footprint(obs,model,amount)
    basis = footprint(obs,model,reset['value'])
    if (not basis or reset['ref'] in basis or credit['ref'] in basis
            or any(k and k!=keys for ref in deps|basis for _,k in [cell(terms,ref)])):
        return
    return slot,keys,posted,amount,deps,basis


def restores_posted_balance(model, credit, reset, amount, substitutions):
    obs = model.references
    head = expression(obs,model,substitutions)(reset['value'])
    calculate = expression(obs,model,{**substitutions,reset['ref']:head})
    old_balance = ('read',credit['ref'])
    result = calculate(amount)
    if credit['syntax']=='+=':
        result = arithmetic('+',old_balance,result)
    return result == old_balance


def certificate(model, credit, reset, stores, effects, cursor_uses, role):
    obs, terms = model.references, model.references['terms']
    slot,keys,posted,amount,deps,basis = role
    # Evaluate the old formula with the newly installed baseline. Nothing
    # except the original posted balance may survive on this substitution.
    hazards = [seq for seq,_ in effects] + [g['after'] for g in obs['gaps']]
    paired = covered(obs,model,credit,reset,stores,hazards)
    if paired is None:
        return
    reads = obs['reads'] + obs.get('scalarReads',[])
    aliases = obs.get('numericAliases',[])
    credit_start = observation_start(credit,aliases)
    reset_start = observation_start(reset,aliases)
    times = []
    for ref in deps:
        matches = [r['seq'] for r in reads if r['ref']==ref and r['seq']<credit['seq']]
        direct = [t for t in matches if t>=credit_start]
        if not matches:
            return
        times.append(min(direct or matches))
    # A computed basis may come from a local snapshot. Its backing storage
    # must still be current at the reset. Direct reads are inside this RHS.
    for ref in basis:
        matches = [r['seq'] for r in reads if r['ref']==ref and r['seq']<reset['seq']]
        if not matches:
            return
        observed = [t for t in matches if t>=reset_start]
        first = min(observed or matches)
        if first < reset['start']:
            if any(first<t<reset['seq'] for t in hazards):
                return
    begin = min(times)
    bound = {(s['f'],tuple(s['at'])) for s in [credit,*paired]}
    if any(begin <= g['after'] < reset['seq'] for g in obs['gaps']):
        return
    for seq,e in effects:
        if not begin < seq < reset['seq'] or e['k']=='event':
            continue
        if (e['f'],tuple(e['at'])) in bound:
            if sum(s['f']==e['f'] and s['at']==e['at'] for s in stores)!=1:
                return
            continue
        if seq < credit['seq'] or not e.get('slot') or e.get('caught') or e.get('conditional'):
            return
        updates = [s for s in stores if s['f']==e['f'] and s['at']==e['at']]
        if len(updates)!=1 or updates[0]['ref'] not in basis or cell(terms,updates[0]['ref'])[1]!=keys:
            return
    substitutions = {}
    for s in obs.get('scalarStores',[]):
        if (s['seq'] < begin and s['op']=='=' and terms[s['value']] and terms[s['value']][0]=='block'
                and set(s['c'])<=set(credit['c'])
                and not any(s['seq'] < t < reset['seq'] and (e['at']!=s['at'] or e['f']!=s['f']) and
                            (not e.get('slot') or e['slot']['id']==terms[s['ref']][1]) for t,e in effects)
                and not any(s['seq']<g['after']<reset['seq'] for g in obs['gaps'])):
            substitutions[s['ref']]=tuple(terms[s['value']])
    if not restores_posted_balance(model,credit,reset,amount,substitutions):
        return
    return dict(role='checkpoint',rule='same-account claim offset',cursor=slot,
                amount_field=posted,keys=list(keys),credit=credit['at'],checkpoint=reset['at'],
                clamp=[s['at'] for s in paired],offset_reads=cursor_uses)


def bind_claim_offsets(model, offsets):
    obs = model.references
    if not offsets or not obs.get('stores') or model.root_end is None or model.ir['limits']['truncated']:
        return
    stores = obs['stores']
    index = {}
    for s in stores:
        index.setdefault((s['f'],tuple(s['at'])),[]).append(s)
    order = obs.get('effectOrder',[])
    if any(e['i']>=len(order) or order[e['i']] is None for e in model.effects):
        return
    effects = [(order[e['i']],e) for e in model.effects if e['k']!='event' and order[e['i']]]
    candidates = []
    for write in model.writes:
        matched = index.get((write['f'],tuple(write['at'])),[])
        if len(matched)!=1 or not local_frame(model,write['f']):
            continue
        s, = matched
        if not s.get('start') or not s['value'] or s['syntax'] not in ('=','+='):
            continue
        slot,_ = cell(obs['terms'],s['ref'])
        uses = offsets.get(str(slot))
        if uses and s['syntax']=='=' and any(t.startswith(('address','contract ')) for t,_ in write['slot']['seg']):
            for post,prior in reversed(candidates):
                try:
                    role = offset_role(model,prior,s)
                    if not role:
                        continue
                    reads = obs['reads'] + obs.get('scalarReads',[])
                    direct = {r['ref'] for r in reads if s['start']<=r['seq']<s['seq']}
                    if (all(obs['terms'][key]==['caller'] for key in role[1])
                            and role[5]<=direct
                            and not any(s['start']<seq<s['seq'] for seq,_ in effects)
                            and not any(s['start']<=gap['after']<s['seq'] for gap in obs['gaps'])
                            and restores_posted_balance(model,prior,s,role[3],{})):
                        # Classifies the RHS as a baseline for this account formula.
                        # Path coverage and settlement authorization require additional evidence below.
                        model.operations.offset_resets[write['i']] = dict(cursor=slot,keys=list(role[1]),
                            posted_field=role[2],formula=prior['at'],reset=s['at'],negative_reads=uses)
                    witness = certificate(model,prior,s,stores,effects,uses,role)
                except (Unsupported, RecursionError):
                    continue
                if witness:
                    # Preserve independent evidence of the position behind a posted credit.
                    model.operations.claim_posts.add(post['i'])
                    existing = model.operations.settlements.get(write['i'])
                    if existing:
                        existing['offset_proof'] = witness
                    else:
                        model.operations.settlements[write['i']] = witness
                    break
        candidates.append((write,s))

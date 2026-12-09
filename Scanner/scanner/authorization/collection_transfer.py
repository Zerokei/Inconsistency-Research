"""Bind an authenticated item transfer to its two unit-balance updates."""
from collections import defaultdict

from .graph import Graph
from .immutable import local_frame
from .rule import classify
from .terms import path


def keys(terms, ref, view):
    for field in reversed(view['fields']):
        node = terms[ref]
        if not node or node[0] != 'field' or node[2] != field:
            return ()
        ref = node[1]
    indexes = []
    while ref and terms[ref][0] == 'index':
        _, ref, index = terms[ref]
        indexes.append(index)
    return tuple(reversed(indexes)) if ref and terms[ref] == ['state', view['slot']] else ()


def entails(terms, ref, positive, accepts):
    """Prove a property on every arm on which the tested expression succeeds."""
    if not ref:
        return False
    node = terms[ref]
    if node[0] == 'not':
        return entails(terms, node[1], not positive, accepts)
    if node[0] == 'op' and node[1] in ('||', '&&'):
        parts = (entails(terms, child, positive, accepts) for child in node[3:5])
        return any(parts) if (node[1] == '&&') == positive else all(parts)
    return accepts(node, positive, ref)


def equality(node, positive):
    if node[0] == 'op' and (node[1], positive) in (('==', True), ('!=', False)):
        return frozenset(node[3:5])
    return frozenset()


def same_transition(model, guards, effect, account, terms):
    """A conditional balance leg must execute on the owner-write path for every nonzero account."""
    if set(effect['c']) == guards:
        return True
    refs = model.references['tests']
    nonzero = next((g for g in effect['c'] if (r := refs.get(str(g))) and
                    terms[r][:2] in (['op','!='], ['op','==']) and
                    (terms[r][1]=='!=') == model.ir['conds'][g]['yes'] and
                    account in terms[r][3:5] and any(terms[i]==['num','0'] for i in terms[r][3:5])), None)
    # On this account's live branch both directions must hold. An unrelated
    # optional write cannot be justified by an unconditional ownership change.
    if nonzero is None:
        return False
    graph = Graph(model, effect, [], 'U')
    a, b = graph.predicate(path(guards | {nonzero})), graph.predicate(path(effect['c']))
    for left, right in ((a,b),(b,a)):
        graph.path = [left,graph.intern(('negated route',right),['not',right])]
        if classify(graph.export())['feasible']:
            return False
    return True


def certificate(model, views, owner, debit, credit, terms, managed):
    ownership, store, item = owner
    take, _, source = debit
    give, _, dest = credit
    if source == dest or store['value'] != dest:
        return
    guards = set(ownership['c'])
    cells = model.references
    owner_ref = store['ref']
    caller = next((i for i, t in enumerate(terms) if t == ['caller']), None)
    if not caller:
        return

    operators = set()
    def authorized(node, positive, ref):
        if positive and keys(terms, ref, views['operators']) == (owner_ref, caller):
            return True
        pair = equality(node, positive)
        if caller not in pair:
            return False
        for other in pair - {caller}:
            if other == owner_ref or keys(terms, other, views['approved']) == (item,):
                return True
            if terms[other][0]=='state' and terms[other][1] in managed:
                operators.add(terms[other][1])
                return True
        return False

    def matches_owner(node, positive, ref):
        return equality(node, positive) == frozenset((source, owner_ref))

    first_write = min(take['i'], give['i'], ownership['i'])
    sequence = cells['effects'][str(first_write)]['seq']
    def caller_is_zero(node, positive, ref):
        pair = equality(node, positive)
        return caller in pair and any(terms[r]==['num','0'] for r in pair - {caller})

    def required(test):
        def observed(g, predicate):
            c = model.ir['conds'][g]
            ref = cells['tests'].get(str(g))
            return (local_frame(model,c['f']) and ref and cells['guardOrder'][str(g)] < sequence
                    and entails(terms,ref,c['yes'] is True,predicate))

        def success(g, leaves, excluded):
            c = model.ir['conds'][g]
            if 'or' not in c:
                if observed(g,test):
                    leaves.add(g)
                    return True
                return False
            for arm in c['or']:
                zero = next((i for i in arm if observed(i,caller_is_zero)), None)
                if zero is not None:
                    excluded.add(zero)
                elif not any(success(i, leaves, excluded) for i in arm):
                    return False
            return bool(c['or'])

        for guard in sorted(guards):
            leaves, excluded = set(), set()
            if success(guard, leaves, excluded) and leaves:
                return guard, leaves, excluded
        return None, set(), set()

    check, leaves, zero_arms = required(authorized)
    binding = required(matches_owner)[0] if source != owner_ref else None
    if check is None or (source != owner_ref and binding is None):
        return
    if not all(same_transition(model,guards,e,account,terms) for e,account in ((take,source),(give,dest))):
        return
    protected = operators | {views[k]['slot'] for k in ('owner','operators','approved')}
    last = max(ownership['i'], take['i'], give['i'])
    end = cells['effects'][str(last)]['seq']
    gaps = cells.get('gaps', ())
    if ((model.ir['limits']['truncated'] and not gaps)
            or set(model.ir['unknown']) != {g['reason'] for g in gaps}
            or any(g.get('after',0) < end for g in gaps)):
        return
    for e in model.effects:
        if e['i'] > last:
            break
        if not local_frame(model,e['f']) or e['k'] in (
                'external_call','low_level_call','asset_transfer_intent','native_transfer_intent','contract_creation'):
            return
        slot = e.get('slot',{}).get('id')
        if slot not in protected or e is ownership:
            continue
        # A cleared per-item approval can only revoke a grant. Accept solely
        # the matching cell and a literal reset, never a replacement grantee.
        if slot != views['approved']['slot']:
            return
        matching = [s for s in cells['stores'] if s['f']==e['f'] and s['at']==e['at']]
        if len(matching)!=1:
            return
        clear, = matching
        value = model.values[e['value']] if e.get('value') else None
        literal_reset = value and value['k'] in ('type_conversion','literal') and not value.get('o') and model.val(e['value'])=='0'
        if (keys(terms,clear['ref'],views['approved'])!=(item,) or
                not (clear['syntax']=='delete' or clear['syntax']=='=' and (literal_reset or terms[clear['value']]==['num','0']))):
            return
    evidence = dict(guard=model.ir['conds'][check]['at'], source_guard=model.ir['conds'][binding]['at'] if binding else None,
                    debit=take['at'], credit=give['at'], ownership=ownership['at'], balance=views['balance']['slot'],
                    source=model.principal(take),target=model.principal(give),
                    debit_effect=take['i'],credit_effect=give['i'],item_ledger=views['owner']['slot'],
                    item_key=model.val(next(v for t,v in ownership['slot']['seg'] if t!='field')),
                    item=item, guards=[x for x in (check,binding) if x is not None])
    evidence['authorization_checks'] = [model.ir['conds'][g]['at'] for g in sorted(leaves)]
    if zero_arms:
        evidence['ordinary_nonzero_caller'] = [model.ir['conds'][g]['at'] for g in sorted(zero_arms)]
    if operators:
        evidence['operator_maintenance'] = {str(s):managed[s] for s in sorted(operators)}
    return evidence


def transfers(model, views, managed=None):
    cells = model.references
    if not views or not cells.get('terms') or model.root_end is None:
        return {}
    terms = cells['terms']
    stores = defaultdict(list)
    for s in cells['stores']:
        stores[s['f'], tuple(s['at'])].append(s)
    frames = defaultdict(lambda: defaultdict(list))
    for w in model.writes:
        slot = w['slot']['id']
        if slot not in (views['balance']['slot'],views['owner']['slot']) or not local_frame(model,w['f']):
            continue
        frame = frames[w['f']]
        entries = stores[w['f'], tuple(w['at'] or ())]
        if len(entries) != 1:
            frame['other'].append(w)
            continue
        s, = entries
        ownership = slot == views['owner']['slot']
        index = keys(terms,s['ref'],views['owner' if ownership else 'balance'])
        label = 'other'
        if len(index)==1:
            if ownership and s['syntax']=='=' and s['value']:
                label = 'owner'
            if not ownership and s['syntax'] in ('+=','-=','++','--') and terms[s['operand']]==['num','1']:
                label = s['syntax'][0]+'='
        frame[label].append((w,s,index[0] if len(index)==1 else None))
    result = {}
    for frame in frames.values():
        if set(frame) != {'owner','-=','+='} or any(len(rows)!=1 for rows in frame.values()):
            continue
        take, give = frame['-='][0], frame['+='][0]
        proof = certificate(model,views,frame['owner'][0],take,give,terms,managed or {})
        if proof:
            for w, _, _ in (take,give):
                result[w['i']] = proof
    return result

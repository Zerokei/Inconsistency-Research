"""Recognize a successful caller identity gate using the host's policy maintenance."""
from collections import defaultdict
import operator

from ..static_facts import local_frame
from .immutable import required_roles
from .quota import location


def credential(terms, ref, positive):
    """An address comparison or a caller-indexed membership bit, with its role selector."""
    if not ref:
        return None
    node = terms[ref]
    if node[0] == 'not':
        return credential(terms, node[1], not positive)
    if node[0] == 'op' and (node[1], positive) in {('==', True), ('!=', False)} and node[2] == 'address':
        for left, right in (node[3:5], node[3:5][::-1]):
            if terms[left] == ['caller'] and terms[right][0] == 'state':
                return ('address', terms[right][1], ()), None
    if positive and node[0] == 'index' and terms[node[2]] == ['caller']:
        root, path = location(terms, node[1])
        if root is not None and not path:
            return ('member', root, ()), None
        if root is not None and [tag for tag, _ in path] == ['index', 'field']:
            return ('member', root, (path[1][1],)), terms[path[0][1]]
    return None


def admits_only(terms, ref, positive, accepts):
    """Every successful alternative must imply at least one accepted credential."""
    if not ref:
        return False
    node = terms[ref]
    if node[0] == 'not':
        return admits_only(terms, node[1], not positive, accepts)
    if node[0] == 'op' and node[1] in ('&&', '||'):
        combine = any if (node[1] == '&&') == positive else all
        return combine(admits_only(terms, k, positive, accepts) for k in node[3:5])
    leaf = credential(terms, ref, positive)
    return bool(leaf and accepts(*leaf))


def tests(model, guards):
    for k in guards:
        cond = model.ir['conds'][k]
        ref = model.references.get('tests', {}).get(str(k))
        if ref and local_frame(model, cond['f']):
            yield k, ref, cond['yes']


def after_initialization(terms, ref, latch, installed):
    """Partial evaluation only for a persistent latch and nonempty deployed code."""
    if not ref:
        return None
    node = terms[ref]
    if node == ['state', latch]:
        return installed
    if node[0] == 'num':
        return int(node[1])
    if node[0] == 'bool':
        return node[1]
    if node[0] == 'not':
        result = after_initialization(terms, node[1], latch, installed)
        return None if result is None else not result
    if node[0] != 'op':
        return None
    op, left, right = node[1], node[3], node[4]
    if terms[left] == ['runtimeCodeLength'] and terms[right] == ['num', '0']:
        return {'>': True, '!=': True, '==': False, '<=': False}.get(op)
    a, b = (after_initialization(terms, v, latch, installed) for v in (left, right))
    if op == '&&' and False in (a, b):
        return False
    if op == '||' and True in (a, b):
        return True
    comparisons = {'==': operator.eq, '!=': operator.ne, '<': operator.lt, '<=': operator.le,
                   '>': operator.gt, '>=': operator.ge, '&&': operator.and_, '||': operator.or_}
    if a is not None and b is not None and op in comparisons:
        return comparisons[op](a, b)
    return None


def latch_values(models):
    values = defaultdict(set)
    external_gaps = {'external_target_implementation_unbound','external_instance_identity_unverified',
                     'constructor_body_not_entered'}
    complete_local_writes = all(not set(m.ir['unknown']).difference(external_gaps) for m in models)
    for m in models:
        for w in m.writes:
            if w['slot']['seg'] or not (w['slot']['type'].startswith('uint') or w['slot']['type']=='bool'):
                continue
            literal = m.val(w.get('value'))
            value = None
            if w['op'] == 'set':
                if w['slot']['type'] == 'bool' and literal == 'true' and complete_local_writes:
                    value = True
                elif literal.isdecimal():
                    value = int(literal)
            values[w['slot']['id']].add(value)
    return {slot: next(iter(v)) for slot, v in values.items() if len(v) == 1 and None not in v}


def bootstrap(m, write, latches):
    terms = m.references['terms']
    for w in m.writes:
        slot = w['slot']['id']
        if slot not in latches or w['i'] >= write['i'] or not set(w['c']).issubset(write['c']):
            continue
        for _, ref, yes in tests(m, w['c']):
            if after_initialization(terms, ref, slot, latches[slot]) is (not yes):
                if any(not local_frame(m, e['f']) or e['k'] in ('low_level_call','contract_creation','native_transfer_intent')
                       for e in m.effects if e['i'] < w['i']):
                    continue
                return w['slot']['type']
    return None


def policy_shapes(models, immutable=()):
    """Prove each link in a local delegation chain. An unanchored cycle grants nothing."""
    policies = {('address', slot, ()): ([], set()) for slot in immutable}
    writes = defaultdict(list)
    for m in models:
        if m.ir['limits']['truncated'] or m.references.get('opaqueStorage') or any((e.get('dispatch') or e.get('method')) in ('delegatecall','callcode')
                                                    for e in m.effects):
            return policies
        for w in m.writes:
            writes[w['slot']['id']].append((m, w))
    latches = latch_values(models)
    while True:
        proven = maintained(writes, latches, policies)
        if not proven:
            return policies
        policies.update(proven)


def maintained(writes, latches, known):
    policies = {}
    for slot, group in writes.items():
        if any(shape[1] == slot for shape in known):
            continue
        rotations = set()
        parents = set()
        shape = None
        for m, w in group:
            terms = m.references['terms']
            store = [s for s in m.references['stores'] if s['f'] == w['f'] and s['at'] == w['at']]
            selected = None
            if not w['slot']['seg'] and w['slot']['type'] == 'address':
                policy = ('address', slot, ())
            elif len(store) == 1:
                root, path = location(terms, store[0]['ref'])
                tags = [tag for tag, _ in path]
                if root != slot or tags not in (['index'], ['index', 'field', 'index']):
                    break
                if len(path) == 3:
                    selected = path[0][1]
                policy = ('member', slot, (path[1][1],) if selected else ())
                if m.val(w.get('value')) not in ('true', 'false') or w['op'] != 'set':
                    break
            else:
                break
            if shape is not None and shape != policy:
                break
            shape = policy
            if policy[0] == 'member' and m.val(w.get('value')) == 'false':
                continue
            def controls(candidate, selector):
                if candidate in known and (selector is None or selector[0] == 'num'):
                    parents.add(candidate)
                    return True
                if candidate != policy:
                    return False
                if selector is None or selector[0] == 'num':
                    return True
                # The required administrator is read from the very role being updated.
                if selector[0] != 'field' or selected is None:
                    return False
                parent = terms[selector[1]]
                return parent[0] == 'index' and terms[parent[1]] == ['state', slot] and parent[2] == selected
            if any(admits_only(terms, ref, yes, controls) for _, ref, yes in tests(m, w['c'])):
                rotations.add(tuple(w['at']))
            else:
                latch_type = bootstrap(m, w, latches)
                if latch_type is None:
                    break
                if latch_type == 'bool':
                    rotations.add(tuple(w['at']))
        else:
            if rotations:
                policies[shape] = (sorted(rotations), parents)
    return policies


def open_credentials(models):
    """An unguarded, externally reachable assignment can install the caller's own identity."""
    exposed = set()
    for m in models:
        if m.root_end != [] or m.ir['unknown'] or any(not local_frame(m, i) for i in range(1,len(m.frames))):
            continue
        terms = m.references['terms']
        for w in m.writes:
            if w['c'] or w['op'] != 'set':
                continue
            slot = w['slot']
            value = m.val(w.get('value'))
            if not slot['seg'] and slot['type']=='address' and (value=='U' or value in {v[0] for v in m.inputs.values()}):
                exposed.add(slot['id'])
            if value != 'true':
                continue
            for store in m.references['stores']:
                if store['f']!=w['f'] or store['at']!=w['at']:
                    continue
                root, path = location(terms,store['ref'])
                if root==slot['id'] and len(path)==1 and path[0][0]=='index' and terms[path[0][1]][0] in ('arg','caller'):
                    exposed.add(root)
    return exposed


def bind_policies(models, policies):
    exposed = open_credentials(models)
    delegated_slots = {slot for shape, (_, parents) in policies.items()
                 for kind,slot,_ in (shape,) if kind=='member' and parents}
    for m in models:
        m.verified_role_slots = exposed | delegated_slots
        terms = m.references['terms']
        m.policy_roots = {slot for _, slot, _ in policies}
        m.caller_policy_guards = {}
        m.policy_rejections = {}
        changed = {w['slot']['id'] for w in m.writes}
        def intact(candidate, seen=frozenset()):
            if candidate[1] in changed or candidate in seen:
                return False
            return all(intact(parent, seen | {candidate}) for parent in policies[candidate][1])
        for k, ref, yes in tests(m, range(1, len(m.guards))):
            credentials = []
            def accepts(candidate, selector):
                if candidate not in policies or not intact(candidate) or selector is not None and selector[0] != 'num':
                    return False
                kind, root, fields = candidate
                credentials.append(dict(kind=kind, declaration=root, fields=list(fields),
                                        selector=selector, maintenance=policies[candidate][0],
                                        grantors=sorted(p[1] for p in policies[candidate][1])))
                return True
            if not admits_only(terms, ref, yes, accepts):
                shaped = admits_only(terms, ref, yes, lambda *_: True)
                m.policy_rejections[k] = 'unproven_maintenance' if shaped else 'unsupported_credential_shape'
                continue
            m.caller_policy_guards[k] = credentials
        # The IR also expresses nested failure branches as a disjunction of successful paths.
        for k, cond in enumerate(m.ir['conds'][1:], 1):
            arms = cond.get('or')
            if arms and all(any(g in m.caller_policy_guards for g in arm) for arm in arms):
                m.caller_policy_guards[k] = [c for arm in arms for g in arm
                                             for c in m.caller_policy_guards.get(g, ())]



def authority_domain(model, effect, kind, operands=None):
    """Identify the resource principal of this coordinate, even when it is foreign."""
    if operands and kind in ('allowance update','ledger destination') and len(operands['scope'])==2:
        return dict(resource='granting account' if kind=='allowance update' else 'holder account',
                    principal=operands['scope'][1])
    if 'slot' in effect and kind == 'control plane write':
        if not local_frame(model, effect['f']):
            return None
        return dict(resource='control plane', principal='S', declaration=effect['slot']['id'])
    if 'slot' in effect and kind in ('ledger credit', 'debit'):
        if not local_frame(model, effect['f']) or effect['slot']['id'] in getattr(model,'policy_roots',()):
            return None
        if kind=='debit':
            burn = effect.get('ledger')=='balance' and effect.get('delta') and any(
                w.get('ledger')=='supply' and w['op']=='subtract' and w['f']==effect['f']
                and w['c']==effect['c'] and w.get('delta')==effect['delta'] for w in model.writes)
            if burn:
                holder = model.principal(effect)
                burn = any(e['k']=='event' and e.get('method')=='Transfer' and e['f']==effect['f']
                           and e['c']==effect['c'] and e['i']>effect['i'] and len(e.get('args',()))==3
                           and [model.val(v) for v in e['args']]==[holder,'0',model.val(effect['delta'])]
                           for e in model.effects)
            if not burn:
                return dict(resource='holder account',principal=model.principal(effect),declaration=effect['slot']['id'])
        return dict(resource='local ledger', principal='S', declaration=effect['slot']['id'])
    frame = model.frames[effect['f']]
    if not local_frame(model, frame['p']):
        return None
    if kind in ('destination','custody asset choice','payment source'):
        resource, ref = 'payment account', effect.get('from')
    elif kind == 'spender':
        resource, ref = 'granting account', effect.get('owner') or effect.get('from') or effect.get('caller')
    elif kind == 'issuance' and effect['k']=='issuance' and local_frame(model,effect['f']):
        # The frontend derives this effect from the local supply, balance and Transfer event.
        resource, ref = 'issuing instruction', effect.get('asset')
    elif kind == 'issuance':
        resource, ref = 'issuing instruction', effect.get('caller')
    elif kind in ('instruction','dispatch target') and frame['k']=='low_level' and effect.get('dispatch')=='call':
        resource, ref = 'outgoing call', frame['sender']
    else:
        return None
    if ref:
        return dict(resource=resource, principal=model.val(ref), ir_value=ref)


def candidates(model, effect, domain, immutable):
    """Review a maintained credential against the original resource principal."""
    if not domain or domain.get("principal") in (None, "missing"):
        return {}
    guards = getattr(model, 'caller_policy_guards', {})
    result = {k: guards[k] for k in effect['c'] if k in guards}
    for guard, role in required_roles(model, effect, immutable):
        if guard in effect['c'] and guard not in result:
            result[guard] = [dict(kind='address', declaration=int(role[1:]), fields=[],
                                  selector=None, maintenance=[], grantors=[])]
    return result

def filtered_guards(model, effect, domain, accepted, owner_covers):
    """Keep filter outcomes for prior checks and positive admission proposals off this path."""
    guards = set(effect['c'])
    if model.proposals:
        guards.update(k for k, row in model.proposals.guards.items()
                      if row.get('proposal', {}).get('choice') == 'yes')
    result = []
    for guard in sorted(guards.difference(accepted)):
        if not domain or domain.get('principal') in (None, 'missing'):
            reason = 'unresolved_domain'
        elif guard not in effect['c']:
            reason = 'not_mandatory_at_effect'
        elif owner_covers:
            reason = 'covered_by_owner'
        elif not hasattr(model, 'caller_policy_guards'):
            reason = 'incomplete_host'
        else:
            reason = model.policy_rejections.get(guard, 'unsupported_credential_shape')
        result.append(dict(guard=guard, reason=reason))
    return result

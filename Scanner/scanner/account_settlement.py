"""Bind an accrued position, its checkpoint and its use on the same successful execution."""
from collections import defaultdict

from .static_facts import local_frame


def unsigned_product(terms, operand):
    """Find the two inputs of a product, allowing a fixed positive unit conversion."""
    node = terms[operand]
    while node and node[:2] == ['op', '/'] and node[2].startswith('uint'):
        denominator = terms[node[4]]
        if not denominator or denominator[0] != 'num' or int(denominator[1]) <= 0:
            return ()
        node = terms[node[3]]
    if node and node[:2] == ['op','*'] and node[2].startswith('uint'):
        return node[3:5]
    return ()


def account_slot(terms, ref):
    node = terms[ref]
    if node and node[0] == 'index':
        base = terms[node[1]]
        if base[0] == 'state' and terms[node[2]][0] in ('caller','arg'):
            return base[1],node[2]
    return None, None


def in_site(read, write):
    a,b = read['at'],write['at']
    return read['f'] == write['f'] and a[0] == b[0] and b[3] <= a[3] < a[4] <= b[4]


def bind_settlements(model, difference_fields):
    """Bind an accrual and its old/new baseline using executed, typed operands."""
    obs = model.references
    if not difference_fields or not obs.get('stores') or model.root_end is None or model.ir['limits']['truncated']:
        return
    terms = obs['terms']
    stores = defaultdict(list)
    for store in obs['stores']:
        stores[store['f'],tuple(store['at'])].append(store)
    effects = [e for e in model.effects if e['k']!='event']
    for credit, checkpoint in zip(effects, effects[1:]):
        if (credit.get('op') != 'add' or checkpoint.get('op') != 'set' or not local_frame(model,credit['f'])
                or credit.get('conditional') or checkpoint.get('conditional') or credit.get('caught') or checkpoint.get('caught')
                or credit['f'] != checkpoint['f'] or credit['c'] != checkpoint['c']
                or str(checkpoint['slot']['id']) not in difference_fields):
            continue
        paired = [stores[e['f'],tuple(e['at'])] for e in (credit,checkpoint)]
        if any(len(s)!=1 for s in paired):
            continue
        c,k = (s[0] for s in paired)
        if c['seq'] >= k['seq'] or any(c['seq'] <= gap['after'] <= k['seq'] for gap in obs['gaps']):
            continue
        target, recipient = account_slot(terms,c['ref'])
        cursor, owner = account_slot(terms,k['ref'])
        head = terms[k['value']]
        if not (target and cursor and head and head[0]=='state'):
            continue
        factors = unsigned_product(terms,c['operand'])
        for weight,diff in zip(factors,reversed(factors)):
            position, holder = account_slot(terms,weight)
            delta = terms[diff]
            if not (position and delta and delta[:2]==['op','-'] and delta[2].startswith('uint')
                    and delta[3:5]==[k['value'],k['ref']] and len({position,target,cursor,head[1]})==4):
                continue
            # Prefer the operand's actual source span. For a local alias, include
            # all earlier reads of that cell in this frame in the freshness check.
            reads = {}
            for ref in (weight,k['ref']):
                candidates = [r for r in obs['reads'] if r['ref']==ref and r['f']==credit['f'] and r['seq']<c['seq']]
                direct = [r for r in candidates if in_site(r,credit)]
                if candidates:
                    reads[ref] = min(direct or candidates,key=lambda r:r['seq'])
            heads = [r for r in obs.get('scalarReads', ()) if r['ref']==k['value']]
            start = [r for r in heads if in_site(r,credit) and r['seq'] < c['seq']]
            end = [r for r in heads if in_site(r,checkpoint) and c['seq'] < r['seq'] < k['seq']]
            if delta[5] or not {weight,k['ref']} <= reads.keys() or not start or not end:
                continue
            begin = min(start[0]['seq'], reads[weight]['seq'], reads[k['ref']]['seq'])
            if any(begin < ref['seq'] < k['seq'] for e in effects if e['i']!=credit['i']
                   for ref in [obs['effects'].get(str(e['i']),{})] if ref.get('seq')):
                continue
            if any(begin <= gap['after'] <= k['seq'] for gap in obs['gaps']):
                continue
            def role(key):
                term = terms[key]
                return 'U' if term[0]=='caller' else model.inputs[term[1]][0]
            proof = dict(beneficiary=role(recipient),position_holder=role(holder),cursor_holder=role(owner),credit=credit['at'],checkpoint=checkpoint['at'],position=position,
                         head=head[1],cursor=cursor,amount_field=target,
                         position_read=reads[weight]['at'],cursor_read=reads[k['ref']]['at'],
                         head_reads=[start[0]['at'],end[0]['at']],
                         same_holder=holder==owner==recipient)
            model.operations.settlements[credit['i']] = dict(role='accrual',**proof)
            if holder == owner == recipient:
                model.operations.settlements[checkpoint['i']] = dict(role='checkpoint',**proof)
            break


def charged_quantity(model, observed, store, quantity):
    terms = model.references['terms']
    if store['operand'] == quantity:
        return True
    delta = terms[store['operand']]
    if not delta or delta[:2] != ['op','-']:
        return False
    frames = [terms[x] for x in delta[3:5]]
    if not all(f and f[0]=='external' for f in frames):
        return False
    effects = model.references['effects']
    calls = {e['f']:e for e in model.effects if e['k']=='external_call'}
    samples = []
    for _,frame in frames:
        call = calls.get(frame)
        if not call or model.frames[frame]['n'] != 'balanceOf(address)':
            return False
        ref = effects[str(call['i'])]
        if (ref['target']!=observed['asset'] or len(ref['args'])!=1 or terms[ref['args'][0]]!=['self']
                or ref.get('mutability') not in ('view','pure')):
            return False
        samples.append(ref['seq'])
    return samples[0] < observed['seq'] < samples[1] < store['seq']


def spending_uses(models):
    """An account field bounds a real payment from the instance and is debited on that path."""
    uses = {}
    for m in models:
        refs = m.references
        if not refs.get('terms'):
            continue
        terms = refs['terms']
        for pay in m.pulls:
            values = refs['effects'].get(str(pay['i']), {})
            quantity = values.get('quantity')
            if not quantity or terms[values['from']] != ['self'] or terms[quantity][0] != 'arg':
                continue
            if not values['to'] or values['to']==values['from'] or not values['asset'] or terms[values['asset']][0]!='state':
                continue
            asset_slot = terms[values['asset']][1]
            if any(w['i']<pay['i'] and w['slot']['id']==asset_slot for w in m.writes):
                continue
            for guard in pay['c']:
                for bound in refs['useGuards'].get(str(guard), ()):
                    if bound['lower'] != quantity:
                        continue
                    cell = bound['upper']
                    field,owner = account_slot(terms,cell)
                    if not field or terms[owner] != ['caller'] or not local_frame(m,m.ir['conds'][guard]['f']):
                        continue
                    for store in refs['stores']:
                        if (store['ref']==cell and store['op']=='-=' and guard in store['c'] and local_frame(m,store['f'])
                                and charged_quantity(m,values,store,quantity)) and (
                            set(store['c']) <= set(pay['c']) | set(m.root_end or ()) or
                            set(pay['c']) <= set(store['c']) | set(m.root_end or ())):
                            uses.setdefault(field,dict(guard=m.ir['conds'][guard]['at'],
                                                       payment=pay['at'],debit=store['at']))
    return uses


def elapsed_inputs(terms, operand):
    # A zero elapsed interval must give zero accrual on a successful execution.
    pending = [operand]
    seen = set()
    while pending:
        ref = pending.pop()
        if not ref or ref in seen:
            continue
        seen.add(ref)
        node = terms[ref]
        if node[0]!='op' or not node[2].startswith('uint'):
            continue
        left,right = node[3:5]
        if node[1]=='*':
            pending.extend((left,right))
        elif node[1]=='/':
            pending.append(left)
        elif node[1]=='-' and not node[5] and terms[left][0]=='block':
            old = terms[right]
            previous = old[2] if old[0]=='uintCast' else right
            if terms[previous][0]=='state':
                yield left,previous


def earned_index(model, effect, proof):
    prior = [e for e in model.effects if e['i'] < effect['i']]
    changes = [e for e in prior if e.get('slot',{}).get('id')==proof['head']]
    if not changes:
        return True
    if len(changes)!=1:
        return False
    refs = model.references
    terms,stores = refs['terms'],refs.get('scalarStores',())
    change, = changes
    increments = [s for s in stores if s['at']==change['at'] and s['f']==change['f'] and s['op']=='+=']
    if len(increments)!=1:
        return False
    increment,=increments
    for clock,previous in elapsed_inputs(terms,increment['operand']):
        updates = [s for s in stores if s['ref']==previous and
                   s['seq'] < refs['effects'][str(effect['i'])]['seq']]
        if len(updates)!=1:
            continue
        update,=updates
        if update['op']!='=' or update['seq'] <= increment['seq'] or not set(update['c']) <= set(increment['c']):
            continue
        value = terms[update['value']]
        if update['value']==clock or (value and value[0]=='uintCast' and value[2]==clock):
            return dict(index_update=increment['at'],elapsed_consumed=update['at'])
    return False


def independent_prefix(model, effect, proof):
    """A pre-existing position and a protocol-selected index on this invocation."""
    refs = model.references
    end = refs['effects'][str(effect['i'])]['seq']
    if any(g['after'] < end for g in refs['gaps']):
        return False
    for e in model.effects:
        if e['i'] >= effect['i']:
            break
        if e.get('slot'):
            if e['slot']['id'] in (proof['position'],proof['cursor'],proof['amount_field']):
                return False
            values = [e.get('value'),e.get('delta')]
            # Entry preconditions shared by both operations do not select the rate.
            for g in set(e['c']).difference(effect['c']):
                value = model.ir['conds'][g]
                if 'or' in value:
                    return False
                values.append(value.get('v'))
        elif e['k']=='external_call':
            if refs['effects'].get(str(e['i']),{}).get('mutability') not in ('pure','view'):
                return False
            # Permission checks may read the caller. A call used in a storage
            # write is checked transitively via the origins of that write below.
            continue
        elif e['k']!='event':
            return False
        for i in filter(None,values):
            v = model.values[i]
            if v.get('imprecise') or model.actor(model.val(i)) or any(
                    o.startswith(('parameter:','sender:','value:')) for o in v.get('o',())):
                return False
    return True


def bind_position_uses(models):
    if not any(m.operations.settlements for m in models):
        return
    uses = spending_uses(models)
    for model in models:
        for write in model.writes:
            proof = model.operations.settlements.get(write['i'])
            if not proof or proof['role']!='accrual':
                continue
            witness = uses.get(proof['position'])
            if witness and proof['same_holder'] and independent_prefix(model,write,proof):
                rate = earned_index(model,write,proof)
                if rate:
                    proof['position_use'] = witness
                    if isinstance(rate,dict):
                        proof['index_use'] = rate


def bind_unsettled_advances(models):
    """A cursor's meaning travels across entries, its settlement authority does not."""
    declarations = {}
    for model in models:
        for p in model.operations.settlements.values():
            if p.get('position_use'):
                declarations.setdefault((p['cursor'],p['head'],p['position']),set()).add(tuple(p['credit']))
    if not declarations:
        return
    for model in models:
        obs = model.references
        by_site = {(w['f'],tuple(w['at'])):w for w in model.writes if w['op']=='set' and w['at']}
        for store in obs.get('stores', ()):
            write = by_site.get((store['f'],tuple(store['at'])))
            if not write or write['i'] in model.operations.settlements or store['syntax']!='=':
                continue
            terms = obs['terms']
            cursor,_ = account_slot(terms,store['ref'])
            value = terms[store['value']]
            if not value or value[0]!='state':
                continue
            matches = [(position, sites) for (field,head,position),sites in declarations.items()
                       if field==cursor and head==value[1]]
            if len(matches)==1:
                position,sites = matches[0]
                model.operations.settlements[write['i']] = dict(role='unpaired advance',
                    checkpoint=write['at'],cursor=cursor,head=value[1],position=position,
                    accrual_sites=[list(site) for site in sorted(sites)])

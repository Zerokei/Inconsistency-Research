"""Infer an account coordinate and a field's meaning from successful settlement uses."""
from collections import defaultdict
from dataclasses import dataclass

from .accounts import address_key
from .graph import Graph
from .immutable import local_frame
from .rule import classify
from .terms import TRUE, both, either, eq, path


def layout(model, write):
    slot = write['slot']
    segments = []
    for kind, value in slot['seg']:
        qualifier = value if kind == 'field' else None
        if kind != 'field' and not value:
            return None
        if kind != 'field' and model.values[value]['k'] == 'literal':
            qualifier = model.val(value)
        segments.append((kind,qualifier))
    return slot['id'], tuple(segments)


def field_scope(model, write, coordinate):
    parts = ['R'+str(write['slot']['id'])]
    for i,(kind,value) in enumerate(write['slot']['seg']):
        if kind == 'field':
            parts.append('.'+value)
        elif i != coordinate:
            parts.append(model.val(value))
    return parts


@dataclass
class Use:
    model: object
    write: dict
    payment: dict
    coordinate: int
    guard: int | None = None
    receipt: str | None = None
    clock: str | None = None

    def evidence(self):
        return dict(host=self.model.entry['host'], entry=self.model.entry['signature'],
                    consume=self.write['at'], payout=self.payment['at'], account_segment=self.coordinate,
                    **({'guard':self.model.ir['conds'][self.guard]['at']} if self.guard else {}),
                    **({'clock':self.clock} if self.clock else {}),
                    **({'request_sha256':self.receipt} if self.receipt else {}))


def role_index(model, write, recipient):
    indices = [i for i,(t,k) in enumerate(write['slot']['seg']) if address_key(t) and k == recipient]
    return indices[0] if len(indices) == 1 else None


def matching_stores(model):
    stores = defaultdict(list)
    for s in model.references.get('stores', ()):
        stores[s['f'], tuple(s['at'])].append(s)
    return stores


def successful_pair(model, write, payout, quantity):
    graph = Graph(model, write, [], model.val(payout['to']))
    graph.path.extend(graph.predicate(x) for x in (path(payout['c']), ('>',model.val(quantity),'0')))
    return classify(graph.export())['feasible']


def payouts(model):
    for p in model.pulls:
        amount = p.get('amount') or p.get('quantity') or p.get('third_argument')
        if not (amount and p.get('to') and p.get('from') and p['to'] != p['from']):
            continue
        if model.values[p['from']]['k'] not in ('entry_contract','state_read') or model.actor(model.val(p['from'])):
            continue
        if not local_frame(model, model.frames[p['f']]['p']):
            continue
        evidence = model.references.get('effects', {}).get(str(p['i']), {})
        if p.get('third_argument') and not (p.get('amount') or p.get('quantity') or evidence.get('booleanReturn')):
            continue
        yield p, amount


def snippet(model, location):
    file,_,_,start,end = location
    return ' '.join(model.source[file][start:end].decode().split())[:400]


def uses(model):
    stores = matching_stores(model)
    refs = model.references
    for pay,qty in payouts(model):
        guards = {i:fact for i in (*model.root_end,*pay['c']) for fact in [refs.get('useGuards',{}).get(str(i),())]
                  if fact and local_frame(model,model.ir['conds'][i]['f'])}
        for w in model.writes:
            if w['op']!='subtract' or not w.get('delta') or w['i']>=pay['i'] or not local_frame(model,w['f']):
                continue
            if w.get('ledger') == 'allowance' or (model.token and w['i'] in model.token.permissions):
                continue
            owner = role_index(model,w,pay['to'])
            field = layout(model,w)
            if owner is None or field is None:
                continue
            records = stores[w['f'],tuple(w['at'])]
            if len(records)!=1 or not records[0]['ref']:
                continue
            cell = records[0]['ref']
            bound = next((i for i,items in guards.items() if refs.get('guardOrder',{}).get(str(i),0) < records[0]['seq'] and any(a['upper']==cell for a in items)),None)
            delta = model.values[w['delta']]
            same_amount = w['delta']==qty and (delta['k']=='entry_parameter' or
                                               delta['k']=='internal_result' and delta.get('r'))
            if not same_amount and not bound:
                continue
            if not successful_pair(model,w,pay,qty):
                continue
            receipt = None
            if model.proposals:
                accepted = model.proposals.accepted_write(w, 'debit')
                if not accepted:
                    continue
                receipt = accepted['request_sha256']
            if not same_amount:
                # This separate question binds the consumed position to this payout.
                context = dict(write=snippet(model,w['at']), use=snippet(model,model.ir['conds'][bound]['at']),
                               delivery=snippet(model,pay['at']))
                answer = model.decider.consumption(context)
                site = dict(kind='account consumption',at=w['at'],**answer)
                if site not in model.semantic_sites:
                    model.semantic_sites.append(site)
                if answer['choice']!='yes':
                    continue
                receipt = answer['request_sha256']
            proof = Use(model,w,pay,owner,bound,receipt)
            yield 'quantity',field,proof
            # A deadline is associated only with the same position and with a
            # successful payout whose *own* route entails the clock comparison.
            term = refs['terms'][cell]
            for guard,items in guards.items():
                for a in items:
                    if (not a.get('clockUpper') or not a['lower'] or term[0]!='field' or
                            not w['slot']['seg'] or w['slot']['seg'][-1][0]!='field' or
                            refs.get('guardOrder',{}).get(str(guard),records[0]['seq']) >= records[0]['seq']):
                        continue
                    clock_cell = refs['terms'][a['lower']]
                    if clock_cell[0]!='field' or clock_cell[1]!=term[1] or a['lower']==cell:
                        continue
                    # Resolve the compiler member ID using a read in this guard.
                    site = model.ir['conds'][guard]['at']
                    for read in refs['reads']:
                        loc = read['at']
                        if read['ref']==a['lower'] and read['f']==model.ir['conds'][guard]['f'] and loc[0]==site[0] and site[3]<=loc[3]<loc[4]<=site[4]:
                            yield 'deadline', (field[0], clock_cell[2], field[1][:-1]), Use(model,w,pay,owner,guard,clock=a['clockUpper'])


def bind_field_uses(group):
    claims, deadlines = defaultdict(list), defaultdict(list)
    for m in group:
        for kind,key,proof in uses(m):
            (claims if kind=='quantity' else deadlines)[key].append(proof)
    for m in group:
        m.settlement_slots = {slot for slot,_ in claims}
        stores = matching_stores(m)
        for w in m.writes:
            if not local_frame(m,w['f']):
                continue
            key = layout(m,w)
            if key is None:
                continue
            proofs = claims.get(key,())
            if proofs and len({p.coordinate for p in proofs})==1:
                m.claim_fields[w['i']]=next((p for p in proofs if p.model is m and p.write is w), proofs[0])
            records=stores[w['f'],tuple(w['at'])]
            if len(records)!=1 or not records[0]['ref'] or w['op'] not in ('set','add') or not key[1] or key[1][-1][0]!='field':
                continue
            ref=m.references['terms'][records[0]['ref']]
            if ref[0]!='field':
                continue
            gates=deadlines.get((key[0],ref[2],key[1][:-1]),())
            if gates and len({(p.coordinate,p.clock) for p in gates})==1:
                m.exercise_fields[w['i']]=gates[0]


def postponed(model, write, witness):
    account = write['slot']['seg'][witness.coordinate][1]
    old = 'R'+str(write['slot']['id'])
    for kind, key in write['slot']['seg']:
        old += '.'+key if kind == 'field' else '['+model.val(key)+']'
    if write['op'] == 'add':
        new = old+'+'+model.val(write.get('delta'))
        increase = ('>',model.val(write.get('delta')),'0')
    else:
        new = model.val(write.get('value'))
        increase = ('>',new,old)
    aliases = model.values[account].get('alt',())
    binding = either(*(both(path(guards),eq(model.val(account),model.val(value)))
                       for guards,value in aliases)) if aliases else TRUE
    bound = TRUE
    value = model.values[write['value']] if write.get('value') else None
    if value and value.get('op') == '-' and len(value.get('x',())) == 2:
        stores = matching_stores(model)[write['f'],tuple(write['at'])]
        if (model.compiler_version.startswith('0.8.') and len(stores)==1 and not stores[0]['unchecked']
                and model.val(value['x'][0]) == witness.clock):
            bound = ('<=',new,witness.clock)
    # The stored condition matters to a holder with an existing claim in this record.
    parent = old.rsplit('.',1)[0]
    quantity = parent+'.'+witness.write['slot']['seg'][-1][1]
    return both(binding,bound,increase,('>',quantity,'0'),('>=',witness.clock,'0'),('>',new,witness.clock))

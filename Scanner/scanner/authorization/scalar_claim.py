"""Infer control of scalar claims from independent, authenticated withdrawal uses."""
from collections import defaultdict
from dataclasses import dataclass
import re

from scanner.authorization.graph import Graph
from scanner.authorization.rule import classify
from scanner.authorization.terms import path
from .asset_choice import checks


def scalar(e):
    slot=e.get('slot',{})
    if not slot.get('seg') and re.fullmatch(r'uint\d+',slot.get('type','')):
        return slot['id']


def stable_address(m,term):
    match=re.fullmatch(r'R(\d+)',term)
    if not match:
        return False
    id_=match[1]
    return (m.state.get(id_,{}).get('type','').startswith(('address','contract ')) and
            all(str(w['slot']['id'])!=id_ for w in m.writes))


def caller_bindings(m,condition):
    roles=set()
    for left,right in checks(m,condition):
        if left=='U' and stable_address(m,right):
            roles.add(right)
        if right=='U' and stable_address(m,left):
            roles.add(left)
    return sorted(roles)


def amount(e):
    return e.get('amount') or e.get('quantity') or e.get('third_argument')


@dataclass
class Use:
    slot: int
    role: str
    asset: str
    receipt: dict


def withdrawal_candidates(m,table):
    direct={a for a,_ in m.inputs.values()}
    signed=dict((w['i'],e) for w,e in occurrences(m,table))
    for pay in m.pulls:
        if pay['k']!='asset_transfer_intent' or m.val(pay.get('from'))!='S':
            continue
        coin=m.val(pay.get('asset'))
        qty=m.val(amount(pay))
        to=m.val(pay.get('to'))
        if not stable_address(m,coin) or qty not in direct:
            continue
        writes=[]
        for w in m.writes:
            if w['i']>=pay['i']:
                continue
            if w['op']=='subtract' and m.val(w.get('delta'))==qty:
                writes.append(w)
                continue
            form=signed.get(w['i'])
            if form and len(form['terms'])==1:
                key,coefficient=next(iter(form['terms'].items()))
                if coefficient==-1 and resolved(m,key,w,form)==qty:
                    writes.append(w)
        if len(writes)!=1 or scalar(writes[0]) is None:
            continue
        debit,=writes
        if sum(w['slot']['id']==scalar(debit) for w in m.writes)!=1:
            continue
        # A positive payment to the caller must require this debit, even if
        # the compiler recorded the two effects in separate conditional frames.
        skipped=Graph(m,pay,[coin],to)
        skipped.path.extend(skipped.predicate(x) for x in [('>',qty,'0'),('=','U',to),('not',path(debit['c']))])
        if classify(skipped.export())['feasible']:
            continue
        yield debit,pay,coin,qty,to


def unique_uses(models,table):
    uses=defaultdict(list)
    candidates=[]
    for m in models:
        for debit,pay,coin,qty,to in withdrawal_candidates(m,table):
            slot=scalar(debit)
            candidates.append((slot,m,pay,coin,qty,to))
            roles=caller_bindings(m,m.guards_for(pay))
            if len(roles)!=1:
                continue
            role,=roles
            g=Graph(m,pay,[coin],role)
            g.path.extend(g.predicate(f) for f in [m.guards_for(debit),('=',to,'U'),('>',qty,'0')])
            query = g.export()
            if not classify(query)['feasible']:
                continue
            g.path.append(g.predicate(('distinct','U',role)))
            counterexample = g.export()
            if not classify(counterexample)['feasible']:
                guards=[c['at'] for i,c in enumerate(m.ir['conds'][1:],1)
                        if c.get('at') and role in caller_bindings(m,m.guards[i])]
                uses[slot].append(Use(slot,role,coin,dict(entry=m.entry,charge=debit['at'],payout=pay['at'],
                                                        guard_sites=guards,counterexample=counterexample)))
    unique={slot:rows for slot,rows in uses.items() if len({(u.role,u.asset) for u in rows})==1}
    for slot,m,pay,coin,qty,to in candidates:
        if slot not in unique:
            continue
        prior=unique[slot][0]
        check=Graph(m,pay,[coin],prior.role)
        check.path.extend(check.predicate(f) for f in [('=',to,'U'),('>',qty,'0'),('distinct','U',prior.role)])
        if coin!=prior.asset or classify(check.export())['feasible']:
            del unique[slot]
    return unique


def offsets(table):
    return {(file,s['start'],s['end']):s for file,rows in table.items() for s in rows}


def occurrences(m,table):
    for w in m.writes:
        if scalar(w) is None or not w.get('at'):
            continue
        file,_,_,start,end=w['at']
        evidence=table.get((file,start,end))
        if evidence and evidence['slot']==scalar(w):
            yield w,evidence


def internal_source(m,key,w):
    if not key or not key.startswith('call/'):
        return None
    _,lo,hi=key.split('/')
    frames=[(i,f) for i,f in enumerate(m.frames) if f and f['p']==w['f'] and
            f['k'] in ('internal','library_internal') and f['line'] and
            f['line'][0]==w['at'][0] and f['line'][3:]==[int(lo),int(hi)] and f['out']]
    return frames[0] if len(frames)==1 else None


def source_evidence(m,key,w):
    found=internal_source(m,key,w)
    if not found:
        return None
    frame_id,f=found
    value=m.values[f['out']]
    calls=[]
    for e in m.own:
        frame=m.frames[e['f']]
        if (frame['p']==frame_id and e['k']=='external_call' and
            f"return:frame:{e['f']}" in value.get('o',[])):
            calls.append(dict(method=frame['n'],receiver=m.val(e['target']),effect=e['i'],result=m.val(e['return_value']),
                              args=[m.val(i) for i in e['args']],site=e['at']))
    return dict(call=f['line'],definition=f['def'],expression=m.val(f['out']),
                states=[o[6:] for o in value.get('o',[]) if o.startswith('state:')],reads=calls)


def resolved(m,key,w,evidence):
    kind,*xs=key.split('/')
    if kind=='literal':
        return xs[0]
    if kind=='state':
        return 'R'+xs[0]
    if kind=='local':
        formal=int(xs[0])
        if formal in evidence['formals']:
            frame=m.frames[w['f']]
            index=evidence['formals'].index(formal)
            if index<len(frame['args']):
                return m.val(frame['args'][index])
    if kind=='call':
        found=internal_source(m,key,w)
        if found:
            return m.val(found[1]['out'])
    # Trace the actual indexed operand of the evaluated assignment. This
    # recovers a stable local even when displaying its expanded formula was
    # truncated, for either compound assignment or explicit addition.
    values=set()
    for route in evidence['origins'].get(key,[]):
        i=w.get('value')
        for op,at in route:
            v=m.values[i] if i else {}
            children=v.get('x',[])
            if v.get('op')!=op or len(children)!=2:
                i=None
                break
            i=children[at]
        if i:
            values.add(m.val(i))
    if len(values)==1:
        return values.pop()


def fixed_casts(m):
    # The graph's value language uses one integer for all lossless primitive
    # casts of the same literal. Use only compiled constant conversions.
    for i,v in enumerate(m.values[1:],1):
        if v['k']!='type_conversion' or v.get('o'):
            continue
        match=re.fullmatch(r'uint(\d*)\((\d+)\)',m.val(i))
        if match and int(match[2]).bit_length()<=int(match[1] or 256):
            yield ('=',m.val(i),str(int(match[2])))


@dataclass
class Movement:
    debit: dict
    credit: dict
    origin: Use
    recipient: Use
    quantity: str
    surplus: str
    quantity_key: str
    surplus_key: str | None
    authorities: list
    funding: list


def movements(m,table,uses):
    writes=[(w,s) for w,s in occurrences(m,table) if scalar(w) in uses]
    for debit,d in writes:
        for credit,c in writes:
            left,right=scalar(debit),scalar(credit)
            if left==right or debit['f']!=credit['f']:
                continue
            src,dst=uses[left][0],uses[right][0]
            if src.asset!=dst.asset or src.role==dst.role or not all(stable_address(m,t) for t in (src.role,dst.role,src.asset)):
                continue
            if len(c['terms'])!=1 or any(x!=1 for x in c['terms'].values()):
                continue
            key,=c['terms']
            if d['terms'].get(key)!=-1 or key.startswith(('state/','call/')):
                continue
            extras={k:v for k,v in d['terms'].items() if k!=key}
            if len(extras)>1 or any(v!=1 for v in extras.values()):
                continue
            if sum(scalar(w) in (left,right) for w in m.writes)!=2:
                continue
            # A pair is local to one evaluation. A remote call between writes
            # would require a separate summary of its effects.
            lo,hi=sorted([debit['i'],credit['i']])
            if any(lo<e['i']<hi and e['k'] in ('external_call','low_level_call','asset_transfer_intent') for e in m.own):
                continue
            extra=next(iter(extras),None)
            surplus=resolved(m,extra,debit,d) if extra else '0'
            qty=resolved(m,key,credit,c)
            if not surplus or not qty or qty=='missing':
                continue
            funding=[p for p in m.pulls if p['k']=='asset_transfer_intent' and p['i']<lo and
                     m.val(p.get('from'))=='U' and m.val(p.get('to'))=='S' and m.val(p.get('asset'))==src.asset and amount(p)]
            authorities=set(caller_bindings(m,m.guards_for(debit)))|set(caller_bindings(m,m.guards_for(credit)))
            yield Movement(debit,credit,src,dst,qty,surplus,key,extra,sorted(authorities),funding)


def receipt_links(m,x,expression,source):
    """Bind an inflow to the additive side of the debit, not just the custodian."""
    def coefficient(node,term):
        op,*parts=node
        if op=='value':
            return int(parts[0]==term)
        if op=='literal':
            return 0
        if op in ('+','-'):
            left,right=(coefficient(child,term) for child in parts)
            if left is not None and right is not None:
                return left+(right if op=='+' else -right)
        if op=='ite':
            # A term in the condition can change which arm is selected.
            if any(term==leaf for leaf in leaves(parts[0])):
                return None
            left,right=(coefficient(child,term) for child in parts[1:])
            return left if left==right else None
        return None

    def leaves(node):
        if node[0]=='value':
            yield node[1]
        else:
            for child in node[1:]:
                if isinstance(child,list):
                    yield from leaves(child)

    matches=[]
    for pull in x.funding:
        if (x.surplus_key and x.surplus_key.startswith('local/') and
                x.surplus==m.val(amount(pull)) and x.surplus in {a for a,_ in m.inputs.values()}):
            matches.append((pull,'received quantity enters source balance'))
            continue
        if not expression or not source:
            continue
        for read in source['reads']:
            if (read['method']!='balanceOf(address)' or read['args']!=['S'] or read['receiver']!=x.origin.asset or
                    read['effect']<=pull['i'] or coefficient(expression,read['result'])!=1):
                continue
            if any(pull['i']<e['i']<read['effect'] and m.val(e.get('from'))=='S' and
                   m.val(e.get('asset'))==x.origin.asset for e in m.pulls):
                continue
            matches.append((pull,'custodian receipt enters measured surplus'))
            break
    return matches

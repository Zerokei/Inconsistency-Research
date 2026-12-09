"""Typed, host-local facts for the unit of a reserve debit and payout."""
from collections import defaultdict
from dataclasses import dataclass
import re

from scanner.authorization.graph import Graph
from scanner.authorization.rule import classify
from scanner.authorization.terms import both,either,eq


def bound(m, role):
    if not re.fullmatch(r'R\d+',role):
        return False
    decl=role[1:]
    return (m.state[decl]['type'].startswith(('address','contract ')) and
            all(str(w['slot']['id'])!=decl for w in m.writes))

def schema(w):
    return re.fullmatch(r'mapping\(address => uint\d+\)',w.get('slot',{}).get('type','')) is not None

def group_key(m,w):
    raw=m.sites.get(w['i'],{}).get('write_key')
    if not schema(w) or raw not in m.inputs or m.val(m.frames[w['f']]['at'])!='S':
        return None
    _,_,_,kind=next(p for p in m.ir['params'] if 'parameter:'+str(p[0])==raw)
    return raw if kind in ('address','address payable') else None

def addresses(m,formula,asset):
    op,*xs=formula
    if op=='g':
        return addresses(m,m.guards[xs[0]],asset)
    if op in ('and','or','not'):
        return set().union(*(addresses(m,x,asset) for x in xs))
    if op in ('=','distinct') and asset in xs:
        return {x for x in xs if bound(m,x)}
    return set()

def query(m,formula):
    # A formula in isolation. The caller supplies the relevant successful paths.
    g=Graph(m,{'c':[]},[],'S')
    term=g.predicate(formula)
    graph=dict(g.export(),path=[term],decisions=[])
    return dict(graph=graph,**classify(graph))

def unequal(left,right):
    return either(both(left,('not',right)),both(('not',left),right))

def member(asset,roles):
    return either(*(eq(asset,r) for r in roles))

def observed_balance(m,src):
    for e in m.own:
        if e['k']!='external_call' or not m.sites.get(e['i'],{}).get('uint_read'):
            continue
        frame=m.frames[e['f']]
        if (src=='frame:'+str(e['f']) and m.val(frame['sender'])=='S' and frame['n']=='balanceOf(address)' and
                len(e['args'])==1 and m.val(e['args'][0])=='S'):
            token=m.val(e['target'])
            if token in {val[0] for val in m.inputs.values()}:
                return e,token

@dataclass
class Domain:
    m: object
    slot: int
    other: int
    roles: tuple
    evidence: dict

def domains(m):
    writes=defaultdict(list)
    for w in m.writes:
        site=m.sites.get(w['i'],{})
        key=group_key(m,w)
        if w['op']=='add' and key and site.get('measure') and site.get('value_id'):
            writes[key,site['measure'],site['value_id']].append(w)
    for (key,origin,_),group in writes.items():
        resolved=observed_balance(m,origin)
        if not resolved:
            continue
        read,asset=resolved
        if m.inputs[key][0]==asset:
            continue
        branches=defaultdict(list)
        for w in group:
            if w['i']>read['i']:
                branches[w['slot']['id']].append(w)
        if len(branches)!=2:
            continue
        paths={k:either(*(m.guards_for(w) for w in ws)) for k,ws in branches.items()}
        for slot,inside in paths.items():
            other,=[k for k in paths if k!=slot]
            choices=sorted(addresses(m,inside,asset))
            if not choices:
                continue
            allowed=member(asset,choices)
            # Is membership precisely the split? Extra restrictions on the key,
            # caller, or phase prevent extrapolation from this observation.
            pos=query(m,unequal(inside,allowed))
            neg=query(m,unequal(paths[other],('not',allowed)))
            if pos['feasible'] or neg['feasible']:
                continue
            reached=[query(m,formula) for formula in (inside,paths[other])]
            if not all(x['feasible'] for x in reached):
                continue
            evidence=dict(entry=m.entry,slot=slot,other=other,key=m.inputs[key][0],asset=asset,
                          domains=choices,observation=read['at'],credits=[w['at'] for w in branches[slot]],
                          alternatives=[w['at'] for w in branches[other]],positive=pos,complement=neg,reached=reached)
            yield Domain(m,slot,other,tuple(choices),evidence)

@dataclass
class Payout:
    m: object
    debit: dict
    payment: dict
    computation: dict
    slot: int
    key: str
    asset: str
    quantity: str
    condition: tuple

def pairs(m):
    calls={f"frame:{e['f']}":e for e in m.own if e['k']=='external_call' and m.val(m.frames[e['f']]['sender'])=='S'
           and m.sites.get(e['i'],{}).get('uint_read')}
    for debit in m.writes:
        ref=m.sites.get(debit['i'],{})
        key=group_key(m,debit)
        if not key or debit['op']!='subtract' or not ref.get('qty') or not ref.get('value_id'):
            continue
        computation=calls.get(ref['qty'])
        slot=debit['slot']['id']
        if not computation or computation['i']>=debit['i'] or not any(
                a['slot']==slot and a['key']==key for a in m.sites[computation['i']]['reserve_args']):
            continue
        for pay in m.pulls:
            if pay['i']<=debit['i'] or pay['k']!='asset_transfer_intent' or m.val(pay.get('from'))!='S':
                continue
            qty=pay.get('amount') or pay.get('third_argument')
            # Require this exact evaluation on both the debit and payment.
            p=m.sites.get(pay['i'],{})
            if not qty or (p.get('qty'),p.get('value_id'))!=(ref['qty'],ref['value_id']):
                continue
            asset=m.val(pay.get('asset'))
            args={a for a,_ in m.inputs.values()}
            if asset not in args and not bound(m,asset):
                continue
            cond=both(m.guards_for(computation),m.guards_for(debit),m.guards_for(pay))
            yield Payout(m,debit,pay,computation,slot,m.inputs[key][0],asset,m.val(qty),cond)

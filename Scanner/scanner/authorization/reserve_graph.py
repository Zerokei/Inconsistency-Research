"""Combine independent source uses per reserve; send only D/B graphs to the solver."""
from collections import defaultdict
from itertools import combinations
from scanner.authorization.graph import Graph
from scanner.authorization.rule import classify
from scanner.authorization.terms import both,eq
from .asset_choice import checks
from .influence import selected
from .reserves import bound,member,query

def fixed_distinct(roles):
    return both(*(('distinct',a,b) for a,b in combinations(roles,2)))

def computation_independent_of_asset(p):
    m=p.m
    operand=next((o for o,(v,_) in m.inputs.items() if v==p.asset),None)
    if operand is None:
        return True
    seen=set()
    def independent(i):
        if not i or i in seen:
            return True
        seen.add(i)
        v=m.values[i]
        if operand in v.get('o',[]) or v.get('imprecise') or v.get('alt') or v['k']=='path_choice':
            return False
        if v.get('r') and not independent(m.frames[v['r']]['out']):
            return False
        if v.get('e'):
            frame=m.frames[v['e']]
            if not all(independent(a) for a in [frame['recv'],*frame['args']]):
                return False
        return all(independent(a) for a in v.get('x',[]))
    return all(independent(i) for i in [p.computation['target'],*p.computation['args']])

def key_independent_path(p):
    # Transferring evidence to a different entry is justified only when its
    # successful reference path has no additional condition on the reserve key.
    simple={a for a,_ in p.m.inputs.values()} | {'U','S','originTx','0'}
    def independent(formula):
        op,*xs=formula
        if op=='g':
            return independent(p.m.guards[xs[0]])
        if op=='bool':
            return True
        if op in ('not','and','or'):
            return all(independent(x) for x in xs)
        return (op in ('=','distinct') and p.key not in xs and
                all(x in simple or bound(p.m,x) for x in xs))
    return independent(p.condition)

def projection(p,roles):
    m=p.m
    graph=Graph(m,p.payment,['S','R'+str(p.slot),p.key],p.asset)
    selected(graph,p.payment,'reserve payout asset',p.payment.get('asset'))
    graph.path.append(graph.predicate(p.condition))
    for role in roles:
        graph.configured_asset(role,'asset observed in measured reserve partition and guarded redemption')
    if bound(m,p.asset):
        graph.configured_asset(p.asset,'protocol supplies payout asset')
    for a,b in checks(m,p.condition):
        if p.asset in (a,b):
            required_asset=b if a==p.asset else a
            if bound(m,required_asset):
                graph.configured_asset(required_asset,'payout requires this configured asset')
        role=b if a=='U' else a if b=='U' else None
        if role and bound(m,role):
            graph.designated('chooser',role,'caller identity required by payout path')
    return graph

def reserve_decisions(domains,pairs):
    classes=defaultdict(list)
    for d in domains:
        classes[d.slot].append(d)
    alternatives={d.other for d in domains}
    for slot,group in classes.items():
        shapes={(d.roles,d.other) for d in group}
        if len(shapes)!=1 or slot in alternatives:
            continue
        roles,_=next(iter(shapes))
        references=[]
        candidates=[p for p in pairs if p.slot==slot]
        for p in candidates:
            if not computation_independent_of_asset(p) or not key_independent_path(p):
                continue
            allowed=member(p.asset,roles)
            outside=query(p.m,both(p.condition,('not',allowed)))
            if outside['feasible']:
                continue
            options=[query(p.m,both(p.condition,eq(p.asset,r),fixed_distinct(roles))) for r in roles]
            if all(x['feasible'] for x in options) and all(d.m.entry!=p.m.entry for d in group):
                references.append(dict(entry=p.m.entry,debit=p.debit['at'],payment=p.payment['at'],
                                       excludes_other=outside,allows_each=options))
        if not references:
            continue
        for p in candidates:
            if not computation_independent_of_asset(p) or any(not bound(p.m,r) for r in roles):
                continue
            g=projection(p,roles)
            yield p, g, dict(
                debit=p.debit['at'], computation=p.computation['at'],
                quantity_source=p.m.sites[p.debit['i']]['qty'],
                evaluations=[p.m.sites[e['i']]['value_id'] for e in (p.debit,p.payment)],
                roles=roles, references=references, partitions=[d.evidence for d in group])

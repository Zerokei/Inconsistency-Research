"""Combine independent source uses per reserve; send only D/B graphs to the solver."""
from collections import defaultdict
from copy import deepcopy
from itertools import combinations
from scanner.authorization.graph import Graph
from scanner.authorization.rule import classify
from scanner.authorization.terms import both,eq
from choices import checks
from reserves import bound,member,query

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

def projection(p,roles,with_local=True):
    m=p.m
    graph=Graph(m,p.payment,['S','R'+str(p.slot),p.key],p.asset)
    graph.path.append(graph.predicate(p.condition))
    for role in roles:
        graph.basis('object',role,'asset observed in measured reserve partition and guarded redemption')
    if with_local and bound(m,p.asset):
        graph.basis('object',p.asset,'protocol supplies payout asset')
    for a,b in checks(m,p.condition):
        if with_local and p.asset in (a,b):
            selected=b if a==p.asset else a
            if bound(m,selected):
                graph.basis('object',selected,'payout requires this configured asset')
        role=b if a=='U' else a if b=='U' else None
        if role and bound(m,role):
            graph.basis('chooser',role,'caller identity required by payout path')
    return graph

def solve(graph,extra=()):
    ids=[graph.predicate(x) for x in extra]
    raw=deepcopy(graph.export())
    raw['path'].extend(ids)
    return dict(graph=raw,**classify(raw))

def compare_choices(p,roles):
    if p.asset not in {a for a,_ in p.m.inputs.values()}:
        return None
    joint={'c':list(dict.fromkeys([*p.computation['c'],*p.debit['c'],*p.payment['c']]))}
    graph=Graph(p.m,joint,[],p.asset)
    graph.choice_may_vary(joint,[p.asset])
    for condition in (member(p.asset,roles),('not',member(p.asset+'_other',roles)),('>',p.quantity,'0')):
        graph.path.append(graph.predicate(condition))
    raw=dict(graph.export(),decisions=[])
    return dict(graph=raw,**classify(raw))

def study_host(domains,pairs):
    classes=defaultdict(list)
    for d in domains:
        classes[d.slot].append(d)
    proofs=[d.evidence for d in domains]
    alternatives={d.other for d in domains}
    paired=[]
    decisions=[]
    for slot,group in classes.items():
        shapes={(d.roles,d.other) for d in group}
        if len(shapes)!=1 or slot in alternatives:
            for d in group:
                d.evidence['ambiguous']=True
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
        paired.append(dict(slot=slot,domains=roles,references=references))
        if not references:
            continue
        for p in candidates:
            if not computation_independent_of_asset(p) or any(not bound(p.m,r) for r in roles):
                continue
            g=projection(p,roles)
            main=solve(g)
            partition_only=solve(projection(p,roles,with_local=False))
            eligible=[solve(g,[eq(p.asset,r),fixed_distinct(roles)]) for r in roles]
            outside=[('not',member(p.asset,roles)),('>',p.quantity,'0')]
            other=solve(g,outside)
            caller_receives=solve(g,[*outside,eq(p.m.val(p.payment['to']),'U')])
            decisions.append(dict(entry=p.m.entry,charge=p.debit['at'],payment=p.payment['at'],calc=p.computation['at'],
                                  slot=slot,key=p.key,domains=roles,asset=p.asset,recipient=p.m.val(p.payment['to']),
                                  reading=p.m.sites[p.computation['i']]['reserve_args'],
                                  quantity_source=p.m.sites[p.debit['i']]['qty'],
                                  evaluations=[p.m.sites[e['i']]['value_id'] for e in (p.debit,p.payment)],
                                  joint_choice=compare_choices(p,roles),bases=g.provenance,
                                  main=main,without_local_asset=partition_only,allowed=eligible,outside_positive=other,to_caller=caller_receives))
    return proofs,paired,decisions

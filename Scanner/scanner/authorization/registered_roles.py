"""Recover a registered identity from its writer and trace the decision that consumes it."""
from collections import defaultdict
from copy import copy
from functools import lru_cache
import operator
import re

from .asset_choice import configured
from .graph import Graph
from .influence import derived
from .scalar_claim import caller_bindings
from .terms import TRUE, FALSE, path

ARITHMETIC = {'+': operator.add, '-': operator.sub, '*': operator.mul}
COMPARE = {'<': operator.lt, '<=': operator.le, '>': operator.gt,
           '>=': operator.ge, '==': operator.eq, '!=': operator.ne}


def registry_writers(models):
    writers = defaultdict(list)
    for m in models:
        for w in m.writes:
            slot = w['slot']
            if not re.fullmatch(r'mapping\(address => uint\d+\)', slot['type']):
                continue
            keys = slot['seg']
            if len(keys) != 1 or keys[0][0] != 'address' or w['op'] != 'set':
                continue
            if m.val(keys[0][1]) not in {a for a, _ in m.inputs.values()}:
                continue
            value = m.val(w.get('value'))
            roles = caller_bindings(m, m.guards_for(w))
            if roles and value not in ('0', 'missing'):
                writers[slot['id']].append(dict(entry=m.entry, site=w['at'], roles=roles))
    return writers


def children(term):
    match term:
        case ['index', base, key]: return (base, key)
        case ['field', base, _] | ['not', base] | ['length', base]: return (base,)
        case ['op', _, _, a, b, *_]: return (a, b)
        case ['choice', arms]: return tuple(v for v, _ in arms if v)
    return ()


class ReferenceUse:
    def __init__(self, m):
        self.m = m
        self.obs = m.references
        self.terms = self.obs['terms']
        self.effects = self.obs['effects']
        self.calls = {e['f']: e for e in m.effects if e['k']=='external_call'}
        self.tests = {int(k): v for k,v in self.obs['tests'].items()}
        self.version = tuple(int(x) for x in re.match(r'(\d+)\.(\d+)', m.compiler_version).groups())

    def roles(self, writers):
        for i, term in enumerate(self.terms[1:], 1):
            if term[0] != 'index':
                continue
            _, base, key = term
            root = self.terms[base]
            if root[0]=='state' and self.terms[key]==['caller'] and root[1] in writers:
                yield i, root[1]

    def parameter_paths(self, i, active=frozenset()):
        if not i or i in active:
            return
        term = self.terms[i]
        if term[0]=='arg':
            yield self.m.inputs[term[1]][0], ()
        elif term[0]=='external':
            e = self.calls.get(term[1])
            if e:
                info = self.effects[str(e['i'])]
                if info.get('mutability') in ('pure','view') and configured(self.m,e['target']):
                    for v in info['args']:
                        for param, guards in self.parameter_paths(v, active|{i}):
                            yield param, (*e['c'], *guards)
        elif term[0]=='choice':
            for v, route in term[1]:
                for param, guards in self.parameter_paths(v, active|{i}):
                    yield param, (*route, *guards)
        elif term[0]=='op':
            for v in children(term):
                yield from self.parameter_paths(v, active|{i})

    def specialize(self, cell, value):
        """Evaluate only typed expressions whose operands become known in this state."""
        @lru_cache(None)
        def evaluate(i):
            if i==cell:
                return value
            if not i:
                return None
            tag, *x = self.terms[i]
            if tag=='num':
                return int(x[0])
            if tag=='not':
                a=evaluate(x[0])
                return None if a is None else not a
            if tag!='op':
                return None
            op, dtype, a, b, *mode = x
            a=evaluate(a)
            if op=='||' and a is True or op=='&&' and a is False:
                return a
            b=evaluate(b)
            if a is None or b is None:
                return None
            if op in COMPARE:
                return COMPARE[op](a,b)
            if op in ('||','&&'):
                return a or b if op=='||' else a and b
            unsigned=re.fullmatch(r'uint(\d+)',dtype)
            if op in ARITHMETIC and unsigned:
                width=1 << int(unsigned[1])
                result=ARITHMETIC[op](a,b)
                if 0<=result<width or self.version<(0,8) or mode==[True]:
                    return result%width
                raise ArithmeticError('checked arithmetic reverts')
            return None
        return evaluate

    def implications(self, cell):
        @lru_cache(None)
        def depends(i):
            return bool(i) and (i==cell or any(depends(x) for x in children(self.terms[i])))
        return {k:v for k,v in self.tests.items() if depends(v)}

    def specialize_path(self, tests, cell, after=None):
        m=copy(self.m)
        m.guards=list(m.guards)
        observations=[]
        zero=self.specialize(cell,0)
        updated=self.specialize(cell,after['value']) if after else None
        for k,v in tests.items():
            later=after and self.obs['guardOrder'][str(k)]>after['seq']
            try:
                actual=(updated if later else zero)(v)
            except ArithmeticError:
                m.guards[k]=FALSE
                observations.append(dict(guard=k,outcome='revert'))
                continue
            if isinstance(actual,bool):
                passes=actual==m.ir['conds'][k]['yes']
                m.guards[k]=TRUE if passes else FALSE
                observations.append(dict(guard=k,outcome=passes))
        return m,observations

    def dispatches(self, cell, slot, writers):
        m=self.m
        tests=self.implications(cell)
        if not tests or any(w['slot']['id']==slot for w in m.writes):
            return
        specialized, outcomes=self.specialize_path(tests,cell)
        zero=self.specialize(cell,0)
        def checks_enrollment(i):
            term=self.terms[i]
            if term[0]=='op' and term[1] in COMPARE and cell in children(term):
                try:
                    return zero(i) is False
                except ArithmeticError:
                    return False
            return any(checks_enrollment(v) for v in children(term))
        gates={k for k,t in tests.items() if m.ir['conds'][k]['yes'] and checks_enrollment(t)}
        for e in m.own:
            if not gates.intersection((*e['c'],*m.root_end)):
                continue
            if e['k']!='external_call' or not configured(m,e['target']):
                continue
            info=self.effects.get(str(e['i']),{})
            if info.get('mutability') not in ('payable','nonpayable'):
                continue
            for arg in info['args']:
                for param,route in self.parameter_paths(arg):
                    required=set((*route,*e['c'],*m.root_end))
                    if not any(o['guard'] in required for o in outcomes):
                        continue
                    evidence=dict(registration=writers,default=0,checks=outcomes,route=sorted(set(route)),
                                  instruction=e['at'],input=param,compiler=m.compiler_version)
                    g=Graph(specialized,e,['R'+str(slot),m.val(e['target'])],param)
                    derived(g,e,'registered dispatch argument',[dict(role=param,term=arg)], [e['at']])
                    membership=f'R{slot}[U]'
                    g.path.extend(g.predicate(f) for f in [path(route),('=',membership,'0')])
                    g.designated('chooser','U','registered participant',('distinct',membership,'0'))
                    # Membership at the start of this path is zero. Other admissible
                    # principals can still cover the decision through a separate identity check.
                    for role in {v for w in writers for v in w['roles']}:
                        g.designated('chooser',role,'authenticated registry writer')
                    for role in caller_bindings(m,m.guards_for(e)):
                        g.designated('chooser',role,'required caller identity')
                    yield m,e,g,evidence

    def policy_routes(self, i, cell):
        # A nested policy lookup must actually supply the key of the destination write.
        if not i:
            return
        tag,*x=self.terms[i]
        if tag=='choice':
            for v,arms in x[0]:
                for table,route in self.policy_routes(v,cell):
                    yield table, (*arms,*route)
        elif tag=='field':
            yield from self.policy_routes(x[0],cell)
        elif tag=='index' and self.terms[x[0]][0]=='state':
            def options(key):
                if key==cell:
                    yield ()
                elif key and self.terms[key][0]=='choice':
                    for v,guards in self.terms[key][1]:
                        for r in options(v):
                            yield (*guards,*r)
            for route in options(x[1]):
                yield self.terms[x[0]][1],route

    def grants(self, cell, slot, writers):
        m=self.m
        stores=self.obs['stores']
        grants=[s for s in stores if s['ref']==cell]
        if len(grants)!=1:
            return
        grant,=grants
        assigned=self.terms[grant['value']] if grant['value'] else None
        if not assigned or assigned[0]!='num' or int(assigned[1])==0:
            return
        attest=[]
        caller=self.terms.index(['caller'])
        for call in m.effects:
            if call['k']!='external_call' or self.effects.get(str(call['i']),{}).get('target')!=caller:
                continue
            origin=f"return:frame:{call['f']}"
            for k in grant['c']:
                cond=m.ir['conds'][k]
                if cond.get('v') and origin in m.values[cond['v']].get('o',[]):
                    attest.append((call,k))
        if not attest:
            return
        specialized,outcomes=self.specialize_path(self.implications(cell),cell,{**grant,'value':int(assigned[1])})
        changes={(e['f'],tuple(e['at'])):e for e in m.writes if e.get('at')}
        for use in stores:
            term=self.terms[use['ref']]
            e=changes.get((use['f'],tuple(use['at'])))
            if use['seq']<=grant['seq'] or term[0]!='index' or not e:
                continue
            for table,route in self.policy_routes(term[2],cell):
                g=Graph(specialized,e,['R'+str(slot),'R'+str(table)],'U')
                derived(g,e,'caller attestation changes policy selection',[dict(role='U',origin='attestation receiver')],
                        [attest[0][0]['at'],grant['at'],use['at']])
                g.path.append(g.predicate(path((*grant['c'],*route))))
                for role in {v for w in writers for v in w['roles']}:
                    g.designated('chooser',role,'authenticated registry writer')
                yield m,e,g,dict(registration=writers,attestation=attest[0][0]['at'],grant=grant['at'],
                                 use=use['at'],route=sorted(set(route)),checks=outcomes,table=table)
                # One executable downstream use suffices. Keep looking if this path cannot complete.
                from .rule import classify
                if classify(g.export())['feasible']:
                    return


def decisions(models, mode):
    writers=registry_writers(models)
    if not writers:
        return
    for m in models:
        if not m.references.get('terms'):
            continue
        use=ReferenceUse(m)
        for cell,slot in use.roles(writers):
            method=use.grants if mode=='grant' else use.dispatches
            yield from method(cell,slot,writers[slot])

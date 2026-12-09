"""Structural experiment. The detector accepts only anonymous Solidity units and role bindings."""
import json
from pathlib import Path
import re
import subprocess
import sys

EXPERIMENTS = Path(__file__).resolve().parents[1]


def walk(node):
    if isinstance(node, list):
        for child in node:
            yield from walk(child)
    elif isinstance(node, dict) and 'nodeType' in node:
        yield node
        for child in node.values():
            yield from walk(child)


def symbol(node):
    if node.get('nodeType') == 'FunctionCallOptions':
        return symbol(node['expression'])
    return node.get('memberName') or node.get('name', '')


class Unit:
    def __init__(self, text, index):
        self.raw = text.encode()
        parsed = subprocess.run(['node', str(Path(__file__).with_name('parse.cjs'))],
                                input=self.raw, check=True, stdout=subprocess.PIPE)
        out = json.loads(parsed.stdout)
        self.mode = out['mode']
        self.compiler = out['compiler']
        self.missing = out['missing']
        self.index = index
        self.tree = out['ast']
        self.nodes = {n['id']: n for n in walk(self.tree) if 'id' in n}
        self.parents = {}
        self.contracts = {}
        for c in self.tree['nodes']:
            if c['nodeType'] == 'ContractDefinition':
                self.contracts[c['name']] = c
                for n in c['nodes']:
                    self.parents[n['id']] = c['name']

    def text(self, n):
        pos, size, _ = map(int, n['src'].split(':'))
        return self.raw[pos:pos + size].decode()

    def loc(self, n):
        return [self.index, self.raw.count(b'\n', 0, int(n['src'].split(':')[0])) + 1]

    def decl(self, n):
        return self.nodes.get(n.get('referencedDeclaration'), {})

    def family(self, c):
        return [self.nodes[i] for i in c.get('linearizedBaseContracts', [c['id']])]

    def functions(self, c):
        return [f for base in self.family(c) for f in base['nodes']
                if f['nodeType'] in ('ModifierDefinition', 'FunctionDefinition') and f.get('body')]

    def term(self, n, depth=0):
        if depth > 4:
            return None
        if self.text(n) == 'msg.sender':
            return 'sender'
        ref = self.decl(n)
        if ref.get('stateVariable') and ref['typeDescriptions']['typeString'] == 'address':
            return (self.parents[ref['id']], ref['name'])
        if n['nodeType'] == 'FunctionCall' and not n['arguments']:
            fn = self.decl(n['expression'])
            body = (fn.get('body') or {}).get('statements', [])
            if len(body) == 1 and body[0]['nodeType'] == 'Return' and not fn.get('modifiers'):
                return self.term(body[0]['expression'], depth + 1)

    def guard(self, fn, depth=0):
        if depth > 3:
            return
        for stmt in fn['body']['statements']:
            if stmt['nodeType'] == 'PlaceholderStatement':
                break
            expr = stmt.get('expression', {})
            condition = None
            if expr.get('nodeType') == 'FunctionCall':
                target = expr['expression']
                if target.get('typeDescriptions', {}).get('typeIdentifier','').startswith('t_function_require_'):
                    condition, op = expr['arguments'][0], '=='
                elif target['nodeType'] == 'Identifier' and self.decl(target).get('body'):
                    yield from self.guard(self.decl(target), depth + 1)
            if stmt['nodeType'] == 'IfStatement' and stmt['trueBody']['nodeType'] == 'RevertStatement':
                condition, op = stmt['condition'], '!='
            if condition and condition.get('operator') == op:
                terms = [self.term(condition[k]) for k in ('leftExpression','rightExpression')]
                if 'sender' in terms and any(isinstance(t, tuple) for t in terms):
                    yield next(t for t in terms if isinstance(t, tuple)), self.loc(condition)
            if any(n['nodeType'] in ('Return','PlaceholderStatement') for n in walk(stmt)):
                break

    def writes(self, fn):
        effects = []
        for n in walk(fn['body']):
            if n['nodeType'] == 'Assignment':
                lhs = n['leftHandSide']
            elif n['nodeType'] == 'UnaryOperation' and n['operator'] in ('++','--','delete'):
                lhs = n['subExpression']
            else:
                continue
            base = lhs
            while base['nodeType'] in ('MemberAccess','IndexAccess'):
                base = base.get('expression') or base['baseExpression']
            decl = self.decl(base)
            field = self.decl(lhs)
            if not (decl.get('stateVariable') or decl.get('storageLocation') == 'storage' or
                    (field and lhs['nodeType'] == 'MemberAccess' and decl.get('storageLocation') == 'memory')):
                continue
            effects.append({'field': self.text(lhs), 'where': self.loc(n),
                            'offset': int(n['src'].split(':')[0]),
                            'id': field.get('id', decl.get('id')), 'storage': bool(decl.get('stateVariable'))})
        return effects


def method_name(fn):
    return fn.get('name') or fn.get('kind', '')


def runtime(fn):
    return fn.get('kind') != 'constructor'


def identity_check(instances, sender, authority):
    names = {key: f'p{i}' for i, key in enumerate(instances)}
    principals = list(names.values())
    script = ['(set-logic QF_UF)', '(declare-sort Principal 0)']
    script += [f'(declare-const {v} Principal)' for v in principals]
    if len(principals)>1:
        script.append('(assert (distinct '+ ' '.join(principals) +'))')
    script += ['(check-sat)', f'(assert (= {names[sender]} {names[authority]}))', '(check-sat)']
    output = subprocess.check_output(['z3','-in'],input='\n'.join(script),text=True,timeout=10).split()
    return {'frame':output[0], 'frame_and_guard':output[1], 'smt2':script}


def inspect_prefix(source, packet, caller, target, operation, call_line, guard_line):
    """Reuse the bounded interpreter and candidate traversal on discovered locations."""
    from importlib.util import module_from_spec, spec_from_file_location
    spec = spec_from_file_location('paths244', EXPERIMENTS/'244-modifier-candidate-continuation/continuation.py')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    old = module.baseline
    p = old.Program(source, {'instances':packet['instances'], 'bindings':packet['edges']})
    for fid, site, dest, src, dst in p.external:
        if (src,dst,p.label(fid),p.line(site)) != (caller,target,operation,call_line):
            continue
        entries = [(i, path[fid]) for i in p.functions if p.public(i)
                   for path in [p.reachable(i)] if fid in path]
        for guard_fn, tail in p.reachable(dest).items():
            for guard, expr, polarity in p.checks[guard_fn]:
                if p.line(guard) != guard_line:
                    continue
                trials = old.try_prefixes(p,[{'entry_id':i} for i,_ in entries],src,fid,dest,guard,expr,polarity)
                for trial, (_, path) in zip(trials,entries,strict=True):
                    frames = [(f,s) for f,s,_ in path]+[(fid,site)]+[(f,s) for f,s,_ in tail]+[(guard_fn,guard)]
                    trial['conditional_path'] = module.summarize_path(p,frames)
                return trials
    return []


def surface(u, c):
    """Overapproximate sender-preserving code. Include inherited bodies, modifiers and typed helpers."""
    pending = [f for f in u.functions(c) if runtime(f)]
    seen = set()
    calls, unknown = [], []
    if u.mode == 'syntax':
        unknown.append({'what': 'syntax-only unit; imported helpers lack typed dispatch', 'where': u.loc(c)})
    while pending:
        fn = pending.pop()
        if fn['id'] in seen:
            continue
        seen.add(fn['id'])
        for n in walk(fn['body']):
            kind = n['nodeType']
            if kind == 'InlineAssembly':
                names = set(re.findall(r'\b(call|delegatecall|callcode|sstore|selfdestruct)\s*\(', u.text(n)))
                if names:
                    unknown.append({'what': 'assembly: '+','.join(sorted(names)), 'where': u.loc(n)})
            if kind != 'FunctionCall':
                continue
            e = n['expression']
            if e['nodeType'] == 'FunctionCallOptions':
                e = e['expression']
            ref = u.decl(e)
            if e['nodeType'] == 'Identifier' or (ref and u.contracts.get(u.parents.get(ref['id']),{}).get('contractKind') == 'library'):
                if ref.get('body'):
                    pending.append(ref)
                elif e.get('typeDescriptions',{}).get('typeString','').startswith('function (') and not ref:
                    # Builtins are declared by the compiler outside the source AST.
                    if 'internal' in e.get('typeDescriptions',{}).get('typeIdentifier',''):
                        unknown.append({'what':'unresolved function value','where':u.loc(n)})
            if e['nodeType'] != 'MemberAccess':
                continue
            name = symbol(e)
            if name in ('delegatecall','callcode') or (name == 'call' and
                    not (len(n['arguments']) == 1 and n['arguments'][0].get('kind') in ('string','hexString')
                         and n['arguments'][0].get('value') == '')):
                unknown.append({'what':'dynamic '+name, 'where':u.loc(n)})
            recv = e['expression']
            typ = recv.get('typeDescriptions',{}).get('typeString','')
            receiver = typ.removeprefix('contract ') if typ.startswith('contract ') else ''
            if u.mode == 'syntax' and recv['nodeType'] == 'FunctionCall':
                receiver = symbol(recv['expression'])
            calls.append({'name':name,'selector':ref.get('functionSelector'),'type':receiver,
                          'receiver':u.text(recv),'where':u.loc(n),'caller':method_name(fn),
                          'offset':int(n['src'].split(':')[0]),
                          'direct':any(s.get('expression',{}).get('id') == n['id']
                                       for s in fn['body']['statements']),
                          'fn_id':fn['id'], 'owner':u.parents.get(fn['id'])})
    return calls, unknown


def constructor_origins(u, contract, field, hosts):
    """Match immutable/constructor field <- returned struct member <- address(this)."""
    evidence = []
    for base in u.family(contract):
        for ctor in base['nodes']:
            if ctor.get('kind') != 'constructor' or not ctor.get('body'):
                continue
            origins = {}
            for stmt in ctor['body']['statements']:
                init = stmt.get('initialValue') or {}
                if init.get('nodeType') == 'FunctionCall' and len(stmt.get('declarations', [])) == 1:
                    call = init['expression']
                    if call['nodeType'] == 'MemberAccess' and 'msg.sender' in u.text(call['expression']):
                        origins[stmt['declarations'][0]['id']] = (symbol(call), u.loc(init))
                a = stmt.get('expression', {})
                if a.get('nodeType') != 'Assignment':
                    continue
                left, right = a['leftHandSide'], a['rightHandSide']
                d = u.decl(left)
                if (not d or (u.parents.get(d['id']), d['name']) != field or
                    d.get('mutability') != 'immutable' or right['nodeType'] != 'MemberAccess'):
                    continue
                origin = origins.get(right['expression'].get('referencedDeclaration'))
                if not origin:
                    continue
                for hu, host in hosts:
                    for f in host['nodes']:
                        if f.get('name') != origin[0] or not f.get('body'):
                            continue
                        returns = f['returnParameters']['parameters']
                        if len(returns) != 1:
                            continue
                        for s in f['body']['statements']:
                            assign = s.get('expression', {})
                            if assign.get('nodeType') != 'Assignment':
                                continue
                            if (hu.text(assign['rightHandSide']) == 'address(this)' and
                                hu.text(assign['leftHandSide']) == returns[0]['name']+'.'+right['memberName']):
                                evidence.append((host['name'],[origin[1],u.loc(a),hu.loc(assign)]))
    return evidence


def detect(packet):
    units = [Unit(src, i) for i, src in enumerate(packet['units'])]
    hosts = [(u,c) for u in units for c in u.contracts.values() if c['contractKind']=='contract']
    surfaces = {(u.index,c['name']):surface(u,c) for u,c in hosts}
    kinds = packet['instances']
    records = []
    alternatives_found = []
    for u, c in hosts:
        if u.mode != 'typed' or c.get('abstract'):
            continue
        # Enumerate at leaf implementations to avoid counting inherited methods multiple times.
        if any(c['id'] in other.get('linearizedBaseContracts',[])[1:] for other in u.contracts.values()):
            continue
        methods = u.functions(c)
        gated = []
        for f in methods:
            if f.get('visibility') not in ('public','external') or f.get('kind') != 'function':
                continue
            effects = u.writes(f)
            if not effects:
                continue
            for mod in f.get('modifiers',[]):
                impl = u.decl(mod['modifierName'])
                if impl.get('body'):
                    for field, guard_loc in u.guard(impl):
                        gated.append((f,effects,field,guard_loc))
        family = {v['name'] for v in u.family(c)}
        for f,effects,field,guard_loc in gated:
            roles = {kinds[dst]:('registered',[src,dst]) for src,decl,name,dst in packet['edges']
                     if kinds[src] == c['name'] and (decl,name) == field}
            for host_name, trace in constructor_origins(u,c,field,hosts):
                roles.setdefault(host_name, ('constructor-return',trace))
            for hu, host in hosts:
                if host['name'] == c['name']:
                    continue
                calls, unknown = surfaces[(hu.index,host['name'])]
                peers = [x for x in calls if x['type'] in family and any(
                    g['id'] != f['id'] and r == field and x['name']==g['name'] for g,_,r,_ in gated)]
                actual = [x for x in calls if x['type'] in family and x['name']==f['name']]
                role = roles.get(host['name'])
                # Require a real peer operation or an observed call. A role-like name is insufficient.
                if not (peers or role or actual):
                    continue
                bound_calls = []
                for x in actual:
                    for src, decl, name, dst in packet['edges']:
                        if (kinds[src]==host['name'] and kinds[dst]==c['name'] and decl==x['owner']
                                and name==x['receiver'] and x['direct']):
                            bound_calls.append((src,dst,x))
                conflicts = [(src,dst,x,allowed) for src,dst,x in bound_calls
                             for target,decl,name,allowed in packet['edges']
                             if target==dst and (decl,name)==field and allowed!=src]
                prefix = dict(target=c['name']+'.'+f['name'],entry=u.loc(f),checks=guard_loc,
                              required_field=list(field), effects=effects,authority_host=host['name'])
                if conflicts:
                    for src,dst,x,allowed in conflicts:
                        writer = hu.nodes[x['fn_id']]
                        writes_before = [w for w in hu.writes(writer) if w['offset']<x['offset']]
                        if not writes_before:
                            continue
                        alternatives = {w['field']:sorted({method_name(g) for g in hu.functions(host)
                            if runtime(g) and g['id']!=writer['id'] and any(
                                a['id']==w['id'] for a in hu.writes(g))}) for w in writes_before}
                        trials = inspect_prefix(packet['units'][u.index],packet,src,dst,
                                                host['name']+'.'+writer['name'],x['where'][1],guard_loc[1])
                        sole_entry = unique_transition(hu,host,writer,writes_before)
                        witnessed = any(t.get('rejected_at_target') for t in trials)
                        solver = identity_check(kinds,src,allowed)
                        direct = sole_entry and witnessed and solver['frame_and_guard']=='unsat'
                        records.append(dict(prefix, mechanism='bound_call_rejected', verdict='direct' if direct else 'candidate',
                            operation=host['name']+'.'+writer['name'],caller_effects=writes_before,
                            other_writers=alternatives,call=x['where'],sender=src,receiver=dst,required=allowed,
                            local_guard='incompatible_bound_principals', prefix_trials=trials,
                            solver=solver,
                            unique_transition_proved=sole_entry, prefix_witnessed=witnessed,
                            reason=('unique public transition reaches the incompatible guard' if direct else
                                    'remaining obligations: business prefix or unique transition')))
                    continue
                if actual or (roles and not role) or not peers:
                    continue
                executors = generic_executors(hu,host) if role and role[0]=='registered' else []
                if executors:
                    alternatives_found.append({'target':c['name']+'.'+f['name'],
                        'holder':host['name'],'ordinary_call_from_holder':executors})
                    continue
                # Also look for the selector outside the apparent receiver type. For syntax-only calls
                # retain every same-name call. Extra matches can only prevent a direct verdict.
                aliases = [x['where'] for x in calls if x['name']==f['name'] or
                           (x['selector'] and x['selector']==f.get('functionSelector'))]
                _, target_unknown = surfaces[(u.index,c['name'])]
                writers = {w['field']:sorted({method_name(g) for g in methods if runtime(g) and g!=f
                           and any(v['id']==w['id'] for v in u.writes(g))}) for w in effects}
                obligations = []
                if not role:
                    obligations.append('authority instance unbound; peer forwards are type-level evidence')
                if role and role[0]=='constructor-return':
                    obligations.append('constructor-provider wiring conditional on this factory/implementation pair')
                if role and role[0]=='registered':
                    protected, holder = role[1]
                    linked = any((a,d,n,b)==(holder,x['owner'],x['receiver'],protected)
                                 for a,d,n,b in packet['edges'] for x in peers)
                    if not linked:
                        obligations.append('peer forwarding receiver is type-compatible but not instance-bound')
                if aliases:
                    obligations.append('matching call or selector on another receiver')
                if unknown or target_unknown:
                    obligations.append('unresolved/dynamic sender-preserving code or assembly')
                if not all(w['storage'] for w in effects) or any(writers.values()):
                    obligations.append('equivalent state updates not closed')
                if any(e['kind'] in ('fallback','receive') for e in methods if 'kind' in e):
                    obligations.append('fallback/receive requires forwarding review')
                if len(f['modifiers'])!=1 or any(n['nodeType'] in ('IfStatement','RevertStatement','FunctionCall')
                                                for n in walk(f['body'])):
                    obligations.append('business preconditions not witnessed')
                # Direct scope: simple isolated state transition only. More involved aliasing, indirect
                # internal callers, library storage writes and opaque dispatch are proof obligations.
                if not simple_effect(u,c,f,effects,methods):
                    obligations.append('unique executable effect not proved in supported fragment')
                if not closed_forwarder(hu,host):
                    obligations.append('holder outside the complete forwarding proof fragment')
                records.append(dict(prefix,mechanism='missing_forward',verdict='candidate' if obligations else 'direct',
                    binding=role,peer_calls=[(x['name'],x['where']) for x in peers],other_writers=writers,
                    alternative_selector_sites=aliases,host_unknown=unknown,target_unknown=target_unknown,
                    obligations=obligations))
    return {'units':[{'unit':u.index,'mode':u.mode,'compiler':u.compiler,'errors':u.missing} for u in units],
            'records':records,'generic_alternatives':alternatives_found}


def generic_executors(u,host):
    """Prove an ordinary CALL with freely selected target and complete calldata."""
    found=[]
    if u.mode!='typed':
        return found
    for fn in u.functions(host):
        if fn.get('visibility') not in ('public','external') or fn.get('modifiers') or fn.get('virtual'):
            continue
        stmts=fn['body']['statements']
        if len(stmts) not in (1,2):
            continue
        stmt=stmts[0]
        call=stmt.get('initialValue') or stmt.get('expression') or {}
        e=call.get('expression',{})
        if call.get('nodeType')!='FunctionCall' or e.get('memberName')!='call' or len(call['arguments'])!=1:
            continue
        params={p['id']:p['typeDescriptions']['typeString'] for p in fn['parameters']['parameters']}
        address=params.get(e['expression'].get('referencedDeclaration'))
        data=params.get(call['arguments'][0].get('referencedDeclaration'),'')
        if address not in ('address','address payable') or data.split(' ')[0]!='bytes':
            continue
        if len(stmts)==2:
            check=stmts[1].get('expression',{})
            decls=stmt.get('declarations',[])
            if (not decls or not decls[0] or symbol(check.get('expression',{}))!='require' or
                not check.get('arguments') or check['arguments'][0].get('referencedDeclaration')!=decls[0]['id']):
                continue
        found.append({'method':fn['name'],'where':u.loc(call)})
    return found


def simple_effect(u,c,f,effects,methods):
    if len(effects)!=1 or not effects[0]['storage']:
        return False
    body = f['body']['statements']
    if len(body)!=1:
        return False
    expr = body[0].get('expression',{})
    lhs, rhs = expr.get('leftHandSide',{}), expr.get('rightHandSide',{})
    if (expr.get('operator')!='=' or lhs.get('nodeType')!='Identifier' or
            rhs.get('nodeType')!='Literal' or rhs.get('kind')!='bool'):
        return False
    field=u.decl(lhs)
    if field.get('value') or rhs['value']!='true' or not field.get('stateVariable'):
        return False
    if any(u.writes(g) and any(w['id']==field['id'] for w in u.writes(g))
           for g in methods if not runtime(g)):
        return False
    # Narrow enough to exclude virtual hooks, storage aliasing and privileged self-calls.
    for g in methods:
        if not runtime(g) or g['id']==f['id']:
            continue
        if g['nodeType']=='ModifierDefinition':
            stmts = g['body']['statements']
            call = stmts[0].get('expression',{}) if len(stmts)==2 else {}
            if (len(stmts)==2 and stmts[1]['nodeType']=='PlaceholderStatement' and
                call.get('nodeType')=='FunctionCall' and symbol(call['expression'])=='require' and
                len(call['arguments'])==1 and call['arguments'][0].get('operator')=='==' and
                all(x['nodeType'] in ('BinaryOperation','MemberAccess','Identifier')
                    for x in walk(call['arguments'][0]))):
                continue
            return False
        for n in walk(g['body']):
            if n['nodeType'] in ('InlineAssembly','TryStatement','NewExpression'):
                return False
            if n['nodeType']=='FunctionCall' and g.get('stateMutability') not in ('view','pure'):
                return False
            if u.decl(n).get('id')==f['id']:
                return False
    return True


def closed_forwarder(u,c):
    """Complete subset: exposed owner code contains only fixed, typed external calls."""
    if u.mode!='typed' or c.get('baseContracts'):
        return False
    for g in u.functions(c):
        if not runtime(g):
            continue
        if g.get('modifiers') or g.get('kind')!='function':
            return False
        for stmt in g['body']['statements']:
            call = stmt.get('expression',{})
            if stmt['nodeType']!='ExpressionStatement' or call.get('nodeType')!='FunctionCall':
                return False
            e = call['expression']
            if (e['nodeType']!='MemberAccess' or not u.decl(e).get('functionSelector') or
                e['expression']['nodeType']!='Identifier' or
                any(x['nodeType'] not in ('Identifier','Literal') for x in call['arguments'])):
                return False
    return True


def unique_transition(u,c,fn,writes):
    """Certificate for a single public state change followed by a compulsory external call."""
    if c.get('baseContracts') or fn.get('modifiers') or len(writes)!=1:
        return False
    if [g['id'] for g in u.functions(c) if runtime(g)] != [fn['id']]:
        return False
    stmts = fn['body']['statements']
    if len(stmts)!=2 or fn.get('visibility') not in ('external','public'):
        return False
    assignment = stmts[0].get('expression',{})
    field = u.decl(assignment.get('leftHandSide',{}))
    return (assignment.get('operator')=='=' and field.get('stateVariable') and
            field.get('typeDescriptions',{}).get('typeString')=='bool' and
            assignment.get('rightHandSide',{}).get('value')=='true' and not field.get('value') and
            not any(w['id']==field['id'] for g in u.functions(c) if not runtime(g) for w in u.writes(g)))


if __name__=='__main__':
    print(json.dumps(detect(json.load(sys.stdin))))

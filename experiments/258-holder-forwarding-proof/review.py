"""Offline review of missing-forward candidates in a fixed instance configuration."""
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


old = load('review255', HERE.parent / '255-call-identity-final-review/review.py')
base = old.base
walk = base.walk


def boolean(u, expr):
    negated = expr.get('operator') == '!'
    var = expr['subExpression'] if negated else expr
    decl = u.decl(var)
    if var['nodeType'] == 'Identifier' and decl.get('stateVariable') and decl['typeDescriptions']['typeString'] == 'bool':
        return decl['id'], not negated


def runtime_surface(u, host):
    """Overapproximate all runtime code, including overrides, modifiers and free/library helpers."""
    pending = [f for f in u.functions(host) if base.runtime(f)]
    seen = {}
    sites = []
    gaps = []
    # Explicit allowlist of call-free compiler intrinsics. Unrecognized call kinds are opaque.
    pure = {'require', 'assert', 'revert', 'event', 'error', 'keccak256', 'metatype',
            'abiencode', 'abiencodepacked', 'abiencodecall', 'abiencodewithselector',
            'abiencodewithsignature', 'abidecode', 'arraypush', 'arraypop', 'blockhash',
            'addmod', 'mulmod', 'wrap', 'unwrap', 'bytesconcat', 'stringconcat'}
    while pending:
        fn = pending.pop()
        if fn['id'] in seen:
            continue
        seen[fn['id']] = fn
        # A library helper can have its own modifiers outside the host hierarchy.
        for invocation in fn.get('modifiers', []):
            modifier = u.decl(invocation['modifierName'])
            if modifier.get('body'):
                pending.append(modifier)
            else:
                gaps.append([u.loc(invocation), 'unresolved modifier'])
        # Modifier arguments execute in the same frame as the function body.
        for n in walk([fn['body'], *fn.get('modifiers', [])]):
            if n['nodeType'] == 'InlineAssembly':
                yul = n.get('AST', {})
                ops = {x['functionName']['name'] for x in walk(yul) if x['nodeType'] == 'YulFunctionCall'}
                unsafe = ops & {'call', 'callcode', 'delegatecall', 'sstore', 'selfdestruct', 'verbatim'}
                if not yul or unsafe or any(s.startswith('verbatim') for s in ops):
                    gaps.append([u.loc(n), 'opaque assembly', sorted(unsafe)])
                continue
            if n['nodeType'] != 'FunctionCall' or n.get('kind') in ('typeConversion', 'structConstructorCall'):
                continue
            e = n['expression']
            if e['nodeType'] == 'FunctionCallOptions':
                e = e['expression']
            kind = e['typeDescriptions']['typeIdentifier'].split('$')[0].split('_')
            kind = kind[2] if len(kind) > 2 and kind[:2] == ['t', 'function'] else ''
            decl = u.decl(e)
            if kind in pure:
                continue
            if kind == 'objectcreation':
                typ = e.get('typeName', {})
                if typ.get('nodeType') == 'ArrayTypeName' or typ.get('name') in ('string', 'bytes'):
                    continue
            if kind == 'internal' and decl.get('body'):
                pending.append(decl)
                continue
            recv = e.get('expression', {})
            site = dict(function=fn['name'], where=u.loc(n), receiver=u.text(recv) if recv else '',
                        receiver_id=recv.get('referencedDeclaration'), kind=kind)
            owner = u.contracts.get(u.parents.get(decl.get('id')), {})
            if kind == 'external' and owner.get('contractKind') == 'library':
                gaps.append([u.loc(n), 'external library dispatch in caller context'])
                continue
            if kind == 'external' and e['nodeType'] == 'MemberAccess' and decl.get('functionSelector'):
                sites.append(dict(site, selector=decl['functionSelector'], method=decl['name']))
            elif kind in ('barecall', 'send', 'transfer'):
                args = n['arguments']
                if kind != 'barecall':
                    sites.append(dict(site, selector='', method=kind))
                elif len(args) == 1 and args[0].get('kind') in ('string','hexString','unicodeString'):
                    sites.append(dict(site, selector=args[0]['hexValue'][:8], method='call'))
                else:
                    gaps.append([u.loc(n), 'nonliteral CALL data'])
            elif kind == 'barestaticcall':
                sites.append(dict(site, selector=None, method='staticcall'))
            else:
                gaps.append([u.loc(n), 'unresolved dispatch', kind, u.text(e)])
    return list(seen.values()), sites, gaps


def forwarding(u, host, target, selector, packet, holder, protected):
    methods, sites, gaps = runtime_surface(u, host)
    for site in sites:
        decl = u.nodes.get(site.pop('receiver_id'), {})
        bound = [dst for src, owner, name, dst in packet['edges']
                 if src == holder and u.parents.get(decl.get('id')) == owner and decl.get('name') == name]
        site['bound_receiver'] = bound[0] if len(bound) == 1 else None
        if site['method'] == 'staticcall':
            site['decision'] = 'read-only frame'
        elif site['selector'] != selector:
            site['decision'] = 'different selector'
        elif site['receiver'] == 'this' and holder != protected:
            site['decision'] = 'self call on distinct holder'
        elif decl.get('mutability') == 'immutable' and bound and protected not in bound:
            site['decision'] = 'distinct immutable receiver'
        else:
            site['decision'] = 'possible target call'
            gaps.append([site['where'], site['decision']])
    return dict(holder=host['name'], target=target, selector=selector, bodies=len(methods),
                bases=[b['name'] for b in u.family(host)], sites=sites, gaps=gaps)


def transition(u, contract, fn):
    """Recognize conjunctive Boolean phase requirements followed by one Boolean write."""
    ss = fn['body']['statements']
    if not ss:
        return
    write = ss[-1].get('expression', {})
    field = u.decl(write.get('leftHandSide', {}))
    rhs = write.get('rightHandSide', {})
    if (write.get('operator') != '=' or not field.get('stateVariable') or
            field['typeDescriptions']['typeString'] != 'bool' or rhs.get('kind') != 'bool'):
        return
    required = {}
    for stmt in ss[:-1]:
        call = stmt.get('expression', {})
        if call.get('nodeType') != 'FunctionCall' or not old.interp.builtin_require(call):
            return
        test = boolean(u, call['arguments'][0])
        if not test or (test[0] in required and required[test[0]] != test[1]):
            return
        required[test[0]] = test[1]
    new = rhs['value'] == 'true'
    if required.get(field['id'], not new) == new:
        return
    required[field['id']] = not new
    methods, _, gaps = runtime_surface(u, contract)
    writers = []
    for method in methods:
        for n in walk([method['body'], *method.get('modifiers', [])]):
            lhs = n.get('leftHandSide', {})
            if n.get('operator') in ('delete','++','--'):
                lhs = n['subExpression']
            if lhs.get('referencedDeclaration') == field['id']:
                writers.append([method['name'], u.loc(n)])
            elif lhs.get('nodeType')=='TupleExpression' and any(
                    x.get('referencedDeclaration')==field['id'] for x in walk(lhs)):
                gaps.append([u.loc(n), 'tuple writes the target field'])
            if n['nodeType'] == 'InlineAssembly':
                # Arbitrary storage alias construction can bypass declaration-based writes.
                gaps.append([u.loc(n), 'assembly in target storage context'])
            if n.get('referencedDeclaration') == fn['id']:
                gaps.append([u.loc(n), 'another route into guarded function'])
    if any(f.get('kind') in ('receive','fallback') for f in methods):
        gaps.append('nonstandard dispatch on protected target')
    return dict(field=field['name'], write=u.loc(write), writers=writers, gaps=gaps), required


def phase_producers(u, contract, field_id, value, peers):
    """Find peer operations with a literal write of this phase value; verify by interpretation."""
    for f in u.functions(contract):
        if not f.get('functionSelector') or f['name'] not in peers:
            continue
        for n in walk(f['body']):
            if n.get('operator') != '=' or u.decl(n['leftHandSide']).get('id') != field_id:
                continue
            rhs = n['rightHandSide']
            if rhs.get('kind') == 'bool' and (rhs['value'] == 'true') == value:
                yield f, u.loc(n)
                break


class NormalPrefix(old.interp.Prefix):
    """Interpret completion of one ordinary public peer operation under recorded assumptions."""
    def value(self, key, node):
        if key in self.state:
            return self.state[key]
        declaration = self.p.nodes.get(node.get('referencedDeclaration'), {})
        if declaration.get('stateVariable') and node['typeDescriptions']['typeString'] == 'bool':
            self.reads.setdefault(key, False)
            return False
        if self.initializing and declaration.get('stateVariable') and node['typeDescriptions']['typeString']=='address':
            return 0
        raise old.interp.Unsupported('unmodeled storage '+key)

    def invoke(self, fid, args):
        contract = self.p.graph['instances'][self.instance]
        family = self.p.types[contract]['linearizedBaseContracts']
        if any(fid in f.get('baseFunctions', []) for i in family for f in self.p.nodes[i]['nodes']):
            raise old.interp.Unsupported('virtual call requires further resolution')
        return super().invoke(fid, args)

    def statement(self, n):
        e = n.get('expression', {})
        callee = e.get('expression', {})
        receiver = callee.get('expression', {})
        ref = receiver.get('referencedDeclaration')
        decl = self.p.nodes.get(ref, {})
        # Summarize an ignored return only when the recipient is an unbound external
        # contract field. A successful, non-reentrant external return is an explicit
        # environmental premise. A call to an already bound instance must be interpreted.
        if (n['nodeType']=='ExpressionStatement' and e.get('nodeType')=='FunctionCall'
                and callee.get('nodeType')=='MemberAccess' and decl.get('stateVariable')
                and decl['typeDescriptions']['typeString'].startswith('contract ')
                and self.p.nodes.get(callee.get('referencedDeclaration'), {}).get('functionSelector')
                and not self.p.bound_field(self.instance, ref)):
            for arg in e['arguments']:
                self.expr(arg)
            self.open_calls.append(self.p.text(e))
            return
        return super().statement(n)

    def expr(self, node):
        if (node['nodeType']=='FunctionCall' and old.interp.builtin_require(node)
                and any(x['nodeType']!='Literal' for x in node['arguments'][1:])):
            raise old.interp.Unsupported('nonliteral require diagnostic')
        if self.p.text(node) == 'tx.origin':
            return self.origin
        return super().expr(node)


def seed_phase_projection(program, run, packet, instances):
    """Seed simple constructor assignments for an existing phase, prior to applying bindings."""
    for instance in instances:
        run.instance = instance
        kind = packet['instances'][instance]
        for base_id in reversed(program.types[kind]['linearizedBaseContracts']):
            for ctor in program.nodes[base_id]['nodes']:
                if ctor.get('kind') != 'constructor':
                    continue
                for statement in ctor['body']['statements']:
                    expr = statement.get('expression', {})
                    lhs = expr.get('leftHandSide', {})
                    rhs = expr.get('rightHandSide', {})
                    field = program.nodes.get(lhs.get('referencedDeclaration'), {})
                    const = program.nodes.get(rhs.get('referencedDeclaration'), {})
                    scalar = field.get('typeDescriptions', {}).get('typeString') in ('bool', 'uint256', 'address')
                    if (expr.get('operator') == '=' and lhs.get('nodeType') == 'Identifier'
                            and scalar and (rhs.get('nodeType') == 'Literal' or const.get('constant'))):
                        run.expr(expr)
                    if expr.get('nodeType') != 'FunctionCall':
                        continue
                    helper = expr['expression'].get('referencedDeclaration')
                    args = expr['arguments']
                    if (helper in program.functions and len(args) == 1
                            and args[0]['nodeType'] == 'FunctionCall'
                            and args[0]['expression'].get('referencedDeclaration') in program.functions):
                        run.expr(expr)


def witness_phase(packet, v, host, u, contract, producer, protected, holder, phase, target_fn, flag):
    if u.index != v.index:
        return {'passed': False, 'reason': 'multi-unit witness unsupported'}
    failures = []
    for call in base.surface(v, host)[0]:
        if call['selector'] != producer['functionSelector'] or not call['direct'] or call['type'] not in {
                c['name'] for c in u.family(contract)}:
            continue
        ast_call = next((n for n in walk(v.nodes[call['fn_id']]['body'])
                         if n['nodeType']=='FunctionCall' and int(old.slot(n))==call['offset']), None)
        if not ast_call:
            continue
        field = v.decl(ast_call['expression'].get('expression', {}))
        if not field.get('stateVariable'):
            continue
        receiver_edge = [holder, v.parents[field['id']], field['name'], protected]
        fixed = [x for x in packet['edges'] if x[:3] == receiver_edge[:3]]
        if fixed and receiver_edge not in fixed:
            continue
        edges = list(packet['edges'])
        assumptions = []
        if not fixed:
            edges.append(receiver_edge)
            assumptions.append(receiver_edge)
        program = old.interp.Program(packet['units'][u.index], {
            'instances': packet['instances'], 'bindings': edges})
        for entry, site, callee, sender, receiver in program.external:
            if (sender,receiver,program.line(site)) != (holder,protected,call['where'][1]):
                continue
            if not program.public(entry) or program.functions[callee].get('functionSelector') != producer['functionSelector']:
                continue
            signer = 'phase:signer'
            run = NormalPrefix(program,-1,0,1,signer)
            run.initializing = True
            run.origin = signer
            run.open_calls = []
            try:
                # Pick the deployment signer for unbound constructor owners; use
                # concrete inherited constructor assignments for pause/lock state.
                seed_phase_projection(program, run, packet, (holder, protected))
                run.initializing = False
                for src, _, field_name, dst in edges:
                    run.state[src+'.'+field_name] = dst
                initial_projection = dict(run.state)
                run.instance = holder
                params=program.functions[entry]['parameters']['parameters']
                if not all(d['typeDescriptions']['typeString'].startswith('uint') for d in params):
                    raise old.interp.Unsupported('unsupported wrapper args')
                run.invoke(entry,[1]*len(params))
                if program.label(callee) not in run.trace:
                    continue
                actual = {}
                for name in phase:
                    fields = [d for i in program.types[contract['name']]['linearizedBaseContracts']
                              for d in program.nodes[i]['nodes'] if d.get('stateVariable') and d['name']==name]
                    if len(fields)!=1:
                        raise old.interp.Unsupported('ambiguous field')
                    initial = fields[0].get('value')
                    if initial and initial.get('kind')!='bool':
                        raise old.interp.Unsupported('nonliteral phase initializer')
                    actual[name] = run.state.get(protected+'.'+name, bool(initial and initial['value']=='true'))
                if actual != phase:
                    continue
                # Counterfactual: run the protected operation as the registered holder
                # in the very same state. This separately checks that its own modifiers
                # and business predicates would actually permit the intended effect.
                methods = [fid for fid, f in program.functions.items()
                           if f.get('functionSelector') == target_fn['functionSelector']
                           and program.owner[fid] == u.parents[target_fn['id']]]
                if len(methods) != 1 or target_fn['parameters']['parameters']:
                    raise old.interp.Unsupported('unmodeled target entry')
                preceding_trace = list(run.trace)
                open_count = len(run.open_calls)
                run.external_call(methods[0], [], protected)
                if (run.state.get(protected+'.'+flag) == (not phase[flag]) and
                        len(run.open_calls)==open_count):
                    return dict(passed=True, entry=program.label(entry), args=[1]*len(params),
                                modeled_signer=signer, assumed_receiver_edges=assumptions,
                                initial_projection=initial_projection, default_reads=run.reads,
                                external_normal_returns=run.open_calls, trace=preceding_trace, poststate=actual,
                                counterfactual=dict(sender=holder, effect={flag:not phase[flag]},
                                                    trace=run.trace[len(preceding_trace):]))
            except (old.interp.Unsupported, old.interp.Rejected) as exc:
                failures.append(str(exc) or 'preceding operation rejected')
    return dict(passed=False, reasons=failures)


def certify(packet, units, r):
    if r['mechanism'] != 'missing_forward' or not r.get('binding') or r['binding'][0] != 'registered':
        return
    u = units[r['entry'][0]]
    target = u.contracts[r['target'].split('.')[0]]
    hosts = [(v,c) for v in units for c in v.contracts.values() if c['name'] == r['authority_host']]
    if (u.mode != 'typed' or len(hosts) != 1 or hosts[0][0].mode != 'typed'
            or sum(target['name'] in v.contracts for v in units) != 1):
        return
    matches = [f for f in u.functions(target) if u.loc(f) == r['entry']
               and f['name'] == r['target'].split('.')[-1]]
    if len(matches) != 1:
        return
    fn = matches[0]
    if not fn.get('functionSelector'):
        return
    protected, holder = r['binding'][1]
    if protected == holder:
        return
    v, host = hosts[0]
    proof = forwarding(v, host, r['target'], fn['functionSelector'], packet, holder, protected)
    out = dict(forwarding=proof, blockers=[])
    if proof['gaps']:
        out['blockers'].append('unresolved holder calls')
    if not old.mandatory_guard(u,r):
        out['blockers'].append('required identity guard not proved mandatory')
    transition_result = transition(u,target,fn)
    if not transition_result:
        out['blockers'].append('unmodeled effect or guard')
        return out
    effect, needed = transition_result
    out['effect'] = effect
    if effect['gaps'] or len(effect['writers']) != 1 or effect['writers'][0][1] != effect['write']:
        out['blockers'].append('other or unresolved effect route')
    peers = {name for name,_ in r['peer_calls']}
    phase = {u.nodes[i]['name']: val for i,val in needed.items()}
    producers = []
    # One independent phase flag is supported. Multiple postconditions would need
    # a joint witness; separate producer summaries cannot establish their conjunction.
    others = [i for i in needed if u.nodes[i]['name'] != effect['field']]
    if len(others) != 1:
        out['blockers'].append('phase outside supported transition')
    else:
        other = others[0]
        for producer, position in phase_producers(u, target, other, needed[other], peers):
            witness = witness_phase(packet, v, host, u, target, producer, protected, holder,
                                    phase, fn, effect['field'])
            producers.append(dict(producer=producer['name'], phase_write=position))
            out['phase_witness'] = witness
            if witness.get('passed'):
                break
        else:
            out['blockers'].append('preceding stage or authorized target execution not witnessed')
    out['phase'] = dict(prestate=phase, on_normal_return=producers, deployment_history='unverified')
    return out


def analyze(packet):
    result = old.analyze(packet)
    units = [base.Unit(s,i) for i,s in enumerate(packet['units'])]
    for row in result['records']:
        proof = certify(packet, units, row)
        if proof is None:
            continue
        row['previous_verdict'] = row['verdict']
        row['final_review'] = proof
        if proof['blockers'] and row['verdict']=='candidate':
            row['reason'] = proof['blockers']
        if not proof['blockers']:
            row['verdict'] = 'direct'
            row['reason'] = 'given business phase and fixed owner: no holder call can commit the unique protected transition'
    return result


if __name__ == '__main__':
    print(json.dumps(analyze(json.load(sys.stdin))))

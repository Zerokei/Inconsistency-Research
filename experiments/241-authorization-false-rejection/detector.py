"""Source-only evidence mining. The process receives one anonymous packet on stdin."""
import collections
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path


def walk(node):
    if isinstance(node, list):
        for child in node:
            yield from walk(child)
    elif isinstance(node, dict) and 'nodeType' in node:
        yield node
        for child in node.values():
            yield from walk(child)


def words(name):
    return re.findall(r'[a-z]+', re.sub(r'([a-z])([A-Z])', r'\1 \2', name).lower())


def call_name(call):
    e = call.get('expression', {})
    return e.get('memberName', e.get('name', ''))


def builtin_require(call):
    return call['expression'].get('typeDescriptions', {}).get('typeIdentifier','').startswith('t_function_require_')


def revert_only(stmt):
    if stmt['nodeType'] == 'Block':
        return len(stmt['statements']) == 1 and revert_only(stmt['statements'][0])
    return stmt['nodeType'] == 'RevertStatement' or call_name(stmt.get('expression', {})) == 'revert'


class Program:
    def __init__(self, source, graph):
        self.raw = source.encode()
        self.lines = source.splitlines()
        compiled = subprocess.run(['node', str(Path(__file__).with_name('compile.cjs'))],
                                  input=self.raw, capture_output=True)
        if compiled.returncode:
            raise ValueError(compiled.stderr.decode())
        result = json.loads(compiled.stdout)
        self.compiler = result['compiler']
        tree = result['ast']
        self.nodes = {n['id']: n for n in walk(tree) if 'id' in n}
        self.types = {c['name']: c for c in tree['nodes'] if c['nodeType'] == 'ContractDefinition'}
        self.functions = {}
        self.owner = {}
        for name, contract in self.types.items():
            for n in contract['nodes']:
                self.owner[n['id']] = name
                if n['nodeType'] in ('FunctionDefinition', 'ModifierDefinition') and n.get('body'):
                    self.functions[n['id']] = n
        self.graph = graph
        self.internal = collections.defaultdict(list)
        self.external = []
        self.checks = collections.defaultdict(list)
        for fid, fn in self.functions.items():
            for n in walk(fn['body']):
                t = n['nodeType']
                if t == 'FunctionCall':
                    e = n['expression']
                    ref = e.get('referencedDeclaration')
                    if ref in self.functions and (e['nodeType'] == 'Identifier' or
                            self.types[self.owner[ref]]['contractKind'] == 'library'):
                        self.internal[fid].append((ref, n))
                    if e['nodeType'] == 'MemberAccess':
                        raw_receiver = e['expression'].get('referencedDeclaration')
                        for origin, field_owner, field, target in graph['bindings']:
                            if (raw_receiver in self.nodes and self.owner.get(raw_receiver) == field_owner
                                    and self.nodes[raw_receiver].get('name') == field
                                    and self.owner[fid] == graph['instances'][origin]):
                                method = self.method(graph['instances'][target], ref)
                                if method is not None:
                                    self.external.append((fid, n, method, origin, target))
                    if builtin_require(n):
                        self.checks[fid].append((n, n['arguments'][0], True))
                elif t == 'IfStatement' and revert_only(n['trueBody']):
                    self.checks[fid].append((n, n['condition'], False))
            for mod in fn.get('modifiers', []):
                ref = mod['modifierName'].get('referencedDeclaration')
                if ref in self.functions:
                    self.internal[fid].append((ref, mod))

    def method(self, contract_name, ref):
        if ref not in self.nodes or contract_name not in self.types:
            return None
        selector = self.nodes[ref].get('functionSelector')
        if not selector:
            return None
        for base in self.types[contract_name]['linearizedBaseContracts']:
            for m in self.nodes[base]['nodes']:
                if m.get('functionSelector') == selector and m['id'] in self.functions:
                    return m['id']
        return None

    def text(self, n):
        start, length, _ = map(int, n['src'].split(':'))
        return self.raw[start:start + length].decode()

    def line(self, n):
        return self.raw.count(b'\n', 0, int(n['src'].split(':')[0])) + 1

    def label(self, fid):
        return self.owner[fid] + '.' + self.functions[fid]['name']

    def comments(self, start, end):
        return [(i, self.lines[i-1].strip()) for i in range(max(1,start), min(end,len(self.lines))+1)
                if self.lines[i-1].lstrip().startswith(('//', '*', '/*'))]

    def auth(self, expr, seen=frozenset()):
        for n in walk(expr):
            if n.get('memberName') == 'sender' and n.get('expression', {}).get('name') == 'msg':
                return True
            if n['nodeType'] == 'FunctionCall':
                # Broad candidate gate; role-like names alone never establish permission.
                if set(words(call_name(n))) & {'owner','approved','authorized','role','sender','operator'}:
                    return True
                ref = n['expression'].get('referencedDeclaration')
                if ref in self.functions and ref not in seen and len(seen) < 3:
                    if self.auth(self.functions[ref]['body'], seen | {ref}):
                        return True
        return False

    def reachable(self, start):
        paths = {start: []}
        queue = collections.deque([start])
        while queue:
            fid = queue.popleft()
            for dest, site in self.internal[fid]:
                if dest not in paths:
                    paths[dest] = [*paths[fid], (fid, site, dest)]
                    queue.append(dest)
        return paths

    def public(self, fid):
        f = self.functions[fid]
        return f.get('kind') == 'function' and f.get('visibility') in ('public','external')

    def path_info(self, path):
        return [dict(caller=self.label(fid), line=self.line(site), callee=self.label(dest))
                for fid, site, dest in path]

    def bound_field(self, instance, field_id):
        values = [target for origin, c, field, target in self.graph['bindings']
                  if origin == instance and self.owner.get(field_id) == c and self.nodes[field_id]['name'] == field]
        return values[0] if len(values) == 1 else None


class Unsupported(Exception):
    pass


class Rejected(Exception):
    pass


class Returned(Exception):
    pass


class AtGuard(Exception):
    pass


# Witness interpreter for a bounded fragment. No arbitrary Boolean for an unsupported
# branch or external call. Values chosen for initial storage are retained in the receipt.
class Prefix:
    def __init__(self, program, guard, uint, timestamp, subject):
        self.p = program
        self.guard = guard
        self.uint = uint
        self.now = timestamp
        self.subject = subject
        self.reads = {}
        self.trace = []
        self.env = {}
        self.depth = 0
        self.instance = 'entry'
        self.state = {}
        self.address_maps = []
        self.balance = 2**128

    def expr(self, n):
        t = n['nodeType']
        if t == 'TupleExpression' and len(n['components']) == 1:
            return self.expr(n['components'][0])
        if t == 'UnaryOperation' and n['operator'] == '!':
            return not self.expr(n['subExpression'])
        if t == 'Literal':
            if n['kind'] == 'bool':
                return n['value'] == 'true'
            factors = {None:1, 'seconds':1, 'minutes':60, 'hours':3600, 'days':86400, 'weeks':604800}
            if n['kind'] != 'number' or n.get('subdenomination') not in factors:
                raise Unsupported('literal')
            return int(n['value'], 0) * factors[n.get('subdenomination')]
        if t == 'Identifier':
            ref = n['referencedDeclaration']
            if ref in self.env:
                return self.env[ref]
            decl = self.p.nodes.get(ref, {})
            if decl.get('constant') and decl.get('value'):
                return self.expr(decl['value'])
            if decl.get('stateVariable'):
                bound = self.p.bound_field(self.instance, ref)
                if bound is not None:
                    return bound
                key = self.instance + '.' + n['name']
                if key in self.state:
                    return self.state[key]
                if decl.get('value'):
                    return self.expr(decl['value'])
                return self.value(key, n)
            if n['name'] == 'this':
                return self.instance
        if t == 'IndexAccess':
            return self.value(f'{self.expr(n["baseExpression"])}[{self.expr(n["indexExpression"])}]', n)
        if t == 'MemberAccess':
            text = self.p.text(n)
            if text == 'msg.sender':
                return self.subject
            if text == 'msg.value':
                return self.balance
            if text == 'block.timestamp':
                return self.now
            return self.value(f'{self.expr(n["expression"])}.{n["memberName"]}', n)
        if t == 'BinaryOperation':
            a, op = self.expr(n['leftExpression']), n['operator']
            if op == '&&':
                return a and self.expr(n['rightExpression'])
            if op == '||':
                return a or self.expr(n['rightExpression'])
            b = self.expr(n['rightExpression'])
            operations = {'==':lambda:a==b, '!=':lambda:a!=b, '<':lambda:a<b, '>':lambda:a>b,
                          '<=':lambda:a<=b, '>=':lambda:a>=b, '+':lambda:a+b, '-':lambda:a-b, '*':lambda:a*b, '/':lambda:a//b}
            if op in operations:
                val = operations[op]()
                if op in ('+', '-', '*', '/'):
                    return self.checked(val, n['typeDescriptions']['typeString'])
                return val
        if t == 'Conditional':
            return self.expr(n['trueExpression'] if self.expr(n['condition']) else n['falseExpression'])
        if t == 'UnaryOperation' and n['operator'] == '++' and n['subExpression']['nodeType'] == 'Identifier':
            field = n['subExpression']
            if not self.p.nodes[field['referencedDeclaration']].get('stateVariable'):
                raise Unsupported('increment local')
            self.state[self.instance + '.' + field['name']] = self.checked(self.expr(field)+1,field['typeDescriptions']['typeString'])
            return self.state[self.instance + '.' + field['name']]
        if t == 'Assignment' and n['operator'] == '=' and n['leftHandSide']['nodeType'] in ('Identifier','IndexAccess'):
            lhs = n['leftHandSide']
            v = self.expr(n['rightHandSide'])
            if lhs['nodeType'] == 'IndexAccess':
                key = f'{self.expr(lhs["baseExpression"])}[{self.expr(lhs["indexExpression"])}]'
                self.state[key] = v
            elif self.p.nodes[lhs['referencedDeclaration']].get('stateVariable'):
                self.state[self.instance + '.' + lhs['name']] = v
            else:
                self.env[lhs['referencedDeclaration']] = v
            return v
        if t == 'FunctionCall':
            if builtin_require(n):
                if not self.expr(n['arguments'][0]):
                    raise Rejected()
                return
            args = [self.expr(a) for a in n['arguments']]
            if n.get('kind') == 'typeConversion':
                if n['typeDescriptions']['typeString'] == 'address':
                    return args[0]
                return self.checked(args[0], n['typeDescriptions']['typeString'])
            ref = n['expression'].get('referencedDeclaration')
            if ref in self.p.functions and (n['expression']['nodeType'] == 'Identifier' or
                                          self.p.types[self.p.owner[ref]]['contractKind'] == 'library' or
                    n['expression'].get('expression',{}).get('referencedDeclaration') in
                    self.p.types[self.p.owner[ref]]['linearizedBaseContracts']):
                return self.invoke(ref, args)
            edge = next((edge for edge in self.p.external if edge[1]['id']==n['id'] and edge[3]==self.instance),None)
            if edge:
                return self.external_call(edge[2],args,edge[4])
        raise Unsupported('expression: ' + self.p.text(n)[:90])

    def checked(self, value, typ):
        m = re.fullmatch(r'uint(\d+)', typ)
        if not m or not 0 <= value < 2**int(m[1]):
            raise Unsupported('numeric domain: ' + typ)
        return value

    def value(self, key, n):
        typ = n['typeDescriptions']['typeString']
        if typ.startswith(('mapping(', 'struct ')):
            return key
        if key in self.state:
            return self.state[key]
        if typ == 'address':
            if n['nodeType']=='IndexAccess' and key not in self.address_maps:
                self.address_maps.append(key)
            val = 0 if key in self.address_maps[1:] else 'principal:stored'
        elif typ == 'bool':
            # The initial Boolean storage is empty. Public setters populate self.state.
            val = False
        elif re.fullmatch(r'uint\d+', typ):
            val = self.checked(self.uint, typ)
        else:
            raise Unsupported('storage type ' + typ)
        self.reads[key] = val
        return val

    def statement(self, n):
        if n['id'] == self.guard:
            self.at = self.env.copy()
            self.at_frame = (self.instance,self.subject)
            raise AtGuard()
        t = n['nodeType']
        if t == 'Block':
            for s in n['statements']:
                self.statement(s)
        elif t == 'VariableDeclarationStatement':
            val = self.expr(n['initialValue'])
            decls = n['declarations']
            vals = val if isinstance(val, tuple) else (val,)
            if len(vals) != len(decls):
                raise Unsupported('tuple')
            self.env.update({d['id']:v for d,v in zip(decls,vals) if d})
        elif t == 'IfStatement':
            branch = n['trueBody'] if self.expr(n['condition']) else n.get('falseBody')
            if branch:
                self.statement(branch)
        elif t == 'Return':
            raise Returned(self.expr(n['expression']) if n.get('expression') else None)
        elif t == 'EmitStatement':
            return
        elif t == 'RevertStatement':
            raise Rejected()
        elif t == 'ExpressionStatement':
            if n['expression']['id'] == self.guard:
                self.at = self.env.copy()
                self.at_frame = (self.instance,self.subject)
                raise AtGuard()
            self.expr(n['expression'])
        else:
            raise Unsupported('statement: ' + t)

    def external_call(self, fid, args, target):
        prev_instance,prev_subject = self.instance,self.subject
        self.instance,self.subject = target,prev_instance
        try:
            return self.invoke(fid,args)
        finally:
            self.instance,self.subject = prev_instance,prev_subject

    def invoke(self, fid, args):
        fn = self.p.functions[fid]
        if self.depth > 24:
            raise Unsupported('call depth')
        previous = self.env
        self.depth += 1
        self.trace.append(self.p.label(fid))
        self.env = {d['id']:v for d,v in zip(fn['parameters']['parameters'],args,strict=True)}
        try:
            # Only linear single-placeholder modifiers can be interpreted.
            tails = []
            for invocation in fn.get('modifiers',[]):
                mid = invocation['modifierName']['referencedDeclaration']
                if mid not in self.p.functions:
                    raise Unsupported('unresolved modifier')
                mod = self.p.functions[mid]
                if mod['parameters']['parameters']:
                    raise Unsupported('parameterized modifier')
                stmts = mod['body']['statements']
                places = [i for i,s in enumerate(stmts) if s['nodeType']=='PlaceholderStatement']
                if len(places)!=1:
                    raise Unsupported('nonlinear modifier')
                self.trace.append(self.p.label(mid))
                for s in stmts[:places[0]]:
                    self.statement(s)
                tails.append(stmts[places[0]+1:])
            returned = None
            try:
                self.statement(fn['body'])
            except Returned as ret:
                returned = ret.args[0]
            for tail in reversed(tails):
                for s in tail:
                    self.statement(s)
            if returned is not None:
                return returned
            values = tuple(self.env[d['id']] for d in fn['returnParameters']['parameters'])
            return values[0] if len(values)==1 else values
        finally:
            self.depth -= 1
            self.env = previous


def row(p, fid, guard, kind, evidence):
    return dict(function=p.label(fid), guard_line=p.line(guard), guard=p.text(guard).strip(),
                route=kind, evidence=evidence, verdict='candidate')


def clock_seeds(p, entry):
    # Try clock values drawn from the source's own time-unit literals. A valid seed
    # must be a fixed point of the normalizer actually used to write that struct.
    durations = {Prefix(p,0,0,0,'').expr(n) for n in p.nodes.values()
                 if n['nodeType']=='Literal' and n.get('subdenomination') in ('hours','days','weeks')}
    for fid, fn in p.functions.items():
        if p.owner[fid] != p.owner[entry]:
            continue
        assignments = [n for n in walk(fn['body']) if n['nodeType']=='Assignment']
        stamped = [a['leftHandSide'] for a in assignments
                   if a['leftHandSide']['nodeType']=='MemberAccess'
                   and any(p.text(x)=='block.timestamp' for x in walk(a['rightHandSide']))]
        for stmt in fn['body']['statements']:
            init = stmt.get('initialValue') or {}
            if init.get('kind') != 'structConstructorCall' or not stamped:
                continue
            local = stmt['declarations'][0]['id']
            persisted = [a for a in assignments if a['leftHandSide']['nodeType']=='IndexAccess'
                         and a['rightHandSide'].get('referencedDeclaration')==local]
            if not persisted:
                continue
            for field, expr in zip(init.get('names',[]),init['arguments']):
                args=expr.get('arguments',[])
                ref=expr.get('expression',{}).get('referencedDeclaration')
                if ref not in p.functions or len(args)!=1 or p.text(args[0])!='block.timestamp':
                    continue
                for t in sorted(durations | {a+b for a in durations for b in durations}):
                    try:
                        start=Prefix(p,0,t,t,'').invoke(ref,[t])
                    except (Unsupported,Rejected):
                        continue
                    if start != t:
                        continue
                    metadata=dict(function=p.label(fid), normalization=p.text(expr), field=field,
                                  assignment_line=p.line(persisted[0]), timestamp_field=stamped[0]['memberName'],
                                  timestamp_line=p.line(stamped[0]))
                    for delta in sorted(durations):
                        yield t,t+delta+1,metadata


def temporal(p, fid, check):
    guard, expr, pass_when = check
    results = []
    # Comments bind to an explicitly named public entry; do not parse the guard
    # as policy. Cross-check time terms against variables in the enclosing prefix.
    for line, comment in p.comments(p.line(p.functions[fid]['body']), p.line(guard)-1):
        match = re.search(r'\b(anyone|any (?:user|account|address))\s+(?:can|may)\s+call\s+`?(\w+)`?(?:\(\))?\s+(?:if|when)\s+(.+)', comment, re.I)
        if not match:
            continue
        for entry, fn in p.functions.items():
            if not p.public(entry) or fn['name'] != match[2] or p.owner[entry] != p.owner[fid]:
                continue
            path = p.reachable(entry).get(fid)
            if path is None:
                continue
            result = row(p, fid, guard, 'explicit_policy', dict(line=line, quote=comment,
                subject=match[1], operation=match[2], condition=match[3], calls=p.path_info(path)))
            results.append(result)
            result['reason'] = 'policy condition or executable prefix unresolved'
            clause = re.fullmatch(r'(?:the )?(?:block time|block timestamp|timestamp) is (after|before) (?:the )?([a-z ]+?)(?: of the [a-z ]+)?[.!]?',match[3],re.I)
            if not clause:
                continue
            vars_before = [n for n in walk(p.functions[fid]['body']) if n['nodeType']=='VariableDeclaration'
                           and p.line(n)<p.line(guard) and words(n['name'])==words(clause[2])]
            if len(vars_before) != 1 or not all(d['typeDescriptions']['typeString'].startswith('uint')
                                               for d in fn['parameters']['parameters']):
                continue
            # Derive prior clock fields from timestamp writers in the same contract.
            # Require a named struct initializer, persisted through a state mapping,
            # and a timestamp field write in that same routine.
            writers = clock_seeds(p, entry)
            for val, now, writer in writers:
                runner = Prefix(p,guard['id'],val,now,'principal:caller')
                try:
                    runner.invoke(entry, [val]*len(fn['parameters']['parameters']))
                except AtGuard:
                    runner.env = runner.at
                    boundary = runner.env.get(vars_before[0]['id'])
                    if boundary is None or not (now > boundary if clause[1]=='after' else now < boundary):
                        continue
                    reads = runner.reads
                    if not any(key.endswith('.'+writer['field']) and v==val for key,v in reads.items()):
                        continue
                    if not any(key.endswith('.'+writer['timestamp_field']) and v==val for key,v in reads.items()):
                        continue
                    if bool(runner.expr(expr)) != pass_when:
                        # Differential control: vary only the caller, rerun from entry.
                        control = Prefix(p,guard['id'],val,now,'principal:stored')
                        try:
                            control.invoke(entry, [val]*len(fn['parameters']['parameters']))
                        except AtGuard:
                            control.env = control.at
                            if bool(control.expr(expr)) != pass_when:
                                continue
                        else:
                            continue
                        result.update(verdict='direct',reason='declared permission and rejection on the same interpreted prefix',
                            witness=dict(clock_writer=writer, same_state_owner_passes=True, block_timestamp=now, time_boundary=boundary, inputs=[val]*len(fn['parameters']['parameters']),
                                reads=runner.reads, sender=runner.subject, calls=runner.trace,
                                guard_locals={p.nodes[k]['name']:v for k,v in runner.at.items()}))
                        break
                except (Unsupported, Rejected) as ex:
                    if isinstance(ex, Unsupported):
                        result['reason'] = str(ex)
    return results


def plain_calls(p, fn):
    """Only mandatory top-level calls, before any early return/branching exit."""
    for stmt in fn['body']['statements']:
        if stmt['nodeType'] == 'ExpressionStatement':
            e = stmt['expression']
            if e['nodeType'] == 'FunctionCall':
                yield e['id']
        if any(n['nodeType'] in ('Return','TryStatement','InlineAssembly') for n in walk(stmt)):
            break


def adjacent_doc(p, fn):
    start = p.line(fn) - 1
    line = start
    while line >= 1 and p.lines[line-1].strip().startswith(('//','*','/*')):
        line -= 1
    return p.comments(line+1,start)


def bound_term(p, expr, target, caller, seen=frozenset()):
    if p.text(expr) == 'msg.sender':
        return caller
    if expr['nodeType'] == 'Identifier':
        return p.bound_field(target,expr['referencedDeclaration'])
    if expr['nodeType'] == 'FunctionCall' and not expr['arguments']:
        ref = expr['expression'].get('referencedDeclaration')
        if ref in p.functions and ref not in seen:
            fn = p.functions[ref]
            stmts = fn['body']['statements']
            if not fn.get('modifiers') and len(stmts)==1 and stmts[0]['nodeType']=='Return':
                return bound_term(p,stmts[0]['expression'],target,caller,seen|{ref})
    return None


def phase(p, caller_fn, site, target_fn, caller, target, direct_access):
    if site['id'] not in set(plain_calls(p, p.functions[caller_fn])):
        return []
    name_words = words(p.functions[caller_fn]['name'])
    evidence = []
    for line, quote in adjacent_doc(p,p.functions[target_fn]):
        trigger = re.search(r'\b(?:triggered|invoked|called|executed)\s+(?:on|at|during|each|every|when)\s+(.+)',quote,re.I)
        if not trigger:
            continue
        terms = [w for w in words(trigger[1]) if len(w)>=3 and w not in ('the','each','every')]
        # Match the full phase phrase to the enclosing operation, including unambiguous
        # abbreviated tokens. Do not use the target modifier or its Boolean expression.
        if not terms or not all(any(w.startswith(t) for w in name_words) for t in terms):
            continue
        evidence.append(dict(line=line,quote=quote,operation=p.label(target_fn),subject=caller,
                             phase=p.label(caller_fn),required_call_line=p.line(site),target=target))
    results = []
    reachable = p.reachable(target_fn)
    for ev in evidence:
        for guard_fn, path in reachable.items():
            # Only checks in the target itself or modifier chain, not inside an
            # arbitrary helper called later in the body.
            if path and path[0][1]['nodeType']!='ModifierInvocation':
                continue
            for check, expr, pass_when in p.checks[guard_fn]:
                if not p.auth(expr):
                    continue
                result = row(p,guard_fn,check,'mandatory_callback',ev.copy())
                result['evidence']['entry_paths'] = direct_access
                result['frame_path'] = p.path_info(path)
                result['reason'] = 'guard and bound principals could not be reduced'
                if expr['nodeType']=='BinaryOperation' and expr['operator'] in ('==','!='):
                    l,r = (bound_term(p,expr[k],target,caller) for k in ('leftExpression','rightExpression'))
                    if l is not None and r is not None:
                        actual = (l == r) if expr['operator']=='==' else (l != r)
                        result['comparison'] = dict(left=l,right=r,operator=expr['operator'],passes=actual==pass_when)
                        if actual == pass_when:
                            result.update(verdict='excluded',reason='bound caller satisfies the guard')
                        else:
                            result['reason'] = 'bound caller rejected; public-entry-to-phase prefix not yet witnessed'
                            result['prefix_trials'] = try_prefixes(p,direct_access,caller,caller_fn,target_fn,
                                                                  check,expr,pass_when)
                            if any(t.get('rejected_at_target') for t in result['prefix_trials']):
                                result.update(verdict='direct', reason='phase-bound required call reaches and fails its concrete guard')
                results.append(result)
    return results


def try_prefixes(p, paths, caller, phase_fn, target_fn, guard, condition, pass_when):
    trials = []
    for info in paths:
        fn = p.functions[info['entry_id']]
        runner = Prefix(p,guard['id'],1,2,'principal:caller')
        runner.instance=caller
        try:
            runner.invoke(fn['id'], [1]*len(fn['parameters']['parameters']))
            reason = 'path not taken'
        except AtGuard:
            runner.env = runner.at
            runner.instance,runner.subject = runner.at_frame
            on_path = p.label(phase_fn) in runner.trace and p.label(target_fn) in runner.trace
            rejected = on_path and runner.subject == caller and bool(runner.expr(condition))!=pass_when
            trials.append(dict(entry=p.label(fn['id']),rejected_at_target=rejected,reads=runner.reads))
            continue
        except (Rejected, Unsupported) as exc:
            reason = str(exc) or 'earlier rejection'
        trials.append(dict(entry=p.label(fn['id']),reason=reason))
    return trials


def predicate_calls(p, expr):
    """Follow referenced view helpers; used for source evidence, never wildcard receiver matching."""
    pending = [expr]
    seen = set()
    names = set()
    sources = []
    while pending:
        n = pending.pop()
        for call in walk(n):
            if call['nodeType'] != 'FunctionCall':
                continue
            ref = call['expression'].get('referencedDeclaration')
            if ref not in p.functions or ref in seen:
                continue
            fn = p.functions[ref]
            if fn.get('stateMutability') not in ('view','pure'):
                continue
            seen.add(ref)
            names.add(fn['name'])
            sources.append(dict(function=p.label(ref),line=p.line(fn),body=p.text(fn['body'])))
            pending.append(fn['body'])
    return names,sources


def downstream(p, fid, site, target_fn, caller, target):
    target_def = p.functions[target_fn]
    if target_def.get('stateMutability') in ('view','pure') or site['id'] not in set(plain_calls(p,p.functions[fid])):
        return []
    result = []
    receiver = site['expression']['expression']['referencedDeclaration']
    args = [arg.get('referencedDeclaration') for arg in site['arguments'] if arg['nodeType']=='Identifier']
    if not args:
        return []
    for check, expected, target_pass in p.checks[target_fn]:
        if not p.auth(expected):
            continue
        params = target_def['parameters']['parameters']
        # The downstream guard must use the *same* supplied object and caller.
        object_args = [a['referencedDeclaration'] for a,param in zip(site['arguments'],params)
                       if a['nodeType']=='Identifier' and any(n.get('referencedDeclaration')==param['id'] for n in walk(expected))]
        if not object_args or not any(p.text(n)=='msg.sender' for n in walk(expected)):
            continue
        names,details = predicate_calls(p,expected)
        # Phase 1 obtains the delegated operation and its own permission independently of
        # the upstream guard. Phase 2 aligns receiver, object, spender and authority queries.
        ev = dict(subject=caller, target=target, operation=p.label(target_fn),call_line=p.line(site),
                  policy_line=p.line(check),allow_expression=p.text(expected),pass_when=target_pass,
                  objects=[p.nodes[a]['name'] for a in object_args], predicate_definitions=details)
        for guard, expr, pass_when in p.checks[fid]:
            if p.line(guard)>=p.line(site) or not p.auth(expr):
                continue
            calls = [n for n in walk(expr) if n['nodeType']=='FunctionCall'
                     and n['expression'].get('expression',{}).get('referencedDeclaration')==receiver]
            if not any(call_name(c) in names for c in calls):
                continue
            refs = {n.get('referencedDeclaration') for n in walk(expr)}
            if not set(object_args)<=refs or not any(p.text(n)=='address(this)' for n in walk(expr)):
                continue
            item = row(p,fid,guard,'downstream_permission',ev.copy())
            item['reason']='equivalent permission scope or a jointly feasible source-state witness not established'
            item['aligned_queries'] = [p.text(c) for c in calls if call_name(c) in names]
            item['argument_alignment'] = approval_comparison(p,fid,guard,expr,pass_when,site,target_fn,expected,
                                                        target_pass,caller,target)
            item['witness_search'] = search_permission(p,fid,guard,expr,pass_when,site,target_fn,check,
                                                       expected,target_pass,caller,target)
            purpose = guard.get('arguments',[])[1:]
            stated = next((msg.get('value','') for msg in purpose if msg.get('kind')=='string'), '')
            same_duty = bool(re.search(r'\bcontract\b.*\b(approved|authorized|permitted)\b',stated,re.I))
            item['scope_evidence'] = stated
            if item['argument_alignment'] and item['witness_search'].get('witness') and same_duty:
                item.update(verdict='direct',reason='same-object downstream permission passes; caller-frame precheck fails')
            result.append(item)
    return result


def approval_comparison(p,fid,guard,actual,pass_when,site,target_fn,expected,target_pass,caller,target):
    # Compare syntactic argument bindings only when the actual and reference
    # predicates use the same resolved method on the same concrete NFT.
    records = []
    target_name = p.graph['instances'][target]
    def actual_queries(n):
        return [c for c in walk(n) if c['nodeType']=='FunctionCall' and c['expression'].get('nodeType')=='MemberAccess'
                and c['expression']['expression'].get('referencedDeclaration')==site['expression']['expression'].get('referencedDeclaration')]
    queue=[expected]
    visited=set()
    while queue:
        n=queue.pop()
        for c in walk(n):
            if c['nodeType']!='FunctionCall':
                continue
            ref=c['expression'].get('referencedDeclaration')
            if ref not in p.functions:
                continue
            for a in actual_queries(actual):
                if p.method(target_name,a['expression'].get('referencedDeclaration'))==ref:
                    records.append(dict(upstream=p.text(a),upstream_line=p.line(a),downstream=p.text(c),downstream_line=p.line(c)))
            if ref not in visited and p.functions[ref].get('stateMutability') in ('view','pure'):
                visited.add(ref)
                queue.append(p.functions[ref]['body'])
    return records


def search_permission(p,fid,guard,actual,pass_when,site,target_fn,dguard,expected,target_pass,caller,target):
    # Generate admissible Boolean approvals from public address/bool writers in the
    # bound receiver's implementation. The expected grants are never supplied as facts.
    contract=p.types[p.graph['instances'][target]]
    setters=[fn for fn in p.functions.values() if p.public(fn['id'])
             and p.types[p.owner[fn['id']]]['id'] in contract['linearizedBaseContracts']
             and [d['typeDescriptions']['typeString'] for d in fn['parameters']['parameters']]==['address','bool']]
    setters=[f for f in setters if p.method(contract['name'],f['id'])==f['id']]
    if not all(d['typeDescriptions']['typeString'].startswith('uint') for d in p.functions[fid]['parameters']['parameters']):
        return {'missing':'unsupported entry arguments'}
    if not p.public(fid):
        return {'missing':'needs internal entry prefix'}
    actors=('principal:caller','principal:stored',caller)
    options=[(f,a,b) for f in setters for a in actors for b in actors if a!=b]
    # Enumerate empty, one- and two-grant states, on a valid existing object.
    tried=0
    blockers=set()
    for count in range(3):
        for writes in itertools.islice(itertools.combinations(options,count),256):
            tried+=1
            run=Prefix(p,guard['id'],1,2**32,'principal:caller')
            try:
                for setter,a,b in writes:
                    run.subject,run.instance=a,target
                    run.invoke(setter['id'],[b,True])
                run.subject,run.instance='principal:caller',caller
                try:
                    run.invoke(fid,[1]*len(p.functions[fid]['parameters']['parameters']))
                except AtGuard:
                    run.env=run.at
                else:
                    continue
                if bool(run.expr(actual)) == pass_when:
                    continue
                # Other top-level policy/business requires prior to the operation,
                # including gates appearing after the disputed precheck.
                business=[]
                for stmt in p.functions[fid]['body']['statements']:
                    expr=stmt.get('expression') or {}
                    if (p.line(guard)<p.line(stmt)<p.line(site) and expr.get('nodeType')=='FunctionCall'
                            and builtin_require(expr)):
                        if not run.expr(expr['arguments'][0]):
                            raise Rejected()
                        business.append(p.line(stmt))
                args=[run.expr(a) for a in site['arguments']]
                run.guard=dguard['id']
                try:
                    run.external_call(target_fn,args,target)
                except AtGuard:
                    run.env=run.at
                    run.instance,run.subject=run.at_frame
                    permitted=bool(run.expr(expected))==target_pass
                else:
                    continue
                if permitted:
                    return dict(tried=tried,witness=dict(entry=p.label(fid),entry_actor=actors[0],
                        operation=p.label(target_fn),executor=caller,object_args=args,
                        public_grants=[dict(function=p.label(f['id']),principal=a,operator=b) for f,a,b in writes],
                        reads=run.reads,other_business_checks_passed=business,
                        upstream_passes=False,downstream_permission_passes=True))
            except Unsupported as exc:
                blockers.add(str(exc))
            except Rejected:
                pass
    return dict(tried=tried,unsupported=sorted(blockers),missing='no admissible countermodel in bounded domain')


def detect(packet):
    p = Program(packet['source'],packet['graph'])
    public = [i for i in p.functions if p.public(i)]
    paths = {i:p.reachable(i) for i in public}
    reachable = set().union(*(set(r) for r in paths.values()))
    inventory = []
    evidence = []
    for fid in sorted(reachable):
        for check in p.checks[fid]:
            guard,expr,pass_when=check
            if p.auth(expr):
                inventory.append(dict(function=p.label(fid),line=p.line(guard),predicate=p.text(expr),pass_when=pass_when))
                evidence.extend(temporal(p,fid,check))
    for fid,site,target_fn,caller,target in p.external:
        if fid not in reachable:
            continue
        entry_paths=[dict(entry=p.label(start),entry_id=start,calls=p.path_info(path[fid]))
                     for start,path in paths.items() if fid in path]
        evidence.extend(phase(p,fid,site,target_fn,caller,target,entry_paths))
        evidence.extend(downstream(p,fid,site,target_fn,caller,target))
    return dict(compiler=p.compiler,public_functions=len(public),reachable_authorization_sites=inventory,
                bound_call_sites=len(p.external), evidence=evidence)


if __name__=='__main__':
    print(json.dumps(detect(json.load(sys.stdin))))

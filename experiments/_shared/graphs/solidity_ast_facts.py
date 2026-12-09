"""Syntactic SET/CHECK/EFFECT facts and a finite, intraprocedural source graph.

Consumes a successful solc AST, not audit labels. All implemented functions in
the supplied source unit are included. No policy inference, path feasibility,
SSA, alias unification, library linking or interprocedural CFG expansion.
"""
from bisect import bisect_right
from collections import Counter
import hashlib
import json


def walk(value):
    if isinstance(value, dict):
        if 'nodeType' in value:
            yield value
        for key, child in value.items():
            if key != 'typeDescriptions':
                yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


class Extractor:
    def __init__(self, source, ast, source_path):
        self.source = source
        self.data = source.encode()
        self.lines = source.split('\n')
        self.starts = [0] + [i + 1 for i, c in enumerate(self.data) if c == 10]
        self.ast = ast
        self.index = {n['id']: n for n in walk(ast) if 'id' in n}
        self.parents = {}
        def parents(n, parent=None):
            if isinstance(n, dict):
                if 'nodeType' in n:
                    if 'id' in n:
                        self.parents[n['id']] = parent
                    parent = n
                for k, v in n.items():
                    if k != 'typeDescriptions':
                        parents(v, parent)
            elif isinstance(n, list):
                for v in n:
                    parents(v, parent)
        parents(ast)
        self.source_path = source_path
        self.declarations, self.units, self.facts, self.points, self.flow = [], [], [], [], []
        self.fact_counts = Counter()
        self.current = None
        self.unit_nodes = {n['id']: n for n in walk(ast) if n['nodeType'] == 'FunctionDefinition'}

    def text(self, n):
        start, length, _ = map(int, n['src'].split(':'))
        return self.data[start:start + length].decode()

    def loc(self, n):
        start, length, _ = map(int, n['src'].split(':'))
        a = bisect_right(self.starts, start)
        b = bisect_right(self.starts, start + max(length - 1, 0))
        return {'file': 'source-1', 'start_line': a, 'end_line': b,
                'text': '\n'.join(self.lines[a-1:b])}

    def owner(self, n):
        p = n
        while p:
            if p['nodeType'] in {'FunctionDefinition', 'ContractDefinition', 'StructDefinition'} and p['id'] != n['id']:
                return p
            p = self.parents.get(p.get('id'))
        return None

    def expr(self, n):
        if not n:
            return None
        refs = sorted({x['referencedDeclaration'] for x in walk(n)
                       if isinstance(x.get('referencedDeclaration'), int) and x['referencedDeclaration'] >= 0})
        return {'text': self.text(n), 'ast_id': n['id'], 'node_type': n['nodeType'],
                'type': n.get('typeDescriptions', {}).get('typeString'), 'references': refs,
                'source': self.loc(n)}

    def root(self, n):
        while n and n['nodeType'] in {'MemberAccess', 'IndexAccess', 'IndexRangeAccess'}:
            n = n.get('expression', n.get('baseExpression'))
        return n

    def access(self, n):
        r = self.root(n)
        if not r:
            return None
        declaration = self.index.get(r.get('referencedDeclaration'), {})
        storage = declaration.get('stateVariable', False) or declaration.get('storageLocation') == 'storage'
        chain = []
        p = n
        while p['nodeType'] in {'MemberAccess', 'IndexAccess', 'IndexRangeAccess'}:
            if p['nodeType'] == 'MemberAccess':
                chain.append({'member': p['memberName'], 'declaration': p.get('referencedDeclaration')})
                p = p['expression']
            else:
                chain.append({'index': self.text(p['indexExpression']) if p.get('indexExpression') else None})
                p = p['baseExpression']
        if declaration.get('nodeType') != 'VariableDeclaration':
            return None
        return {'path': self.text(n), 'base_declaration': r.get('referencedDeclaration'),
                'selectors': list(reversed(chain)), 'storage': bool(storage),
                'type': n.get('typeDescriptions', {}).get('typeString'), 'source': self.loc(n)}

    def reads(self, n):
        """Syntactic maximal variable access occurrences, not resolved slots/SSA."""
        found = []
        def visit(x):
            if not isinstance(x, dict) or 'nodeType' not in x:
                return
            if x['nodeType'] in {'Identifier', 'MemberAccess', 'IndexAccess', 'IndexRangeAccess'}:
                a = self.access(x)
                if a and 'function ' not in (a['type'] or ''):
                    found.append(a)
                    # Index expressions remain independent dependencies.
                    for child in walk(x):
                        if child['nodeType'] in {'IndexAccess', 'IndexRangeAccess'} and child.get('indexExpression'):
                            visit(child['indexExpression'])
                    return
            for key, v in x.items():
                if isinstance(v, dict):
                    visit(v)
                elif isinstance(v, list):
                    for child in v:
                        visit(child)
        visit(n)
        return found

    def fact(self, kind, subtype, ast, point, guards, **attrs):
        self.fact_counts[kind] += 1
        prefix = {'set': 'S', 'check': 'C', 'effect': 'E', 'binding': 'B'}[kind]
        f = {'id': prefix + str(self.fact_counts[kind]).zfill(4), 'kind': kind, 'subtype': subtype,
             'unit': self.current, 'point': point, 'guards': guards, 'source': self.loc(ast),
             'text': self.text(ast), **attrs}
        self.facts.append(f)
        return f

    def point(self, ast, kind=None):
        p = {'id': 'point:' + str(ast['id']), 'unit': self.current,
             'kind': kind or ast['nodeType'], 'source': self.loc(ast)}
        self.points.append(p)
        return p['id']

    def edge(self, a, b, **attrs):
        self.flow.append({'source': a, 'target': b, **attrs})

    def expressions(self, n, point, guards):
        if not n:
            return
        t = n['nodeType']
        if t == 'BinaryOperation' and n['operator'] in {'&&', '||'}:
            self.expressions(n['leftExpression'], point, guards)
            self.expressions(n['rightExpression'], point, guards + [{
                'expression': self.text(n['leftExpression']), 'outcome': n['operator'] == '&&',
                'kind': 'short_circuit', 'ast_id': n['leftExpression']['id']}])
            return
        if t == 'Conditional':
            self.expressions(n['condition'], point, guards)
            for field, outcome in [('trueExpression', True), ('falseExpression', False)]:
                self.expressions(n[field], point, guards + [{'expression': self.text(n['condition']), 'outcome': outcome, 'kind': 'ternary'}])
            return
        # Children are walked in AST order ONLY for inventory, not Solidity operand ordering.
        for k, child in n.items():
            if k in {'typeDescriptions', 'typeName'}:
                continue
            if isinstance(child, dict) and 'nodeType' in child:
                self.expressions(child, point, guards)
            elif isinstance(child, list):
                for v in child:
                    if isinstance(v, dict) and 'nodeType' in v:
                        self.expressions(v, point, guards)
        if t == 'Assignment':
            lhs, rhs = n['leftHandSide'], n['rightHandSide']
            targets = [x for x in lhs.get('components', [lhs]) if x]
            accesses = [self.access(x) for x in targets]
            persistent = any(a and a['storage'] for a in accesses)
            self.fact('set' if persistent else 'binding', 'assignment', n, point, guards,
                      operator=n['operator'], targets=[self.expr(x) for x in targets],
                      value=self.expr(rhs), writes=[a for a in accesses if a],
                      reads=self.reads(rhs) + (self.reads(lhs) if n['operator'] != '=' else []))
        elif t == 'UnaryOperation' and n['operator'] in {'delete', '++', '--'}:
            a = self.access(n['subExpression'])
            self.fact('set' if a and a['storage'] else 'binding', 'unary_write', n, point, guards,
                      operator=n['operator'], targets=[self.expr(n['subExpression'])],
                      writes=[a] if a else [], reads=self.reads(n['subExpression']) if n['operator'] != 'delete' else [])
        elif t == 'FunctionCall' and n.get('kind') != 'typeConversion':
            exp = n['expression']
            if exp['nodeType'] == 'FunctionCallOptions':
                exp = exp['expression']
            name = exp.get('name', exp.get('memberName', self.text(exp)))
            target = exp.get('referencedDeclaration')
            callee = self.unit_nodes.get(target)
            # solc 0.8.25 uses large uint32 pseudo-declarations for builtins,
            # rather than negative IDs. An actual user function must win.
            builtin = (exp['nodeType'] == 'Identifier' and callee is None
                       and name in {'require', 'assert', 'revert'})
            if builtin:
                self.fact('check', name, n, point, guards,
                          condition=self.expr(n['arguments'][0]) if name != 'revert' else None,
                          success_requires=True if name != 'revert' else False,
                          reads=self.reads(n['arguments'][0]) if name != 'revert' else [])
            else:
                if exp['nodeType'] == 'MemberAccess' and name in {'push', 'pop'}:
                    array = self.access(exp['expression'])
                    if array and array['storage']:
                        self.fact('set', 'storage_array_mutation', n, point, guards,
                                  operator=name, writes=[array], reads=self.reads(exp['expression']),
                                  arguments=[self.expr(a) for a in n['arguments']])
                receiver = None
                actuals = n['arguments'][:]
                # solc marks using-for applications as bound functions; prepend receiver.
                bound = exp.get('typeDescriptions', {}).get('typeIdentifier', '').endswith('bound_to')
                typeid = exp.get('typeDescriptions', {}).get('typeIdentifier', '')
                bound = bound or '_bound_to' in typeid or exp.get('bound', False)
                if exp['nodeType'] == 'MemberAccess' and callee:
                    params = callee['parameters']['parameters']
                    if len(params) == len(actuals) + 1:
                        receiver = exp['expression']
                        actuals = [receiver] + actuals
                bindings = []
                if callee:
                    formal = callee['parameters']['parameters']
                    if n.get('names'):
                        lookup = dict(zip(n['names'], n['arguments']))
                        actuals = [lookup[p['name']] for p in formal]
                    for i, (p, a) in enumerate(zip(formal, actuals)):
                        bindings.append({'position': i, 'formal_declaration': p['id'], 'formal_name': p['name'],
                                         'actual': self.expr(a), 'storage_reference': p.get('storageLocation') == 'storage'})
                self.fact('effect', 'call', n, point, guards, callee_name=name,
                          callee_declaration=target if callee else None,
                          implementation_available=bool(callee and callee.get('body')),
                          dispatch=exp.get('typeDescriptions', {}).get('typeString'),
                          arguments=[self.expr(a) for a in n['arguments']], bindings=bindings,
                          receiver=self.expr(receiver) if receiver else None,
                          return_parameters=[p['id'] for p in callee['returnParameters']['parameters']] if callee else [],
                          reads=self.reads(n), writes=[])

    def statement(self, n, guards, exit_id, loop=None, unchecked=False):
        """Return entry and normal fallthrough exits; no execution/path inference."""
        if not n:
            return None, []
        t = n['nodeType']
        if t in {'Block', 'UncheckedBlock'}:
            first, pending = None, []
            for s in n['statements']:
                entry, exits = self.statement(s, guards, exit_id, loop, unchecked or t == 'UncheckedBlock')
                if entry:
                    first = first or entry
                    for p in pending:
                        self.edge(p, entry, outcome='normal')
                    pending = exits
            return first, pending
        p = self.point(n)
        if unchecked:
            self.points[-1]['unchecked'] = True
        if t == 'IfStatement':
            cond = n['condition']
            self.fact('check', 'branch', cond, p, guards, condition=self.expr(cond), reads=self.reads(cond))
            self.expressions(cond, p, guards)
            pending = []
            for field, outcome in [('trueBody', True), ('falseBody', False)]:
                g = {'expression': self.text(cond), 'outcome': outcome, 'kind': 'if', 'point': p}
                entry, ends = self.statement(n.get(field), guards + [g], exit_id, loop, unchecked)
                if entry:
                    self.edge(p, entry, outcome=outcome, predicate=self.text(cond))
                    pending += ends
                else:
                    # Empty branch needs its own boundary to preserve predicate on later merge.
                    q = p + (':true' if outcome else ':false')
                    self.points.append({'id': q, 'unit': self.current, 'kind': 'branch_merge', 'source': self.loc(cond)})
                    self.edge(p, q, outcome=outcome, predicate=self.text(cond))
                    pending.append(q)
            return p, pending
        if t in {'ForStatement', 'WhileStatement', 'DoWhileStatement'}:
            cond = n.get('condition')
            if cond:
                self.fact('check', 'loop', cond, p, guards, condition=self.expr(cond), reads=self.reads(cond))
                self.expressions(cond, p, guards)
            after, step = p + ':after', p + ':step'
            for q, kind in [(after, 'loop_exit'), (step, 'loop_step')]:
                self.points.append({'id': q, 'unit': self.current, 'kind': kind, 'source': self.loc(n)})
            init, init_ends = self.statement(n.get('initializationExpression'), guards, exit_id, loop, unchecked)
            for q in init_ends:
                self.edge(q, p, outcome='normal')
            incr, incr_ends = self.statement(n.get('loopExpression'), guards, exit_id, loop, unchecked)
            self.edge(step, incr or p, outcome='next_iteration')
            for q in incr_ends:
                self.edge(q, p, outcome='backedge')
            g = {'expression': self.text(cond) if cond else 'true', 'outcome': True, 'kind': 'loop', 'point': p}
            body, ends = self.statement(n['body'], guards + [g], exit_id, (after, step), unchecked)
            self.edge(p, body or step, outcome=True, predicate=g['expression'])
            if cond:
                self.edge(p, after, outcome=False, predicate=g['expression'])
            for q in ends:
                self.edge(q, step, outcome='iteration_end')
            return (body if t == 'DoWhileStatement' else init or p), [after]
        if t == 'VariableDeclarationStatement':
            self.expressions(n.get('initialValue'), p, guards)
            self.fact('binding', 'declaration', n, p, guards,
                      declarations=[d['id'] if d else None for d in n['declarations']],
                      value=self.expr(n.get('initialValue')), reads=self.reads(n.get('initialValue')))
        elif t == 'InlineAssembly':
            self.fact('effect', 'opaque_assembly', n, p, guards,
                      external_references=n.get('externalReferences', []), reads=[], writes=[])
        else:
            expr = n.get('expression', n.get('eventCall', n.get('errorCall')))
            self.expressions(expr, p, guards)
            if t in {'Return', 'EmitStatement', 'RevertStatement'}:
                self.fact('effect', t.lower(), n, p, guards, value=self.expr(expr), reads=self.reads(expr))
        if t == 'Return':
            self.edge(p, exit_id, outcome='return')
            return p, []
        if t == 'RevertStatement' or (t == 'ExpressionStatement' and n['expression'].get('expression', {}).get('name') == 'revert'):
            self.edge(p, self.current + ':revert', outcome='revert')
            return p, []
        if t in {'Continue', 'Break'}:
            if not loop:
                raise ValueError('Loop control outside a loop')
            self.edge(p, loop[1 if t == 'Continue' else 0], outcome=t.lower())
            return p, []
        # Explicit exceptional exit for require/assert. Other expressions may also revert.
        if t == 'ExpressionStatement' and n['expression'].get('expression', {}).get('name') in {'require', 'assert'}:
            self.points[-1]['success_requires'] = self.text(n['expression']['arguments'][0])
            self.edge(p, self.current + ':revert', outcome=False, predicate=self.text(n['expression']['arguments'][0]))
        return p, [p]

    def extract(self):
        for n in walk(self.ast):
            if n['nodeType'] == 'VariableDeclaration':
                owner = self.owner(n)
                self.declarations.append({'id': n['id'], 'name': n['name'], 'type': n.get('typeDescriptions', {}).get('typeString'),
                                          'scope': n.get('scope'), 'owner': owner['id'] if owner else None,
                                          'owner_kind': owner['nodeType'] if owner else None,
                                          'state_variable': n.get('stateVariable', False), 'constant': n.get('constant', False),
                                          'storage_location': n.get('storageLocation'), 'source': self.loc(n),
                                          'initial_value': self.expr(n.get('value'))})
        for n in self.unit_nodes.values():
            self.current = 'unit:' + str(n['id'])
            owner = self.owner(n)
            u = {'id': self.current, 'ast_id': n['id'], 'name': n['name'],
                 'contract': owner.get('name') if owner else None, 'visibility': n['visibility'],
                 'state_mutability': n['stateMutability'], 'implemented': bool(n.get('body')),
                 'parameters': [p['id'] for p in n['parameters']['parameters']],
                 'returns': [p['id'] for p in n['returnParameters']['parameters']],
                 'source': self.loc(n), 'documentation': n.get('documentation')}
            self.units.append(u)
            if not n.get('body'):
                continue
            for end in ['entry', 'exit', 'revert']:
                self.points.append({'id': self.current + ':' + end, 'unit': self.current,
                                    'kind': end, 'source': self.loc(n)})
            entry, ends = self.statement(n['body'], [], self.current + ':exit')
            self.edge(self.current + ':entry', entry or self.current + ':exit', outcome='entry')
            for p in ends:
                self.edge(p, self.current + ':exit', outcome='normal_return')
        return {'format': 'solc-set-check-effect-facts.v1', 'stage': 'source_facts_only',
                'source': {'id': 'source-1', 'path': self.source_path, 'sha256': hashlib.sha256(self.data).hexdigest(),
                           'line_count': len(self.lines), 'text': self.source},
                'coverage': {'selection': 'Every function declaration and every implemented body in the single supplied flattened source. No finding-based selection.',
                             'units': len(self.units), 'implemented_units': sum(u['implemented'] for u in self.units),
                             'ast_statement_types': dict(Counter(n['nodeType'] for n in walk(self.ast) if n['nodeType'].endswith('Statement') or n['nodeType'] in {'Return', 'Continue', 'Break', 'InlineAssembly'})),
                             'fact_counts': dict(self.fact_counts)},
                'limitations': ['Syntactic extraction only; no recovered authorization policies or vulnerability labels.',
                                'Calls and memory writes are included; not every EFFECT is an asset transfer, nor every CHECK authorization.',
                                'Storage reference aliases are explicit bindings, not solved may/must-alias facts.',
                                'Intrastatement operand evaluation order is unspecified; inventory order is not execution order.',
                                'Assembly is opaque with exact source/external references; no invented Yul effects.',
                                'External implementations/callers absent from this flattened bundle are not inferred.',
                                'No modifier expansion or inheritance dispatch support in this prototype; supplied implemented units have no modifiers.',
                                'No SSA or arithmetic feasibility proof; loops retain symbolic indices and backedges.'],
                'declarations': self.declarations, 'units': self.units, 'facts': self.facts,
                'execution_points': self.points, 'execution_edges': self.flow}


def build_graph(facts):
    """Pure facts.json -> graph transformation, without source/report access."""
    nodes, edges, evidence = [], [], {}
    def ev(src, pointer):
        key = 'evidence:' + str(len(evidence) + 1)
        evidence[key] = {'facts_pointer': pointer, 'source': src}
        return [key]
    def edge(kind, a, b, **attrs):
        edges.append({'id': 'edge:' + str(len(edges) + 1), 'type': kind, 'source': a, 'target': b, **attrs})
    decls = {d['id']: d for d in facts['declarations']}
    unitmap = {u['ast_id']: u['id'] for u in facts['units']}
    byunit = {u['id']: u for u in facts['units']}
    allparameters = {p for u in facts['units'] for p in u['parameters'] + u['returns']}
    for i, d in enumerate(facts['declarations']):
        if d['constant']:
            kind = 'constant'
        elif d['id'] in allparameters:
            kind = 'formal_parameter'
        elif d['owner_kind'] == 'FunctionDefinition':
            kind = 'local_binding'
        else:
            kind = 'storage_declaration'
        a = {k: v for k, v in d.items() if k not in {'id', 'source'}}
        a['solidity_type'] = a.pop('type')
        if d['owner'] in unitmap:
            a['unit'] = unitmap[d['owner']]
        nodes.append({'id': 'decl:' + str(d['id']), 'type': kind, **a, 'evidence': ev(d['source'], f'/declarations/{i}')})
    for i, u in enumerate(facts['units']):
        nodes.append({'id': u['id'], 'type': 'unit', **{k:v for k,v in u.items() if k not in {'id','source','documentation'}},
                      'evidence': ev(u['source'], f'/units/{i}')})
        for pos, p in enumerate(u['parameters']):
            edge('formal_parameter', u['id'], 'decl:' + str(p), position=pos)
        for pos, p in enumerate(u['returns']):
            edge('return_parameter', u['id'], 'decl:' + str(p), position=pos)
        if u.get('documentation'):
            doc = u['documentation']
            text = doc.get('text') if isinstance(doc, dict) else doc
            nodes.append({'id': 'annotation:doc' + str(i+1), 'type': 'source_comment', 'unit': u['id'], 'text': text,
                          'evidence': ev(u['source'], f'/units/{i}/documentation')})
    for i, p in enumerate(facts['execution_points']):
        nodes.append({'id': p['id'], 'type': 'execution_boundary' if p['kind'] in {'entry','exit','revert'} else 'execution_point',
                      **{k:v for k,v in p.items() if k not in {'id','source'}},
                      'evidence': ev(p['source'], f'/execution_points/{i}')})
    for e in facts['execution_edges']:
        edge('control_flow', e['source'], e['target'], **{k:v for k,v in e.items() if k not in {'source','target'}})
    for i, f in enumerate(facts['facts']):
        fid = 'fact:' + f['id']
        attrs = {k:v for k,v in f.items() if k not in {'id','source','reads','writes','bindings'}}
        # Expressions retain exact text/type/AST references; source text is in evidence.
        def scrub(v):
            if isinstance(v, dict):
                return {k:scrub(x) for k,x in v.items() if k != 'source'}
            if isinstance(v, list):
                return [scrub(x) for x in v]
            return v
        nodes.append({'id': fid, 'type': 'fact', 'fact_id': f['id'], **scrub(attrs),
                      'evidence': ev(f['source'], f'/facts/{i}')})
        edge('occurs_at', fid, f['point'], unit=f['unit'])
        for mode in ['reads', 'writes']:
            for j, access in enumerate(f.get(mode, [])):
                aid = f'access:{f["id"]}:{mode}:{j}'
                nodes.append({'id': aid, 'type': 'symbolic_storage_access' if access['storage'] else 'expression',
                              'unit': f['unit'], **{('solidity_type' if k == 'type' else k):v for k,v in access.items() if k != 'source'},
                              'evidence': ev(access['source'], f'/facts/{i}/{mode}/{j}')})
                edge(mode, fid, aid)
                edge('base_declaration', aid, 'decl:' + str(access['base_declaration']))
        if f['subtype'] == 'declaration':
            for pos, d in enumerate(f['declarations']):
                if d is not None:
                    edge('initializes_local', fid, 'decl:' + str(d), tuple_position=pos)
        if f['subtype'] == 'call':
            context = 'call:' + f['id']
            nodes.append({'id': context, 'type': 'call_site', 'unit': f['unit'], 'fact': fid,
                          'callee_name': f['callee_name'], 'implementation_available': f['implementation_available'],
                          'guards': f['guards'], 'evidence': ev(f['source'], f'/facts/{i}')})
            edge('call_at', fid, context)
            if f['callee_declaration'] in unitmap:
                callee = unitmap[f['callee_declaration']]
                edge('invokes', context, callee, context=context, dispatch=f['dispatch'])
                for b in f['bindings']:
                    edge('argument_binding', context, 'decl:' + str(b['formal_declaration']),
                         context=context, caller_unit=f['unit'], callee_unit=callee,
                         position=b['position'], actual=scrub(b['actual']), storage_reference=b['storage_reference'])
                for pos, d in enumerate(f['return_parameters']):
                    edge('return_binding', 'decl:' + str(d), context, context=context, position=pos,
                         semantics='Returned expression value at this call only; not a global equality.')
    byid = {n['id']: n for n in nodes}
    for e in edges:
        e['evidence'] = list(dict.fromkeys(byid[e['source']]['evidence'] + byid[e['target']]['evidence']))
    # Complete source evidence is data, not an additional model-visible input file.
    text = facts['source']['text']
    evidence['evidence:complete-source'] = {'facts_pointer': '/source/text', 'source': {
        'file': 'source-1', 'start_line': 1, 'end_line': len(text.split('\n')), 'text': text}}
    return {'stage': 'source_semantic_graph', 'format': 'solc-facts-graph.v1',
            'source': {k:v for k,v in facts['source'].items() if k != 'text'},
            'coverage': facts['coverage'], 'limitations': facts['limitations'],
            'semantics': {
                'facts': 'SET is a syntactic persistent-storage assignment/delete/increment; CHECK includes require/assert/branch/loop; EFFECT includes calls/returns/emits/opaque assembly; BINDING is local or memory data movement. Classifications do not assert authorization or harm.',
                'execution': 'control_flow edges are intraprocedural, with true/false predicates, loop backedges, return/revert boundaries. requires on execution points constrain successful continuation; every external call, checked arithmetic or opaque body may also revert, rolling back its transaction.',
                'calls': 'invokes and argument_binding connect static declaration targets. context is per call site; instantiate per invocation/loop iteration. Never unify formal values across call sites. Callee exit is required before caller continuation. No expanded interprocedural CFG is supplied.',
                'ordering': 'All facts at a point are within one statement. There is no claimed total order between its operands. Nested-call return dependencies follow embedded expression text. Child fact inventory order is not an evaluation order.',
                'bindings': 'declaration facts plus initializes_local bind storage pointers/memory locals to value expressions at that point. Assignment writes rebind or mutate them later. No SSA/reaching-definitions solver or must-alias closure. Symbolic indices and iteration guards remain unevaluated.',
                'storage': 'reads/writes are occurrence-level syntactic access paths rooted in compiler variable declarations. storage=true means root is a storage reference or state variable, not proof of an exact resolved storage slot. Struct-member storage_declaration nodes are schema fields, not independent deployed state slots.',
                'scope': 'All units in the local flattened file; internal library functions are NOT independently externally callable entrypoints. Interfaces/opaque calls give signatures, not implementations. In particular a field named msgSender is not proven equal to EVM msg.sender without an available outer wrapper.',
            }, 'nodes': nodes, 'edges': edges, 'evidence': evidence}

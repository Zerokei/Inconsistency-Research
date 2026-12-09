"""Bind mandatory caller checks on a maintained scalar identity to local authority."""
from collections import defaultdict
from dataclasses import dataclass, field

from .payees import position, span


def walk(node):
    if isinstance(node, list):
        for child in node:
            yield from walk(child)
    elif isinstance(node, dict) and node.get('nodeType'):
        yield node
        for child in node.values():
            yield from walk(child)


def builtin(node, name):
    return node.get('nodeType') == 'YulFunctionCall' and node['functionName']['name'] == name


def integer(value):
    try:
        return int(value, 16 if value.startswith('0x') else 10)
    except (TypeError, ValueError, AttributeError):
        return None


def assembly_facts(block, declarations):
    """Only literal/constant fixed slots and explicit hash-derived stores are distinguishable."""
    refs = [ref for item in block.get('externalReferences', ())
            for ref in ([item] if 'src' in item else item.values()) if isinstance(ref,dict)]
    external = {ref['src']: declarations.get(ref.get('declaration'), {}) for ref in refs if 'src' in ref}
    nodes = list(walk(block.get('AST')))
    aliases = {}
    reassigned = {v['name'] for n in nodes if n['nodeType'] == 'YulAssignment' for v in n['variableNames']}
    # A block-local immutable alias is usable only if its name has one definition in this assembly.
    for n in nodes:
        if n['nodeType'] == 'YulVariableDeclaration' and len(n['variables']) == 1:
            key = n['variables'][0]['name']
            aliases[key] = None if key in aliases else n.get('value')

    def slot(n, seen=frozenset()):
        if n.get('nodeType') == 'YulLiteral' and n.get('kind')=='number':
            return integer(n.get('value'))
        if builtin(n, 'not'):
            operand = slot(n['arguments'][0], seen)
            return (2**256 - 1) ^ operand if isinstance(operand, int) else None
        if builtin(n, 'keccak256'):
            return 'hash'
        if n.get('nodeType') == 'YulIdentifier':
            var = external.get(n['src'])
            if var:
                value = var.get('value') or {}
                if var.get('constant') and value.get('kind')=='number' and not value.get('subdenomination'):
                    return integer(value.get('value'))
                return None
            key = n['name']
            if key not in reassigned | seen and aliases.get(key):
                return slot(aliases[key], seen | {key})
        return None

    stores = {slot(n['arguments'][0]) for n in nodes if builtin(n, 'sstore')}
    storage_pointers = {ref['src'] for ref in refs if 'src' in ref and (
        ref.get('isSlot') or ref.get('suffix') in ('slot', 'offset')
        or external[ref['src']].get('storageLocation') == 'storage')}
    opaque = (not nodes or any(builtin(n, op) for n in nodes for op in ('delegatecall', 'callcode'))
              or any(v['src'] in storage_pointers for n in nodes if n['nodeType'] == 'YulAssignment'
                     for v in n['variableNames']))
    guard = None
    statements = (block.get('AST') or {}).get('statements', [])
    # Only an unconditional prefix can guard every later operation. Do not walk into branches.
    if statements and statements[0]['nodeType'] == 'YulIf':
        branch = statements[0]
        cond = branch['condition']
        body = branch['body']['statements']
        calls = [s.get('expression', {}) for s in body]
        if (builtin(cond,'iszero') and builtin(cond['arguments'][0],'eq') and calls and builtin(calls[-1],'revert')
                and all(builtin(c,'mstore') and all(a['nodeType']=='YulLiteral' for a in c['arguments'])
                        for c in calls[:-1]) and all(a['nodeType']=='YulLiteral' for a in calls[-1]['arguments'])):
            a,b = cond['arguments'][0]['arguments']
            for caller, read in ((a,b),(b,a)):
                if builtin(caller,'caller') and builtin(read,'sload'):
                    key = slot(read['arguments'][0])
                    if isinstance(key,int) and key >= 2**128:
                        guard = key, branch
    return guard, stores, opaque


def scalar(node, declarations):
    decl = declarations.get(node.get('referencedDeclaration'), {})
    if (node.get('nodeType')=='Identifier' and decl.get('stateVariable') and
            decl.get('typeDescriptions',{}).get('typeString') in ('address','address payable')):
        return ('address',decl['id'])


def description(node, key='typeIdentifier'):
    return node.get('typeDescriptions', {}).get(key, '')


def checked_condition(statement):
    """Return the predicate and its required truth value on successful continuation."""
    expr = statement.get('expression') or {}
    if statement['nodeType'] == 'ExpressionStatement' and expr.get('nodeType') == 'FunctionCall':
        if description(expr['expression']).startswith(('t_function_require_', 't_function_assert_')):
            return expr['arguments'][0], True, expr['arguments'][1:]
    if statement['nodeType'] == 'IfStatement' and not statement.get('falseBody'):
        branch = statement['trueBody']
        body = branch.get('statements', [branch])
        if len(body) == 1:
            reject = body[0]
            call = reject.get('errorCall') or reject.get('expression') or {}
            if (reject['nodeType'] == 'RevertStatement' or
                    description(call.get('expression', {})).startswith('t_function_revert_')):
                return statement['condition'], False, call.get('arguments', ())
    return None


def simple(expr):
    """Side-effect free syntax, including error construction but no user-defined operators."""
    kind = expr.get('nodeType')
    if kind in ('Literal', 'Identifier', 'ElementaryTypeNameExpression'):
        return True
    if kind == 'MemberAccess':
        return simple(expr['expression'])
    if kind == 'UnaryOperation':
        return not expr.get('function') and expr['operator'] in ('!', '-', '~') and simple(expr['subExpression'])
    if kind == 'BinaryOperation':
        return not expr.get('function') and all(simple(expr[k]) for k in ('leftExpression', 'rightExpression'))
    if kind == 'FunctionCall':
        callee = expr['expression']
        return (expr.get('kind') == 'typeConversion' or description(callee).startswith('t_function_error_')
                ) and all(map(simple, expr['arguments']))
    return False


def ungroup(expr):
    while (expr.get('nodeType') == 'TupleExpression' and not expr.get('isInlineArray')
           and len(expr.get('components', ())) == 1 and expr['components'][0]):
        expr = expr['components'][0]
    return expr


def direct_guard(check, reduce):
    test, required, _ = check
    test = ungroup(test)
    while test.get('operator') == '!' and not test.get('function'):
        test, required = ungroup(test['subExpression']), not required
    if test.get('nodeType') != 'BinaryOperation' or test.get('function'):
        return None
    if test['operator'] != ('==' if required else '!='):
        return None
    a, b = (reduce(test[k]) for k in ('leftExpression', 'rightExpression'))
    for caller, key in ((a, b), (b, a)):
        if caller == 'caller' and isinstance(key, tuple):
            return key, test
    return None


def assignment_targets(lhs):
    if lhs['nodeType'] == 'TupleExpression':
        for part in lhs['components']:
            if part:
                yield from assignment_targets(part)
    elif lhs['nodeType'] == 'Conditional':
        for k in ('trueExpression', 'falseExpression'):
            yield from assignment_targets(lhs[k])
    else:
        yield lhs


def state_key(node, decls):
    decl = decls.get(node.get('referencedDeclaration'), {})
    if node.get('nodeType') == 'Identifier' and decl.get('stateVariable'):
        return scalar(node, decls) or ('state', decl['id'])


def literal(node):
    if node.get('kind') == 'bool':
        return int(node['value'] == 'true')
    if node.get('kind') == 'number' and not node.get('subdenomination'):
        return integer(node['value'])


def initial_test(check, decls):
    """A boolean unset or unsigned version zero is the only permitted initial state."""
    expr, required, _ = check
    if expr.get('operator') == '!' and not expr.get('function'):
        expr, required = expr['subExpression'], not required
    if description(expr) == 't_bool' and not required:
        return state_key(expr, decls)
    if expr.get('nodeType') == 'BinaryOperation' and not expr.get('function'):
        left, right = expr['leftExpression'], expr['rightExpression']
        for var, value, swapped in ((left, right, False), (right, left, True)):
            if not description(var).startswith(('t_uint', 't_bool')):
                continue
            op = expr['operator']
            if swapped:
                op = {'<': '>', '>': '<', '<=': '>=', '>=': '<='}.get(op, op)
            if (op, literal(value), required) in {
                ('==', 0, True), ('!=', 0, False), ('<', 1, True), ('>=', 1, False),
                ('<=', 0, True), ('>', 0, False),
            }:
                return state_key(var, decls)
    return None


def increment_target(expr):
    if expr.get('operator') == '++':
        return expr['subExpression']
    if expr.get('operator') == '+=' and literal(expr['rightHandSide']) == 1:
        return expr['leftHandSide']


def checked_increments(fn, decls):
    """Give an increment value one only where every visit directly follows a zero check."""
    result = set()
    for block in walk(fn.get('body')):
        statements = block.get('statements', ())
        for first, second in zip(statements, statements[1:]):
            check = checked_condition(first)
            expr = second.get('expression') or {}
            target = increment_target(expr)
            if target and check and all(map(simple, check[2])):
                key = state_key(target, decls)
                if key and key == initial_test(check, decls):
                    result.add(expr['id'])
    return result


@dataclass
class Effects:
    calls: dict = field(default_factory=lambda: defaultdict(list))
    writes: list = field(default_factory=list)
    opaque: list = field(default_factory=list)


@dataclass
class Prefix:
    gate: tuple | None = None
    latch: tuple | None = None
    before_latch: set = field(default_factory=set)


def constructor(node):
    return node.get('kind') == 'constructor' or node.get('isConstructor', False)


class HostAnalysis:
    def __init__(self, index, host):
        self.index = index
        self.decls = index.decls
        chain = index.hosts.get(host, {}).get('linearizedBaseContracts', ())
        self.bases = [self.decls[b] for b in chain]
        self.members = [n for base in self.bases for n in base.get('nodes', ())]
        self.funcs = [n for n in self.members if n['nodeType'] in ('FunctionDefinition', 'ModifierDefinition')]
        # Traverse solc override edges in reverse C3 order. A common ancestor's
        # final binding is the first most-derived implementation on this host.
        self.family = {}
        self.dispatch = {}
        for node in reversed(self.funcs):
            i = node['id']
            parents = [*node.get('baseFunctions', ()), *node.get('baseModifiers', ())]
            if node.get('superFunction') in self.decls:
                parents.append(node['superFunction'])
            family = self.family[i] = {i}.union(*(self.family.get(b, {b}) for b in parents))
            self.dispatch.update(dict.fromkeys(family, i))
        # Old compilers did not emit override edges for modifiers. If another
        # definition could have the same ABI shape, its effective body is unknown.
        self.ambiguous = set()
        for index_in_chain, base in enumerate(self.bases):
            older = [n for n in base.get('nodes', ()) if n['nodeType'] == 'ModifierDefinition'
                     and 'virtual' not in n]
            for node in older:
                shape = [description(p) for p in node['parameters']['parameters']]
                if any(n['nodeType'] == 'ModifierDefinition' and
                       [description(p) for p in n['parameters']['parameters']] == shape
                       for derived in self.bases[:index_in_chain] for n in derived.get('nodes', ())):
                    self.ambiguous.add(node['id'])
        self.effects, self.prefixes, self.site_roots = {}, {}, {}
        self.rejections = index.rejections[host] = []

    def local_target(self, expr, enclosing):
        ref = expr.get('referencedDeclaration')
        target = self.decls.get(ref, {})
        if target.get('nodeType') not in ('FunctionDefinition', 'ModifierDefinition'):
            return None
        if expr['nodeType'] in ('Identifier', 'IdentifierPath'):
            # Earlier compact ASTs serialize path components with a dot.
            if len(expr.get('nameLocations', ())) > 1 or (
                    expr['nodeType'] == 'IdentifierPath' and '.' in expr.get('name', '')):
                return ref
            return None if ref in self.ambiguous else self.dispatch.get(ref, ref)
        receiver = expr.get('expression') or {}
        if description(receiver).startswith('t_type$_t_contract'):
            return ref  # Explicit Base.f or library call.
        if description(receiver).startswith('t_type$_t_super$'):
            origin = self.decls[enclosing].get('scope')
            suffix = False
            family = self.family.get(ref, {ref})
            for base in self.bases:
                if suffix:
                    for n in base.get('nodes', ()):
                        if self.family.get(n['id'], set()) & family and n.get('body'):
                            return n['id']
                suffix |= base['id'] == origin
            return None
        # Internal library extension method has a statically bound implementation.
        if self.decls.get(target.get('scope'), {}).get('contractKind') == 'library':
            return ref

    def reduce(self, expr, enclosing, seen=frozenset()):
        expr = ungroup(expr)
        key = scalar(expr, self.decls)
        if key:
            return key
        if expr.get('memberName') == 'sender' and description(expr['expression']) == 't_magic_message':
            return 'caller'
        if expr.get('nodeType') != 'FunctionCall' or len(seen) >= 12:
            return None
        args = expr['arguments']
        if (expr.get('kind') == 'typeConversion' and len(args) == 1 and
                all(description(n) in ('t_address', 't_address_payable') for n in (expr, args[0]))):
            return self.reduce(args[0], enclosing, seen | {expr['id']})
        if args:
            return None
        callee = expr['expression']
        if not description(callee).startswith('t_function_internal'):
            return None
        if callee['nodeType'] != 'Identifier' and not description(callee.get('expression', {})).startswith('t_type'):
            return None
        ref = self.local_target(callee, enclosing)
        fn = self.decls.get(ref, {})
        params = fn.get('returnParameters', {}).get('parameters', ())
        if (ref in seen or len(params) != 1 or fn.get('modifiers') or
                fn.get('parameters', {}).get('parameters')):
            return None
        body = (fn.get('body') or {}).get('statements', ())
        if len(body) != 1:
            return None
        stmt = body[0]
        result = stmt.get('expression') or {}
        if stmt['nodeType'] != 'Return':
            if (stmt['nodeType'] != 'ExpressionStatement' or result.get('operator') != '=' or
                    result.get('leftHandSide', {}).get('referencedDeclaration') != params[0]['id']):
                return None
            result = result['rightHandSide']
        return self.reduce(result, ref, seen | {ref})

    def function(self, i):
        if i in self.effects:
            return self.effects[i]
        fn = self.decls[i]
        result = self.effects[i] = Effects()
        if not fn.get('body'):
            result.opaque.append((i, fn))
        increments = checked_increments(fn, self.decls)
        for n in walk(fn):
            kind = n['nodeType']
            if kind == 'Assignment' or kind == 'UnaryOperation' and n['operator'] in ('delete', '++', '--'):
                lhs = n.get('leftHandSide') or n['subExpression']
                # Indirect or compound writes carry an unknown post-value.
                value = literal(n.get('rightHandSide', {})) if n.get('operator') == '=' else None
                if n['id'] in increments:
                    value = 1
                for target in assignment_targets(lhs):
                    if key := state_key(target, self.decls):
                        result.writes.append((key, value if lhs is target else None, i, n))
            if kind == 'InlineAssembly':
                _, stores, opaque = self.index.assembly(n)
                if opaque or None in stores:
                    result.opaque.append((i, n))
                result.writes.extend((key, None, i, n) for key in stores if key is not None)
            if kind == 'BinaryOperation' or kind == 'UnaryOperation':
                if n.get('function') in self.decls:
                    result.calls[n['function']].append(n)
            if kind not in ('FunctionCall', 'ModifierInvocation'):
                continue
            expr = n.get('expression') or n.get('modifierName') or {}
            if expr.get('nodeType') == 'FunctionCallOptions':
                expr = expr['expression']
            typ = description(expr)
            target = self.decls.get(expr.get('referencedDeclaration'), {})
            if typ.startswith(('t_function_baredelegatecall', 't_function_barecallcode')):
                result.opaque.append((i, n))
            elif (typ.startswith('t_function_external') and
                  self.decls.get(target.get('scope'), {}).get('contractKind') == 'library'):
                if target.get('stateMutability') not in ('pure', 'view'):
                    result.opaque.append((i, n))
            elif typ.startswith('t_function_internal') or kind == 'ModifierInvocation':
                ref = self.local_target(expr, i)
                if ref is not None:
                    result.calls[ref].append(n)
                elif target.get('nodeType') != 'ContractDefinition':
                    result.opaque.append((i, n))
            elif target.get('nodeType') == 'FunctionDefinition' and not typ.startswith('t_function_external'):
                # E.g. solc's t_function_delegatecall for external libraries.
                if not (typ.startswith('t_function_delegatecall') and
                        target.get('stateMutability') in ('pure', 'view')):
                    result.opaque.append((i, n))
        return result

    def reachable(self, entry):
        seen, todo = set(), [entry]
        while todo:
            ref = todo.pop()
            if ref not in seen:
                seen.add(ref)
                todo.extend(self.function(ref).calls.keys() - seen)
        return sorted(seen)

    def statements(self, i, seen=frozenset()):
        """Yield only the linear prefix. None is a control-flow or call barrier."""
        if i in seen or len(seen) >= 16:
            yield None
            return
        fn = self.decls[i]
        blocks = []
        for mod in fn.get('modifiers', ()):
            ref = self.local_target(mod['modifierName'], i)
            if ref is None or not all(map(simple, mod.get('arguments') or ())):
                yield None
                return
            body = (self.decls[ref].get('body') or {}).get('statements', ())
            prefix = []
            for statement in body:
                if statement['nodeType'] == 'PlaceholderStatement':
                    break
                prefix.append(statement)
            else:
                prefix.append(None)
            blocks.append((ref, prefix))
        blocks.append((i, (fn.get('body') or {}).get('statements', ())))
        for frame, body in blocks:
            for stmt in body:
                if stmt is None:
                    yield None
                    return
                expr = stmt.get('expression') or {}
                if stmt['nodeType'] == 'ExpressionStatement' and expr.get('nodeType') == 'FunctionCall':
                    callee = expr['expression']
                    if (callee['nodeType'] == 'Identifier' and description(callee).startswith('t_function_internal')
                            and not expr['arguments']):
                        ref = self.local_target(callee, frame)
                        if ref is not None and self.decls[ref].get('body') and not self.decls[ref].get('modifiers'):
                            yield from self.statements(ref, seen | {i})
                            continue
                yield frame, stmt

    def prefix(self, i):
        if i not in self.prefixes:
            self.prefixes[i] = self.scan_prefix(self.statements(i))
        return self.prefixes[i]

    def scan_prefix(self, stream):
        facts, written, tests, aliases = Prefix(), set(), set(), {}

        def operand(expr, frame):
            expr = ungroup(expr)
            if expr.get('nodeType') == 'Identifier' and expr.get('referencedDeclaration') in aliases:
                return aliases[expr['referencedDeclaration']]
            return self.reduce(expr, frame)

        for item in stream:
            if item is None:
                break
            frame, stmt = item
            check = checked_condition(stmt)
            gate = None
            if check and all(map(simple, check[2])):
                gate = direct_guard(check, lambda e: operand(e, frame))
                if not gate:
                    if not simple(check[0]):
                        break
                    key = initial_test(check, self.decls)
                    if key and key not in written:
                        tests.add(key)
            elif stmt['nodeType'] == 'IfStatement' and simple(stmt['condition']):
                # An optional require may revert or continue, but cannot establish a gate.
                arms = [stmt['trueBody'], stmt.get('falseBody')]
                checks = [checked_condition(s) for arm in arms if arm
                          for s in arm.get('statements', [arm])]
                if not all(c and (simple(c[0]) or direct_guard(c, lambda e: operand(e, frame)))
                           and all(map(simple, c[2])) for c in checks):
                    break
            elif stmt['nodeType'] == 'InlineAssembly':
                gate = self.index.assembly(stmt)[0]
                if not gate:
                    break
            elif stmt['nodeType'] == 'VariableDeclarationStatement':
                value = stmt.get('initialValue') or {}
                reduced = operand(value, frame)
                if value and not reduced and not simple(value):
                    break
                declarations = stmt.get('declarations', ())
                for decl in declarations:
                    if decl:
                        aliases.pop(decl['id'], None)
                if reduced and len(declarations) == 1:
                    aliases[declarations[0]['id']] = reduced
            else:
                expr = stmt.get('expression') or {}
                inc = increment_target(expr)
                if inc and (key := state_key(inc, self.decls)) in tests and key not in written:
                    if not facts.latch:
                        facts.latch = key
                        facts.before_latch = written.copy()
                    written.add(key)
                    continue
                lhs = expr.get('leftHandSide') or {}
                if expr.get('nodeType') != 'Assignment' or lhs.get('nodeType') != 'Identifier':
                    break
                rhs = expr['rightHandSide']
                reduced = operand(rhs, frame)
                if not reduced and not simple(rhs):
                    break
                ref = lhs.get('referencedDeclaration')
                aliases.pop(ref, None)
                key = state_key(lhs, self.decls)
                if not key and reduced and expr['operator'] == '=':
                    aliases[ref] = reduced
                if key:
                    value = literal(expr['rightHandSide'])
                    if key in tests and key not in written and expr['operator'] == '=' and value is not None and value > 0:
                        if not facts.latch:
                            facts.latch = key
                            facts.before_latch = written.copy()
                    written.add(key)
            if gate:
                key, site = gate
                if key not in written:
                    facts.gate = key, span(self.index.spans[frame][0], site)
                break
        return facts

    def gates_at(self, frame, site):
        """A lexical branch can guard its own operation without guarding the entry."""
        identity = frame, site['id']
        if identity not in self.site_roots:
            roots = set()
            file = self.index.spans[frame][0]
            _, start, end = span(file, site)
            for block in walk(self.decls[frame].get('body')):
                if block['nodeType'] not in ('Block', 'UncheckedBlock'):
                    continue
                statements = block['statements']
                for offset, stmt in enumerate(statements):
                    _, first, last = span(file, stmt)
                    if first <= start and end <= last:
                        prefix = self.scan_prefix((frame, n) for n in statements[:offset])
                        if prefix.gate:
                            roots.add(prefix.gate[0])
                        break
            self.site_roots[identity] = roots
        return self.site_roots[identity]

    def unguarded_opaque(self, entry, root):
        # Traverse only edges still reachable without a proof of this same root.
        seen, todo = set(), [entry]
        while todo:
            frame = todo.pop()
            if frame in seen:
                continue
            seen.add(frame)
            gate = self.prefix(frame).gate
            if gate and gate[0] == root:
                continue
            effects = self.function(frame)
            for owner, site in effects.opaque:
                if root not in self.gates_at(frame, site):
                    return entry, owner, site
            for target, sites in effects.calls.items():
                if target not in seen and any(root not in self.gates_at(frame, site) for site in sites):
                    todo.append(target)

    def reject(self, reason, root=None, entry=None, site=None):
        row = dict(reason=reason)
        if root is not None:
            row['root'] = root
        if entry is not None:
            row['entry'] = self.index.spans[entry]
        if site:
            row['site'] = span(self.index.spans[site[0]][0], site[1])
        for k in ('site', 'entry'):
            if k in row and row[k][0] in self.index.sources:
                file, start, _ = row[k]
                row[k + '_line'] = self.index.sources[file].count(b'\n', 0, start) + 1
        self.rejections.append(row)

    @staticmethod
    def gated_by(prefixes, entry, roots):
        gate = prefixes[entry].gate
        return gate is not None and gate[0] in roots

    def nominees(self, root, roots, initialized, writers, prefixes, shared_lock):
        """Each acquisition of a nominee must originate with the anchor or its one-shot bootstrap."""
        controlled = {root}
        while True:
            additions = set()
            for candidate in roots - controlled:
                if not isinstance(candidate, tuple):
                    continue
                seeded = candidate in initialized
                for entry, _, _, site in writers.get(candidate, ()):
                    prefix = prefixes[entry]
                    if (self.gated_by(prefixes, entry, controlled) or
                            shared_lock and prefix.latch == shared_lock and candidate not in prefix.before_latch):
                        seeded = True
                    elif not (self.gated_by(prefixes, entry, {candidate}) and clears(site)):
                        break
                else:
                    if seeded:
                        additions.add(candidate)
            if not additions:
                return controlled
            controlled.update(additions)

    def analyze(self, host):
        entries = [n['id'] for n in self.funcs if n.get('body') and not constructor(n)
                   and n['nodeType'] == 'FunctionDefinition' and n.get('visibility') in ('public', 'external')
                   and self.dispatch[n['id']] == n['id']]
        prefixes = {i: self.prefix(i) for i in entries}
        roots = {p.gate[0] for p in prefixes.values() if p.gate}
        for i, p in prefixes.items():
            if not p.gate:
                self.reject('non_dominating_guard', entry=i)
        if not roots:
            return {}
        initialized = {('address', n['id']) for n in self.members if n.get('stateVariable') and n.get('value')}
        for n in self.funcs:
            if constructor(n):
                initialized.update(k for i in self.reachable(n['id']) for k, *_ in self.function(i).writes)
        writers, opaque = defaultdict(list), []
        for entry in entries:
            for i in self.reachable(entry):
                effects = self.function(i)
                for key, value, frame, site in effects.writes:
                    writers[key].append((entry, value, frame, site))
                opaque.extend((entry, frame, site) for frame, site in effects.opaque)
        fixed = {k for k in roots | initialized | writers.keys() if isinstance(k, int)}
        layout = fixed and (any(b.get('storageLayout') for b in self.bases) or any(
            n['nodeType'] == 'ArrayTypeName' and n.get('length')
            for m in self.members if m.get('stateVariable') or m['nodeType'] == 'StructDefinition'
            for n in walk(m)))
        if layout:
            self.reject('unresolved_fixed_slot_layout')
            return {}
        latches = {p.latch for p in prefixes.values() if p.latch and not opaque
                   and not any(isinstance(k, int) for k in writers)
                   and len({v for _, v, *_ in writers[p.latch]}) == 1
                   and all(v is not None and v > 0 for _, v, *_ in writers[p.latch])}
        def init_lock(root, sites):
            if not sites or root in initialized:
                return None
            locks = {prefixes[e].latch for e, *_ in sites}
            if len(locks) == 1 and locks <= latches and all(
                    root not in prefixes[e].before_latch for e, *_ in sites):
                return locks.pop()

        proven = {}
        handovers = defaultdict(dict)
        broken_bootstrap = False
        for root in sorted(roots, key=str):
            accesses = writers.get(root, ())
            ungated = [row for row in accesses if not prefixes[row[0]].gate]
            shared_lock = init_lock(root, ungated)
            if ungated and shared_lock is None:
                entry, _, frame, site = ungated[0]
                self.reject('unprotected_root_write', root, entry, (frame, site))
                if root not in initialized:
                    self.reject('missing_monotonic_init_lock', root, entry, (frame, site))
                broken_bootstrap = True
                continue

            # An opaque write authorized by a nominee is not restricted to a handover.
            unknown = next((op for e in sorted({e for e, *_ in opaque})
                            if (op := self.unguarded_opaque(e, root))), None)
            if unknown:
                self.reject('unguarded_opaque_op', root, unknown[0], unknown[1:])
                continue
            if isinstance(root, tuple):
                alias = next(((e, f, s) for k in fixed for e, _, f, s in writers.get(k, ())
                              if not self.gated_by(prefixes, e, {root})), None)
                if alias:
                    self.reject('unresolved_fixed_slot_alias', root, alias[0], alias[1:])
                    continue
            controlled = self.nominees(root, roots, initialized, writers, prefixes, shared_lock)
            open_writes = [row for row in accesses if not self.gated_by(prefixes, row[0], controlled)]
            if open_writes and not init_lock(root, open_writes):
                e, _, frame, site = next((row for row in open_writes if prefixes[row[0]].gate), open_writes[0])
                self.reject('unprotected_root_write', root, e, (frame, site))
            elif open_writes:
                proven[root] = 'monotonic_lock'
            elif root in initialized:
                proven[root] = 'constructor'
            else:
                self.reject('missing_initial_value', root)
            if root in proven and isinstance(root, tuple):
                for entry, *_ in accesses:
                    gate = prefixes[entry].gate
                    if gate and gate[0] != root and gate[0] in controlled:
                        handovers[entry][root[1]] = proven[root]
        if broken_bootstrap:
            self.reject('host_has_unprotected_identity_write')
            for entry, prefix in prefixes.items():
                if prefix.gate:
                    self.reject('unmaintained_root', prefix.gate[0], entry)
            return {}
        self.index.managed_addresses[host] = {
            k[1]: sorted({prefixes[e].gate[1] for e, *_ in sites})
            for k, sites in writers.items() if isinstance(k, tuple) and k[0] == 'address'
            and not fixed and not opaque and sites and all(prefixes[e].gate and prefixes[e].gate[0] in proven
                                                          for e, *_ in sites)}
        proofs = {}
        for i, p in prefixes.items():
            if not p.gate or p.latch in latches:
                continue
            key, site = p.gate
            proof = dict(credential={'declaration': key[1]} if isinstance(key, tuple) else {'slot': hex(key)},
                         guard=list(site), entry=list(self.index.spans[i]))
            if key in proven:
                proof['initialization'] = proven[key]
            elif i in handovers:
                proof['handover_roots'] = handovers[i]
            else:
                self.reject('unmaintained_root', key, i)
                continue
            proofs[self.index.spans[i]] = proof
        return proofs


def clears(site):
    if site.get('operator') == 'delete':
        return True
    value = site.get('rightHandSide', {})
    if value.get('kind') == 'typeConversion' and len(value['arguments']) == 1:
        value = value['arguments'][0]
    return site.get('operator') == '=' and literal(value) == 0


class EntryOwners:
    def __init__(self, units, sources=None):
        self.sources = sources or {}
        self.hosts, self.decls, self.spans = {}, {}, {}
        for file, unit in units.items():
            for node in walk(unit['ast']):
                kind = node['nodeType']
                if kind == 'ContractDefinition':
                    self.hosts[file, node['name']] = node
                if kind in ('ContractDefinition', 'FunctionDefinition', 'ModifierDefinition', 'VariableDeclaration'):
                    self.decls[node['id']] = node
                    self.spans[node['id']] = span(file, node)
        self.assemblies, self.proofs, self.managed_addresses, self.rejections = {}, {}, {}, {}

    def assembly(self, n):
        if n['id'] not in self.assemblies:
            self.assemblies[n['id']] = assembly_facts(n, self.decls)
        return self.assemblies[n['id']]

    def analyze(self, host):
        return HostAnalysis(self, host).analyze(host)

    def certificate(self, host, model):
        if host not in self.proofs:
            self.proofs[host] = self.analyze(host)
        return self.proofs[host].get(position(model.frames[1]['def']))

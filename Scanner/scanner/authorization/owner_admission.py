"""Bind mandatory caller checks on a maintained scalar identity to local authority."""
from collections import defaultdict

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
    opaque = (not nodes or any(builtin(n, op) for n in nodes for op in ('delegatecall','callcode'))
              or any(ref.get('isSlot') or ref.get('suffix') == 'slot' for ref in refs))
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


def direct_guard(statement, declarations):
    expr = statement.get('expression',{})
    if (expr.get('nodeType')=='FunctionCall' and expr.get('expression',{}).get('typeDescriptions',{}).get(
            'typeIdentifier','').startswith(('t_function_require','t_function_assert')) and expr.get('arguments')
            and all(a['nodeType']=='Literal' for a in expr['arguments'][1:])):
        test, op = expr['arguments'][0], '=='
    elif (statement.get('nodeType')=='IfStatement' and not statement.get('falseBody')):
        branch = statement['trueBody']
        body = branch.get('statements',[branch])
        if len(body)!=1 or body[0]['nodeType']!='RevertStatement':
            return None
        test, op = statement['condition'], '!='
    else:
        return None
    if test.get('nodeType')=='BinaryOperation' and test.get('operator')==op:
        a,b = test['leftExpression'],test['rightExpression']
        for caller,var in ((a,b),(b,a)):
            if (caller.get('memberName')=='sender' and caller['expression'].get('typeDescriptions',{}).get(
                    'typeIdentifier')=='t_magic_message' and (key:=scalar(var,declarations))):
                return key,test


class EntryOwners:
    def __init__(self, units):
        self.hosts = {}
        self.decls = {}
        self.spans = {}
        for file, unit in units.items():
            for node in walk(unit['ast']):
                kind = node['nodeType']
                if kind == 'ContractDefinition':
                    self.hosts[file,node['name']] = node
                if kind in ('ContractDefinition','FunctionDefinition','ModifierDefinition','VariableDeclaration'):
                    self.decls[node['id']] = node
                    self.spans[node['id']] = span(file,node)
        self.summary = {}
        self.proofs = {}
        self.managed_addresses = {}

    def function(self, id_):
        if id_ in self.summary:
            return self.summary[id_]
        node = self.decls[id_]
        calls, stores, opaque = set(), set(), False
        guards = {}
        for n in walk(node):
            kind = n['nodeType']
            if kind in ('Assignment','UnaryOperation'):
                lhs = n.get('leftHandSide') or n.get('subExpression',{})
                if kind=='Assignment' or n.get('operator') in ('delete','++','--'):
                    stores.update(key for target in walk(lhs) if (key:=scalar(target,self.decls)))
            if kind == 'InlineAssembly':
                guard, writes, unknown = assembly_facts(n,self.decls)
                stores.update(writes)
                opaque |= unknown
                if guard:
                    guards[n['id']] = guard
            if kind == 'MemberAccess' and n.get('memberName') in ('delegatecall','callcode'):
                opaque = True
            if kind not in ('FunctionCall','ModifierInvocation'):
                continue
            expr = n.get('expression') or n.get('modifierName') or {}
            ref = expr.get('referencedDeclaration')
            typ = expr.get('typeDescriptions',{}).get('typeString','')
            if self.decls.get(ref,{}).get('nodeType') in ('FunctionDefinition','ModifierDefinition'):
                owner = self.decls.get(self.decls[ref].get('scope'),{})
                external = ' external' in typ
                if external and owner.get('contractKind')=='library':
                    opaque = True
                if not external:
                    calls.add(ref)
            elif expr.get('typeDescriptions',{}).get('typeIdentifier','').startswith('t_function_internal'):
                opaque = True
        statements = (node.get('body') or {}).get('statements',[])
        if statements and (gate:=direct_guard(statements[0],self.decls)):
            guards[statements[0]['id']] = gate
        result = calls, stores, opaque, guards
        self.summary[id_] = result
        return result

    def analyze(self, host):
        contract = self.hosts.get(host,{})
        members = [n for base in contract.get('linearizedBaseContracts',[])
                   for n in self.decls.get(base,{}).get('nodes',[])]
        funcs = [n for n in members if n['nodeType'] in ('FunctionDefinition','ModifierDefinition') and n.get('body')]
        if not any(self.function(n['id'])[3] for n in funcs):
            return {}
        # Custom layouts and statically allocated arrays require explicit slot-layout analysis.
        if (any(self.decls[b].get('storageLayout') for b in contract['linearizedBaseContracts'])
                or any(n.get('nodeType')=='ArrayTypeName' and n.get('length')
                       for field in members if field.get('stateVariable') or field['nodeType']=='StructDefinition'
                       for n in walk(field))):
            return {}
        overrides = defaultdict(set)
        for n in funcs:
            for b in n.get('baseFunctions',[]) + n.get('baseModifiers',[]):
                overrides[b].add(n['id'])

        def prefix(id_, seen=frozenset()):
            if id_ in seen or overrides[id_]:
                return None
            fn = self.decls[id_]
            mods = fn.get('modifiers', ())
            if mods:
                mod = mods[0]
                ref = mod['modifierName'].get('referencedDeclaration')
                if ref in self.decls and self.decls[ref]['nodeType']=='ModifierDefinition' and not mod.get('arguments'):
                    return prefix(ref, seen | {id_})
                return None
            statements = (fn.get('body') or {}).get('statements', [])
            if statements:
                first = statements[0]
                guard = self.function(id_)[3].get(first['id'])
                if guard:
                    key, branch = guard
                    return key, span(self.spans[id_][0],branch)
                expr = first.get('expression',{})
                callee = expr.get('expression',{})
                ref = callee.get('referencedDeclaration')
                if (expr.get('nodeType')=='FunctionCall' and callee.get('nodeType')=='Identifier'
                        and not expr.get('arguments') and self.decls.get(ref,{}).get('visibility') in ('internal','private')):
                    return prefix(ref, seen | {id_})
            return None

        def reachable(id_):
            seen, todo = set(), [id_]
            while todo:
                item = todo.pop()
                if item not in seen:
                    seen.add(item)
                    todo.extend(self.function(item)[0] | overrides[item])
            return seen

        entries = [n for n in funcs if n.get('visibility') in ('public','external') and n.get('kind')!='constructor']
        admitted = {n['id']:p for n in entries if (p:=prefix(n['id']))}
        roots = {p[0] for p in admitted.values()}
        if not roots:
            return {}
        constructors = [i for n in funcs if n.get('kind')=='constructor' for i in reachable(n['id'])]
        initialized = {s for i in constructors for s in self.function(i)[1]}
        initialized.update(('address',n['id']) for n in members if n.get('stateVariable') and n.get('value'))
        maintained = roots & initialized
        writers = defaultdict(list)
        for entry in entries:
            gate = admitted.get(entry['id'])
            for i in reachable(entry['id']):
                _, writes, opaque, _ = self.function(i)
                if opaque or None in writes:
                    return {}
                if any(not isinstance(s,tuple) for s in writes):
                    maintained = {s for s in maintained if not isinstance(s,tuple)}
                for slot in writes:
                    writers[slot].append((entry['id'], gate))
                maintained.difference_update(s for s in writes if not gate or s != gate[0])
        # A mutable address used as an alternative operator is controlled only
        # if every reachable writer starts with a separately maintained gate.
        if all(isinstance(s,tuple) for s in writers):
            self.managed_addresses[host] = {
                s[1]: sorted({site for _, (_,site) in accesses})
                for s, accesses in writers.items() if s[0]=='address'
                and all(gate and gate[0] in maintained for _,gate in accesses)}
        return {self.spans[i]: dict(credential=({'declaration':key[1]} if isinstance(key,tuple) else {'slot':hex(key)}),
                                        guard=list(site),entry=list(self.spans[i]))
                for i,(key,site) in admitted.items() if key in maintained}

    def certificate(self, host, model):
        if host not in self.proofs:
            self.proofs[host] = self.analyze(host)
        return self.proofs[host].get(position(model.frames[1]['def']))

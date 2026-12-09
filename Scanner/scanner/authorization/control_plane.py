"""Classify the business use of a declaration from a single typed compilation."""
from collections import defaultdict

from .semantic_front import SourceIndex, bounds, question, span


CONTROL_PLANE = question(
    'control_plane',
    '根据 declaration、读取和写入片段判断该持久化声明的业务用途。字段声明同时给出所属存储声明。'
    '结合日常交易怎样改变它以及后续业务怎样消费它判断，名称只能辅助理解。',
    '它指定协议身份、角色或业务准入名单，指定持久化受信外部服务、市场、资金去向，'
    '或设定适用于协议或多用户的政策，如费率、价格、奖励速率、阶段开关或分配根。',
    '它随业务交易推进，记录储备、供给、累计积分、时间、流水号、个人资产或额度、'
    '历史或枚举索引，或所给片段不足以确认配置用途。',
)


def children(node):
    for value in node.values():
        if isinstance(value, dict) and 'nodeType' in value:
            yield value
        elif isinstance(value, list):
            yield from (v for v in value if isinstance(v, dict) and 'nodeType' in v)


def storage_reference(node):
    """Follow base expressions. Array/map keys are separate reads."""
    kind = node.get('nodeType')
    if kind == 'IndexAccess':
        return storage_reference(node['baseExpression'])
    if kind == 'MemberAccess':
        root, members = storage_reference(node['expression'])
        member = node.get('referencedDeclaration')
        return (root, (*members, member)) if member is not None else (root, members)
    return node.get('referencedDeclaration'), ()


class DeclarationIndex:
    def __init__(self, units, sources):
        self.source = SourceIndex(units, sources)
        self.nodes = {}
        self.references = defaultdict(set)
        self.types = {}
        self.structs = {}
        self.aliases = {}
        self.reassigned = set()
        self.alias_reads = defaultdict(dict)
        self.contracts = defaultdict(list)
        self.lineages = {}
        self.getter_reads = defaultdict(set)
        self.reads = defaultdict(dict)
        self.initial = defaultdict(list)
        for file, unit in units.items():
            if file in sources:
                self.visit(unit['ast'], file)

    def visit(self, node, file, statement=None, consumer='expression', constructor=False, lhs=False):
        kind = node['nodeType']
        loc = (file, *bounds(node))
        if kind == 'ContractDefinition':
            self.contracts[file].append((*loc[1:], node['id']))
            self.lineages[file, node['name']] = set(node.get('linearizedBaseContracts') or [node['id']])
        if kind == 'VariableDeclaration':
            self.nodes[node['id']] = (loc, node.get('name'))
            self.types[node['id']] = node.get('typeName') or {}
            if node.get('stateVariable') and node.get('value'):
                self.initial[node['id'], ()].append(loc)
        if kind == 'StructDefinition':
            self.structs[node['id']] = {m['name']: m['id'] for m in node['members']}
        if kind == 'VariableDeclarationStatement':
            decls = node.get('declarations', [])
            if len(decls) == 1 and decls[0] and decls[0].get('storageLocation') == 'storage' and node.get('initialValue'):
                self.aliases[decls[0]['id']] = storage_reference(node['initialValue'])
        if kind in ('ModifierDefinition', 'FunctionDefinition'):
            constructor = node.get('kind') == 'constructor' or node.get('isConstructor', False)
        if kind in ('ExpressionStatement', 'VariableDeclarationStatement', 'Return'):
            statement = loc
        if kind in ('IfStatement', 'WhileStatement', 'Conditional', 'ForStatement') and node.get('condition'):
            condition = node['condition']
            self.visit(condition, file, (file, *bounds(condition)), 'condition', constructor)
            for child in children(node):
                if child is not condition:
                    self.visit(child, file, statement, consumer, constructor)
            return
        if kind == 'Assignment':
            left = node['leftHandSide']
            if left['nodeType'] == 'Identifier':
                self.reassigned.add(left.get('referencedDeclaration'))
            if constructor:
                self.initial[storage_reference(left)].append(loc)
            self.visit(left, file, statement, consumer, constructor, node['operator'] == '=')
            self.visit(node['rightHandSide'], file, statement, consumer, constructor)
            return
        if kind == 'FunctionCall':
            expr = node['expression']
            if expr.get('name') in ('require', 'assert') and expr.get('referencedDeclaration', 0) < 0:
                consumer = 'condition'
            elif consumer == 'expression':
                consumer = 'call'
        elif kind == 'Return' and consumer == 'expression':
            consumer = 'return'
        elif kind == 'BinaryOperation' and consumer == 'expression':
            consumer = 'calculation'
        if kind == 'MemberAccess':
            root, fields = storage_reference(node)
            self.references[root].add(fields)
        if statement and kind in ('Identifier', 'MemberAccess') and not lhs:
            root, fields = storage_reference(node)
            if root in self.source.declarations:
                self.reads[root, fields].setdefault(statement, consumer)
            elif root in self.aliases:
                self.alias_reads[root, fields].setdefault(statement, consumer)
            # A typed public getter accessed via another contract references its state declaration.
            ref = node.get('referencedDeclaration')
            if kind == 'MemberAccess' and ref in self.source.declarations:
                self.reads[ref, ()].setdefault(statement, consumer)
                if node['expression'].get('typeDescriptions', {}).get('typeString', '').startswith('contract '):
                    self.getter_reads[ref].add(statement)
        for child in children(node):
            written = lhs and not (kind == 'IndexAccess' and child is node.get('indexExpression'))
            self.visit(child, file, statement, consumer, constructor, written)

    def member_chain(self, decl, fields):
        if not fields:
            return ()
        matches = {ids for ids in self.references[decl]
                   if tuple(self.nodes.get(i, (None, None))[1] for i in ids) == fields}
        if len(matches) == 1:
            return next(iter(matches))
        chain = []
        current = decl
        for field in fields:
            typ = self.types.get(current, {})
            while typ.get('nodeType') in ('Mapping', 'ArrayTypeName'):
                typ = typ['valueType' if typ['nodeType'] == 'Mapping' else 'baseType']
            struct_id = typ.get('referencedDeclaration', (typ.get('pathNode') or {}).get('referencedDeclaration'))
            current = self.structs.get(struct_id, {}).get(field)
            if current is None:
                return None
            chain.append(current)
        return tuple(chain)

    def context(self, host, decl, fields, writers):
        chain = self.member_chain(decl, fields)
        location = self.source.declarations.get(decl)
        if location is None or chain is None:
            return None
        lineage = self.lineages.get(host, set())
        def belongs(loc):
            file, lo, hi = loc
            return any(start <= lo and hi <= stop and ident in lineage
                       for start, stop, ident in self.contracts[file])
        signature = self.source.excerpt(location)
        uses = defaultdict(list)
        reads = self.reads[decl, chain]
        if not reads:
            reads = {}
            for (alias, members), sites in self.alias_reads.items():
                root, prefix = self.aliases[alias]
                if root == decl and (*prefix, *members) == chain and alias not in self.reassigned:
                    reads.update(sites)
        for loc, role in sorted(reads.items()):
            if not belongs(loc) and loc not in self.getter_reads[decl]:
                continue
            snippet = self.source.excerpt(loc)
            if snippet and snippet not in uses[role]:
                uses[role].append(snippet)
        # Take one of each syntactic use before taking a second from any one category.
        reads = [items[i] for i in range(5) for items in uses.values() if i < len(items)][:5]
        writes = []
        for entry, loc in sorted(writers):
            snippet = self.source.excerpt(loc)
            if snippet:
                writes.append([entry, snippet])
        if not signature or not writes:
            return None
        distinct = list(dict.fromkeys(entry for entry, _ in writes))
        examples = [next(row for row in writes if row[0] == entry) for entry in distinct[:5]]
        initial = [s for loc in self.initial[decl, chain] if belongs(loc) and (s := self.source.excerpt(loc))]
        return dict(declaration=signature, fields=[self.source.excerpt(self.nodes[i][0]) for i in chain],
                    reads=reads, writes=examples, initialization=initial[:3])

    def contexts(self, rows):
        writes = defaultdict(set)
        for row in rows:
            entry = row['entry']
            host = (entry['host_file'], entry['host'])
            for view in (row, row.get('arrayPath') or {}):
                ir = view.get('ir', {})
                for effect in ir.get('effects', []):
                    if not effect.get('slot') or not effect.get('at') or effect.get('caught') or effect.get('conditional'):
                        continue
                    frame = effect['f']
                    while frame and ir['frames'][frame]['k'] in ('entry', 'modifier', 'internal', 'library_internal'):
                        frame = ir['frames'][frame]['p']
                    if frame:
                        continue
                    slot = effect['slot']
                    fields = tuple(value for kind, value in slot['seg'] if kind == 'field')
                    writes[host, slot['id'], fields].add((entry['signature'], span(effect['at'])))
        for key, sites in sorted(writes.items()):
            host, decl, fields = key
            yield key, self.context(host, decl, fields, sites)

    def review(self, rows, decider):
        for (host, decl, fields), context in self.contexts(rows):
            answer = decider.binary(context, CONTROL_PLANE) if context else {}
            yield dict(host=host, declaration=decl, fields=fields,
                       outcome={'yes': 'accepted', 'no': 'rejected'}.get(answer.get('choice'), 'incomplete'),
                       proposal=answer, limitation=None if answer.get('choice') else
                       (answer.get('status') or 'missing_context'))

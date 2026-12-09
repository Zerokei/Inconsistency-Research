"""A small typed-AST probe for account write direction. No project names or GT in extraction."""
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import chain


def nodes(node):
    if isinstance(node, dict):
        if 'nodeType' in node:
            yield node
        for value in node.values():
            yield from nodes(value)
    elif isinstance(node, list):
        for value in node:
            yield from nodes(value)


def typ(node):
    return node.get('typeDescriptions', {}).get('typeString', '')


def args(node):
    expr = node['expression']
    params = list(node['arguments'])
    if 'bound_to' in expr.get('typeDescriptions', {}).get('typeIdentifier', ''):
        params.insert(0, expr['expression'])
    return params


def declaration(node):
    return node['expression'].get('referencedDeclaration') if node.get('nodeType') == 'FunctionCall' else None


def mapped(node, declarations):
    if node.get('nodeType') != 'IndexAccess' or typ(node) != 'uint256':
        return False
    while node.get('nodeType') == 'IndexAccess':
        if typ(node['indexExpression']) not in ('address', 'address payable'):
            return False
        node = node['baseExpression']
    return bool(declarations.get(node.get('referencedDeclaration'), {}).get('stateVariable'))


class Functions:
    def __init__(self, trees, units, checked):
        self.decls = {}
        self.files = {}
        self.units = units
        self.checked = checked
        self.cache = {}
        for path, tree in trees.items():
            for n in nodes(tree):
                if 'id' in n:
                    self.decls[n['id']] = n
                    self.files[n['id']] = path

    def snippet(self, n):
        path = self.files[n['id']]
        start, size, _ = map(int, n['src'].split(':'))
        raw = self.units[path]
        return path, raw[:start].count(b'\n') + 1, raw[start:start+size].decode()

    def eligible(self, i):
        f = self.decls.get(i, {})
        if f.get('nodeType') != 'FunctionDefinition' or f.get('stateMutability') != 'pure':
            return False
        params = f['parameters']['parameters']
        out = f['returnParameters']['parameters']
        return (f.get('visibility') in ('internal','private') and f.get('body') is not None
                and not f.get('virtual') and not f.get('modifiers') and len(params) >= 2
                and all(typ(p) == 'uint256' for p in params[:2]) and len(out) == 1 and typ(out[0]) == 'uint256')

    def summary(self, i, stack=()):
        """Straight-line pure arithmetic, including locals, guards and typed helper forwarding."""
        if i in self.cache:
            return self.cache[i]
        if i in stack or not self.eligible(i):
            return None
        f = self.decls[i]
        env = {p['id']: ('parameter', j) for j, p in enumerate(f['parameters']['parameters'])}
        a, b = ('parameter', 0), ('parameter', 1)
        guarded = False

        def expr(n, checked):
            if n.get('nodeType') == 'Identifier':
                return env.get(n['referencedDeclaration'])
            if n.get('nodeType') == 'BinaryOperation':
                x, y = expr(n['leftExpression'], checked), expr(n['rightExpression'], checked)
                if x == a and y == b and n['operator'] in ('-','+'):
                    return (n['operator'], checked or guarded)
            if self.eligible(declaration(n)):
                values = [expr(arg, checked) for arg in args(n)[:2]]
                if values == [a,b]:
                    return self.summary(declaration(n), (*stack,i))
            return None

        def block(body, checked):
            nonlocal guarded
            for s in body['statements']:
                k = s['nodeType']
                if k == 'UncheckedBlock':
                    # Only handle terminal unchecked blocks with an explicit return.
                    return block(s, False) if s is body['statements'][-1] else None
                if k == 'VariableDeclarationStatement' and len(s['declarations']) == 1 and s.get('initialValue'):
                    env[s['declarations'][0]['id']] = expr(s['initialValue'], checked)
                elif k == 'ExpressionStatement':
                    call = s['expression']
                    if call.get('expression',{}).get('name') != 'require' or not call.get('arguments'):
                        return None
                    cond = call['arguments'][0]
                    if cond.get('nodeType') == 'BinaryOperation':
                        left, right = expr(cond['leftExpression'], checked), expr(cond['rightExpression'], checked)
                        guarded |= ((left,right,cond['operator']) in ((b,a,'<='),(b,a,'<'),(a,b,'>='),(a,b,'>')))
                elif k == 'Return' and s.get('expression'):
                    result = expr(s['expression'], checked)
                    return result if result and result[0] in ('+','-') else None
                else:
                    return None
            return None

        self.cache[i] = block(f['body'], self.checked)
        return self.cache[i]

    def packet(self, i):
        # A model only gets a closed, local computation. Unresolved calls are left unclassified.
        f = self.decls[i]
        for n in nodes(f['body']):
            if n['nodeType'] in ('InlineAssembly','FunctionCallOptions','NewExpression'):
                return None
            if n['nodeType']=='FunctionCall' and n['expression'].get('name') not in ('require', 'assert'):
                return None
            if n['nodeType']=='Identifier' and self.decls.get(n.get('referencedDeclaration'),{}).get('stateVariable'):
                return None
        return dict(function=self.snippet(f)[2], arithmetic='uint256', compiler_checked_default=self.checked)


@dataclass
class State:
    env: dict = field(default_factory=dict)
    guards: set = field(default_factory=set)
    epochs: dict = field(default_factory=dict)
    barrier: int = 0

    def fork(self):
        return State(self.env.copy(), self.guards.copy(), self.epochs.copy(), self.barrier)


class WriteProbe:
    def __init__(self, functions, answer):
        self.f = functions
        self.answer = answer
        self.visits = defaultdict(list)

    def cell(self, n, st):
        keys = []
        while n.get('nodeType') == 'IndexAccess':
            keys.append(self.value(n['indexExpression'], st))
            n = n['baseExpression']
        return (n.get('referencedDeclaration'), *reversed(keys))

    def value(self, n, st):
        k = n.get('nodeType')
        if k == 'Identifier':
            i = n['referencedDeclaration']
            return st.env.get(i, ('id',i))
        if k == 'Literal':
            return ('literal', n.get('kind'), n.get('value'))
        if mapped(n, self.f.decls):
            cell = self.cell(n, st)
            return ('read', cell, st.epochs.get(cell[0],0), st.barrier)
        if k == 'MemberAccess':
            return ('member', self.value(n['expression'],st), n['memberName'])
        if k == 'BinaryOperation' and n['operator'] in ('+','-'):
            return ('arithmetic',n['operator'],self.value(n['leftExpression'],st),self.value(n['rightExpression'],st))
        if self.f.eligible(declaration(n)):
            return ('helper',declaration(n),tuple(self.value(a,st) for a in args(n)))
        # type(uint256).max and other identical compile-time type expressions.
        if k == 'FunctionCall' and n['expression'].get('name') == 'type':
            return ('type',typ(n))
        return ('opaque',n.get('id'))

    def opaque_effects(self, expr, st):
        for n in nodes(expr):
            if n['nodeType'] in ('InlineAssembly','NewExpression','FunctionCallOptions'):
                st.barrier += 1
            elif n['nodeType'] == 'FunctionCall':
                callee = n['expression']
                if callee.get('name') in ('require','assert','type') or n.get('kind') == 'typeConversion':
                    continue
                if self.f.decls.get(declaration(n),{}).get('stateMutability') not in ('pure','view'):
                    st.barrier += 1

    def assume(self, st, test, positive):
        if test.get('nodeType') != 'BinaryOperation':
            return True
        x,y = self.value(test['leftExpression'],st),self.value(test['rightExpression'],st)
        op = test['operator']
        if not positive:
            op = {'!=':'==','==':'!=','<':'>=','>':'<=','<=':'>','>=':'<'}.get(op)
        if x == y and op in ('!=','>','<'):
            return False
        if op in ('<','<='):
            x,y,op = y,x,('>' if op == '<' else '>=')
        if op in ('>=','>'):
            st.guards.add((x,y))
        return True

    def classify(self, n, st):
        left,right = n['leftHandSide'], n['rightHandSide']
        cell = self.cell(left, st)
        op = n['operator']
        result = {'stage':'direct', 'direction':'unknown'}
        if op in ('+=','-='):
            result['direction'] = op[0]
            return result
        if op != '=':
            return dict(stage='unknown', direction='unknown')
        if right.get('nodeType') == 'Literal' and right.get('value') == '0':
            return dict(stage='direct', direction='reset')
        value = self.value(right, st)
        if value[0] == 'arithmetic' and value[2] == self.value(left, st):
            return dict(stage='direct', direction=value[1])
        if value[0] != 'helper':
            return dict(stage='unknown', direction='unknown',reason='no bound helper')
        _, callee, operands = value
        v, amount = operands[:2]
        if v[0] != 'read' or v[1] != cell:
            return dict(stage='unknown', direction='unknown',reason='first operand not the same cell')
        fn = self.f.decls[callee]
        path, line, _ = self.f.snippet(fn)
        summary = self.f.summary(callee)
        result = dict(stage='candidate', helper=[path,line], fresh=v==self.value(left,st),
                      has_guard=(v,amount) in st.guards)
        if summary:
            direction, intrinsic = summary
            result.update(origin='static', sign=direction, bounded=intrinsic or (v,amount) in st.guards)
        else:
            context = self.f.packet(callee)
            key, vote = self.answer(context) if context else (None,None)
            result.update(origin='decider' if key else 'unsupported', question=key, answer=vote,
                          sign='-' if vote=='yes' else None, bounded=(v,amount) in st.guards)
        # The subtraction question is conditional. A positive answer alone never proves the guard.
        # '+' is only a structural direction here; no monotonic increase is certified without a bound.
        accepts = result['fresh'] and result['bounded'] and result['sign']=='-'
        result['direction'] = '-' if accepts else 'unknown'
        return result

    def statement(self, s, st):
        k = s['nodeType']
        if k in ('Block','UncheckedBlock'):
            states = [st]
            for statement in s['statements']:
                states = list(chain.from_iterable(self.statement(statement, state) for state in states))
                if len(states) > 512:
                    raise ValueError('path budget exceeded')
            return states
        if k == 'IfStatement':
            test = s['condition']
            self.opaque_effects(test,st)
            out = []
            for take, branch in ((True,s['trueBody']),(False,s.get('falseBody'))):
                child = st.fork()
                if self.assume(child, test, take):
                    out.extend(self.statement(branch, child) if branch else [child])
            return out
        if k in ('Return','RevertStatement','Throw'):
            return []
        if k == 'VariableDeclarationStatement':
            expr = s.get('initialValue')
            if expr:
                self.opaque_effects(expr, st)
            if len(s['declarations'])==1 and expr:
                st.env[s['declarations'][0]['id']] = self.value(expr,st)
        elif k == 'ExpressionStatement':
            n = s['expression']
            self.opaque_effects(n,st)
            if n.get('nodeType')=='FunctionCall' and n['expression'].get('name') in ('require','assert'):
                if not self.assume(st,n['arguments'][0],True):
                    return []
            elif n.get('nodeType') == 'Assignment':
                left, right = n['leftHandSide'], n['rightHandSide']
                if mapped(left,self.f.decls):
                    self.visits[n['id']].append(self.classify(n,st))
                    root = self.cell(left,st)[0]
                    st.epochs[root] = st.epochs.get(root,0)+1
                elif left.get('nodeType') == 'Identifier':
                    st.env[left['referencedDeclaration']] = self.value(right,st) if n['operator']=='=' else ('opaque',n['id'])
        elif k not in ('EmitStatement','PlaceholderStatement'):
            # This bounded experiment does not infer directions through loops or assembly.
            st.barrier += 1
            st.env.clear()
            st.guards.clear()
        return [st]

    def rows(self, tree):
        output = []
        for fn in nodes(tree):
            if fn['nodeType'] != 'FunctionDefinition' or not fn.get('body'):
                continue
            writes = [n for n in nodes(fn['body']) if n['nodeType']=='Assignment'
                      and mapped(n['leftHandSide'],self.f.decls)]
            if not writes:
                continue
            self.statement(fn['body'], State())
            for w in writes:
                path,line,text = self.f.snippet(w)
                distinct = []
                for visit in self.visits[w['id']]:
                    if visit not in distinct:
                        distinct.append(visit)
                if not distinct:
                    distinct.append(dict(stage='unknown', direction='unknown',reason='unsupported path'))
                output.append(dict(path=path,line=line,span=w['src'].split(':')[:2],function=fn['name'],
                                   write=text, alternatives=distinct))
        return output

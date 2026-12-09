"""Source-local proposals, independent of detector selection and risk labels."""
from collections import defaultdict
import json


def question(name, description, yes, no):
    return {name: dict(type='choice', instructions=description, criteria=dict(yes=yes, no=no))}


CREDIT = question('credit', '根据 target、声明和同一声明的其他用法，判断这条写入本身是否为一个账户建立或增加资产、份额、可兑现的权利。仅判断该写入的业务作用。',
                  '该账户得到余额、仓位或以后可领取的记录，包括收方入账。', '仅配置地址、权限、跟踪历史或计算基准，或不能确认增加权益。')
DEBIT = question('debit', '根据 target、声明和同一声明的其他用法，判断这条写入本身是否消耗或移出一个账户已有的资产、份额或可兑现权利。',
                 '该账户原有余额、仓位或可领取的记录被消耗或转出。', '仅修改配置、权限、历史或计算基准，或不能确认消费权益。')
# Imported by the frozen v1 panel reader. Not dispatched by v2.
AUXILIARY = question('auxiliary', '是否有正面源码证据表明 target 本身仅记录配置、授权设置、计数、历史或计算基准？即使这些状态参与后续付款，也请只判断本次写入。',
                     '源码明确支持上述用途，写入本身没有增加或消耗该账户的资产或兑付权利。', '该记录代表资产或兑付权利，或证据不足以确认仅为辅助用途。')
ADMISSION = question('admission', '判断这段条件是否按调用者身份或其被委派的角色限制操作执行。只判断条件含义。',
                     '条件以调用者身份、角色或针对调用者的委派限制执行。', '价格、余额、暂停等业务条件，或不能确认角色检查。')
OPERATION_AUTHORITY = question('operation_authority',
    '根据 Solidity 片段，判断 guard 中受检的调用者身份，是否有权在本次操作中作出 decision 所指的选择。结合入口、条件所在逻辑与实际操作判断权限范围。',
    '角色负责执行这项操作，且其权限包括这个选择。',
    '身份仅影响费率、优惠、结算方式等业务待遇，或源码不足以确认该角色有权作出这个选择。')
QUESTIONS = (CREDIT, DEBIT, ADMISSION, OPERATION_AUTHORITY)


def bounds(node):
    start, length, _ = node['src'].split(':')
    return int(start), int(start) + int(length)


class SourceIndex:
    """Index source spans by compiler declaration identity; keep the model context bounded."""
    def __init__(self, units, sources):
        self.sources = sources
        self.declarations = {}
        self.functions = defaultdict(list)
        self.definitions = {}
        self.calls = defaultdict(list)
        self.branches = {}
        self.reads = defaultdict(list)
        self.assembly = defaultdict(list)
        self.contexts = {}
        for file, unit in units.items():
            if file in sources:
                self.visit(file, unit['ast'])

    def visit(self, file, node, statement=None, definition=None, written=False):
        if not isinstance(node, dict):
            return
        kind = node.get('nodeType')
        if not kind:
            return
        if kind in ('FunctionDefinition', 'ModifierDefinition'):
            definition = (file, *bounds(node))
            body = node.get('body')
            if body:
                header = (file, definition[1], bounds(body)[0])
                self.functions[file].append((definition, header))
                self.definitions[node['id']] = definition
        if kind == 'FunctionCall':
            ref = node['expression'].get('referencedDeclaration')
            if ref is not None:
                self.calls[file].append((*bounds(node), ref))
        if kind == 'IfStatement':
            self.branches[file, *bounds(node['condition'])] = (file, *bounds(node))
        if kind == 'VariableDeclaration' and node.get('stateVariable'):
            self.declarations[node['id']] = (file, *bounds(node))
        if kind == 'YulIf' and definition:
            self.assembly[definition].append((file, *bounds(node)))
        if kind in ('Return', 'ExpressionStatement', 'VariableDeclarationStatement', 'IfStatement'):
            value = node['condition'] if kind == 'IfStatement' else node
            statement = (file, *bounds(value))
        ref = node.get('referencedDeclaration')
        if kind in ('Identifier', 'MemberAccess') and ref is not None and statement and not written:
            spans = self.reads[ref]
            if len(spans) < 16 and statement not in spans:
                spans.append(statement)
        for key, child in node.items():
            lhs = written or (kind == 'Assignment' and key == 'leftHandSide')
            if isinstance(child, dict):
                self.visit(file, child, statement, definition, lhs)
            elif isinstance(child, list):
                for item in child:
                    self.visit(file, item, statement, definition, lhs)

    def excerpt(self, span, limit=600):
        path, lo, hi = span
        if not (0 <= lo < hi <= len(self.sources[path])):
            return ''
        raw = self.sources[path][lo:hi]
        # Never silently remove one end of a long condition or embedded statement.
        return raw.decode().strip() if len(raw) <= limit else ''

    def enclosing(self, loc):
        file, lo, hi = loc
        return next(((body, header) for body, header in self.functions[file]
                     if body[1] <= lo and hi <= body[2]), (None, None))

    def role_context(self, model, guard, effect, kind, credentials):
        cond = model.ir['conds'][guard]
        loc = span(cond['at'])
        check = self.excerpt(loc)
        operation = self.excerpt(span(effect['at']))
        if not check or not operation:
            return None
        enclosing, header = self.enclosing(loc)
        entry = span(model.frames[1]['def'])
        _, entry_header = self.enclosing(entry)
        if not header or not entry_header:
            return None
        helpers = [self.excerpt(self.definitions[ref]) for lo, hi, ref in self.calls[loc[0]]
                   if loc[1] <= lo and hi <= loc[2] and ref in self.definitions]
        path = []
        frame = effect['f']
        while frame > 1:
            call = model.frames[frame]
            if call.get('line'):
                path.append(self.excerpt(span(call['line'])))
            frame = call['p']
        writers = []
        for c in credentials:
            for at in c['maintenance']:
                write = span(at)
                _, writer = self.enclosing(write)
                writers.append([self.excerpt(writer) if writer else '', self.excerpt(write)])
        branch = self.branches.get(loc)
        usage = self.excerpt(enclosing, 1600) or (self.excerpt(branch, 1600) if branch else '')
        if branch and not usage:
            return None
        alternatives = {}
        if cond.get('or'):
            # A merged exit may have credentials on different source lines.
            # Send each successful path with its own required guard polarity.
            branches = []
            for arm in cond['or']:
                checks = []
                for index in arm:
                    item = model.ir['conds'][index]
                    text = item.get('at') and self.excerpt(span(item['at']))
                    if not text or item.get('or'):
                        return None
                    checks.append(dict(condition=text, required_value=item['yes']))
                branches.append(checks)
            alternatives['successful_alternatives'] = branches
        return dict(**alternatives, entry=self.excerpt(entry_header), guard=check, required_value=cond['yes'],
                    guard_context=usage or self.excerpt(header),
                    guard_helpers=list(dict.fromkeys(filter(None, helpers))),
                    maintenance=writers, call_path=list(reversed([v for v in path if v])),
                    decision=kind, operation=operation)

    def write_context(self, declaration, span):
        key = (declaration, span)
        if key in self.contexts:
            return self.contexts[key]
        target = self.excerpt(span)
        if not target:
            return None
        examples = []
        for candidate in self.reads[declaration]:
            if candidate[0] == span[0] and candidate[1] <= span[1] and span[2] <= candidate[2]:
                continue
            value = self.excerpt(candidate)
            if value and value != target and value not in examples:
                examples.append(value)
                if len(examples) == 3:
                    break
        declared = self.declarations.get(declaration)
        context = dict(target=target, declaration=self.excerpt(declared) if declared else '', uses=examples)
        self.contexts[key] = context
        return context


def span(at):
    return at[0], at[3], at[4]


class Proposals:
    def __init__(self, model, index):
        self.index = index
        self.writes = {}
        self.guards = {}
        self.rows = []
        for effect in model.operations.all_effects:
            if 'slot' not in effect or not effect.get('at'):
                continue
            slot = effect['slot']
            if not any(t.startswith(('address', 'contract ')) for t, _ in slot['seg']):
                continue
            op = effect['op']
            clearing = op == 'set' and model.val(effect.get('value')) == '0'
            i = effect['i']
            known_decrease = i in model.snapshot_debits or i in model.local_decreases or (
                model.token is not None and i in model.token.decreases)
            axis = 'debit' if clearing or op in ('subtract', 'delete') or known_decrease else 'credit'
            if op not in ('add', 'append', 'subtract', 'delete', 'set'):
                continue
            ctx = index.write_context(slot['id'], span(effect['at']))
            row = dict(axis=axis, effect=i, site=effect['at'], declaration=slot['id'], outcome='incomplete')
            self.rows.append(row)
            self.writes[effect['i']] = row
            if not ctx:
                row['reason'] = 'source span unavailable or over context bound'
                continue
            positive = model.decider.binary(ctx, DEBIT if axis == 'debit' else CREDIT)
            row['proposal'] = positive
            if positive['choice'] == 'yes':
                row['outcome'] = 'accepted'
            elif positive['choice'] == 'no':
                row['outcome'] = 'rejected'
        for guard, cond in enumerate(model.ir['conds'][1:], 1):
            if cond.get('at') and 'or' not in cond:
                self.guards[guard] = self.guard(model, index, span(cond['at']), guard=guard)
        for frame, call in enumerate(model.frames[1:], 1):
            for loc in index.assembly.get(span(call['def']), ()) if call.get('def') else ():
                self.guard(model, index, loc, assembly_frame=frame)

    def accepted_write(self, effect, axis):
        row = self.writes.get(effect['i'])
        if row and row['axis'] == axis and row['outcome'] == 'accepted':
            return row['proposal']
        return None

    def guard(self, model, index, loc, **identity):
        row = dict(axis='admission', span=list(loc), **identity)
        value = index.excerpt(loc)
        if value:
            row['proposal'] = model.decider.binary(dict(target=value), ADMISSION)
        self.rows.append(row)
        return row

    def owner_admissions(self, graph):
        certificates = []
        owner = getattr(graph.model,'entry_owner',None)
        if owner and 'mandatory contract owner' in graph.provenance:
            for row in self.rows:
                answer = row.get('proposal',{})
                if row.get('span')==owner['guard'] and answer.get('choice')=='yes':
                    certificates.append(dict(guard_span=owner['guard'],proposal=answer['request_sha256'],
                                             proof='mandatory contract owner'))
                    break
        return certificates

    def authorize_role(self, graph, guard, credentials, effect, kind, delegated):
        context = self.index.role_context(graph.model, guard, effect, kind, credentials)
        if not context:
            return dict(status='missing_context', choice=None)
        if delegated:
            context['delegated_role_domain'] = json.loads(json.dumps(delegated))
        answer = graph.model.decider.binary(context, OPERATION_AUTHORITY)
        if answer['choice'] == 'yes':
            sites = [graph.model.ir['conds'][guard]['at']]
            sites.extend(at for c in credentials for at in c['maintenance'])
            graph.designated('chooser', 'U', 'contract caller policy', ('g', guard), sites=sites)
        return answer


def review_roles(graph, effect, kind, candidates, domain):
    proposals = graph.model.proposals
    admissions = proposals.owner_admissions(graph) if proposals else []
    reviews = []
    for guard, credentials in candidates.items():
        delegated = None
        if domain and domain['principal'] != 'S':
            delegated = dict(authority_domain=domain, resource=domain['resource'], principal=domain['principal'],
                             selected=graph.operands['object'], scope=graph.operands['scope'],
                             credentials=credentials, decision=kind)
        answer = (proposals.authorize_role(graph, guard, credentials, effect, kind, delegated) if proposals
                  else dict(status='static_only', choice=None))
        reviews.append(dict(guard=guard, site=graph.model.ir['conds'][guard]['at'], credentials=credentials, review=answer,
                            **({'delegated_role_domain': delegated} if delegated else {})))
        if answer['choice'] == 'yes':
            maintained = any(c['maintenance'] for c in credentials)
            admissions.append(dict(guard=guard, proposal=answer['request_sha256'],
                                   proof='maintained caller policy' if maintained else 'immutable caller'))
    return reviews, admissions

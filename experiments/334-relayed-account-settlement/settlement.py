"""Relate two compiled effects and project their account into the outer request."""
from scanner.authorization.accounts import address_key
from scanner.authorization.graph import Graph
from scanner.authorization.rule import classify
from scanner.authorization.terms import both, path


def payments(model):
    for effect in model.own:
        if effect['k'] != 'asset_transfer_intent' or not effect.get('to'):
            continue
        if effect.get('amount'):
            yield effect, effect['amount']
        elif effect.get('third_argument') and effect.get('return_value') and any(
            model.ir['conds'][i].get('v') == effect['return_value'] and model.ir['conds'][i]['yes']
            for i in model.root_end or ()
        ):
            # transferFrom has a shared selector across token standards.
            # A direct positive Boolean success check binds this three-argument call.
            yield effect, effect['third_argument']


def account_consumption(model, identities):
    """An unchanged quantity reduces the payee's keyed balance and is paid to it."""
    if model.root_end is None or model.ir['limits']['truncated']:
        return
    for payment, amount in payments(model):
        recipient = payment['to']
        if model.values[recipient]['k'] not in ('entry_parameter', 'entry_sender'):
            continue
        serial = identities.get(payment['i'])
        if serial is None:
            continue
        for write in model.writes:
            if (write['op'] != 'subtract' or write['i'] >= payment['i']
                    or identities.get(write['i']) != serial or model.val(write.get('delta')) == '0'):
                continue
            keys = write['slot']['seg']
            if sum(address_key(typ) and value == recipient for typ, value in keys) != 1:
                continue
            if any(w['i'] > write['i'] and w['slot']['id'] == write['slot']['id']
                   and w['slot']['seg'] == keys for w in model.writes):
                continue
            yield write, payment, amount


def append_frame(graph, local, bindings):
    """Copy the inner anonymous DAG into a disjoint namespace, sharing only call operands."""
    mapped = {}
    names = {i: k[1] for k, i in local.ids.items() if k[0] == 'v'}
    symbols = {}
    for i, (op, *args) in enumerate(local.terms):
        name = names.get(i)
        if name in bindings:
            mapped[i] = graph.value(bindings[name])
        elif op == 'integer':
            mapped[i] = graph.value(str(args[0]))
        else:
            if op == 'uf':
                symbol, *args = args
                if symbol not in symbols:
                    # Graph.symbols already contains all outer function symbols.
                    key = ('inner function', symbol)
                    symbols[symbol] = graph.symbols.setdefault(key, len(graph.symbols))
                row = [op, symbols[symbol], *(mapped[a] for a in args)]
            else:
                row = [op, *(mapped[a] for a in args)]
            mapped[i] = graph.intern(('inner term', i), row)
    return mapped


def permission_cell(child, permission):
    """Bind a known caller-keyed word only if the compiled gate reads that cell."""
    matching = [i for i, field in child.state.items()
                if (field['owner'], field['name']) == (permission['contract'], permission['field'])]
    if len(matching) != 1:
        return None
    cell = 'R' + matching[0] + '[U]'
    for i in child.root_end:
        guard = child.guards[i]
        if guard[0] == '=' and cell in guard[1:]:
            return cell
    return None


def decide(parent, child, link, write, payment, amount, permission):
    call = next(e for e in parent.own if e['i'] == link['effect'])
    frame = parent.frames[call['f']]
    receiver = parent.val(call['target'])
    bindings = {f'A{i}': parent.val(v) for i, v in enumerate(frame['args'])}
    bindings.update({'U': 'S', 'S': receiver, 'originTx': 'originTx'})
    holder = bindings.get(child.val(payment['to']))
    if holder != 'U' and holder not in {r for r, _ in parent.inputs.values()}:
        return
    cell = permission_cell(child, permission) if permission else None
    if permission and cell is None:
        return
    # The concrete resource is the bound instance, field path, and all remaining keys.
    keys = [child.val(v) for t, v in write['slot']['seg'] if t != 'field' and v != payment['to']]
    layout = tuple((t, v if t == 'field' else None) for t, v in write['slot']['seg'])
    inner = Graph(child, write, [], child.val(payment['to']))
    inner.path.extend([inner.predicate(child.guards_for(payment)),
                       inner.predicate(('>', child.val(amount), '0'))])
    resource_terms = [inner.value(v) for v in keys]
    if cell:
        inner.path.append(inner.predicate(('=', cell, str(permission['value']))))
    g = parent.decision(call, [receiver, f"slot:{write['slot']['id']}:{layout}"], holder)
    g.basis('object', 'U', "requester's own account")
    # Include both success paths. The intermediate caller's role check is a
    # precondition of the inner effect. Only outer authority can cover the choice.
    g.path.append(g.predicate(both(('distinct', receiver, 'S'), ('distinct', 'U', 'S'),
                                   ('distinct', 'U', receiver))))
    mapping = append_frame(g, inner, bindings)
    g.path.extend(mapping[i] for i in inner.path)
    g.scopes.extend(mapping[i] for i in resource_terms)
    graph = g.export()
    return dict(graph=graph, **classify(graph), holder=holder, payer=child.val(payment['from']),
                debit=write['at'], payment=payment['at'], selection=link['site'],
                resource=write['slot'], quantity=child.val(amount), gate=cell,
                authorization=g.provenance, limitations=sorted(set(parent.ir['unknown']+child.ir['unknown'])))

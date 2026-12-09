"""Transport an observed account consumption through a resolved ordinary call."""
from collections import defaultdict

from .field_use import field_scope
from .graph import Graph
from .influence import derived, operand
from .immutable import local_frame
from .terms import path


def receiver_at_call(parent, call, instance):
    field = parent.values[call['target']]
    decl = field.get('d')
    if field['k'] != 'state_read' or field.get('imprecise') or field.get('o') != [f'state:{decl}']:
        return
    declaration = parent.state.get(str(decl), {})
    hosts = [h for h in instance.get('hosts', ()) if
             (h['source'],h['contract']) == (parent.entry['host_file'],parent.entry['host'])]
    resolved = []
    for h in hosts:
        if h['instance'] != h['code_instance']:
            return
        reads = [r for r in instance['reads'] if r.get('instance') == h['instance'] and
                 r.get('declaration') == dict(source=h['source'], contract=declaration.get('owner')) and
                 r.get('member') == declaration.get('name') and r.get('kind') in ('storage','immutable')]
        if len(reads) != 1 or reads[0]['status'] != 'known':
            return
        read, = reads
        code = read.get('target_code')
        if not code or code['instance'] != read['target'] or read['target'] == h['instance']:
            return
        if read['kind'] == 'storage' and any(e['i'] < call['i'] and
                (e.get('slot',{}).get('id') == decl or e['k'] in
                 ('external_call','low_level_call','contract_creation','native_transfer_intent'))
                for e in parent.effects):
            return
        resolved.append((code['source'],code['contract'],read['evidence']))
    if resolved and len({(s,c) for s,c,_ in resolved}) == 1:
        return (*resolved[0][:2],sorted({e for _,_,e in resolved}))


def append_frame(graph, inner, operands):
    mapped = {}
    names = {i:k[1] for k,i in inner.ids.items() if k[0]=='v'}
    for i,(op,*args) in enumerate(inner.terms):
        if names.get(i) in operands:
            mapped[i] = graph.value(operands[names[i]])
        elif op == 'integer':
            mapped[i] = graph.value(str(args[0]))
        else:
            prefix = [op]
            if op == 'uf':
                symbol,*args = args
                prefix.append(graph.symbols.setdefault(('callee',symbol),len(graph.symbols)))
            mapped[i] = graph.intern(('callee term',i),prefix+[mapped[a] for a in args])
    return mapped


def joined_consumptions(host_models, instance):
    if not instance.get('reads'):
        return
    implementations = defaultdict(list)
    for host, group in host_models.items():
        for child in group:
            if child.claim_fields:
                implementations[(*host,child.entry['signature'])].append(child)
    for group in host_models.values():
        for parent in group:
            for call in parent.own:
                if call['k'] != 'external_call':
                    continue
                frame = parent.frames[call['f']]
                if frame['k'] != 'external' or not local_frame(parent,frame['p']) or parent.val(frame['sender']) != 'S':
                    continue
                target = receiver_at_call(parent,call,instance)
                if not target:
                    continue
                source, contract, evidence = target
                matches = implementations.get((source,contract,frame['n']),())
                if len(matches) != 1:
                    continue
                child, = matches
                receiver = parent.val(call['target'])
                operands = {f'A{i}':parent.val(v) for i,v in enumerate(frame['args'])}
                operands.update(U='S', S=receiver, originTx='originTx')
                for w in child.writes:
                    proof = child.claim_fields.get(w['i'])
                    if not proof or proof.write is not w:
                        continue
                    if child.proposals and not child.proposals.accepted_write(w, 'debit'):
                        continue
                    idx = w['slot']['seg'][proof.coordinate][1]
                    if child.values[idx]['k'] != 'entry_parameter' or child.val(idx) not in operands:
                        continue
                    holder = operands[child.val(idx)]
                    g = parent.decision(call,[receiver],holder)
                    origin=frame['args'][int(child.val(idx)[1:])]
                    derived(g,call,'forwarded account consumed by callee',operand(parent,origin),[call['at'],w['at']])
                    inner = Graph(child,w,field_scope(child,w,proof.coordinate),child.val(idx))
                    inner.path.append(inner.predicate(path(proof.payment['c'])))
                    payment = proof.payment
                    qty = payment.get('amount') or payment.get('quantity') or payment['third_argument']
                    inner.path.append(inner.predicate(('>',child.val(qty),'0')))
                    mapped = append_frame(g,inner,operands)
                    g.path.extend(mapped[i] for i in inner.path)
                    g.scopes.extend(mapped[i] for i in inner.scopes)
                    g.operands['scope'].extend(operands.get(s,s) for s in inner.operands['scope'])
                    g.held('chooser',holder,'own settled account')
                    transport = dict(scenario=instance['scenario'],phase=instance['phase'],
                                     receiver_source=source,receiver_contract=contract,evidence=evidence,
                                     signature=frame['n'],call=call['at'])
                    yield parent,('E1','relayed account debit',{**call,'at':w['at']},g,
                                  dict(transport=transport,field_use=proof.evidence()))

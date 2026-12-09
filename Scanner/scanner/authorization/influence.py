"""Source map for a caller's influence on one particular protected decision."""
from collections import defaultdict
from .asset_choice import checks


def selectors(model, arms):
    outcomes = defaultdict(lambda: defaultdict(set))
    for guards, ref in arms:
        for i in guards:
            guard = model.ir['conds'][i]
            if guard.get('v'):
                outcomes[guard['v']][guard['yes']].add(model.val(ref))
    for guards, ref in arms:
        for i in guards:
            guard = model.ir['conds'][i]
            test = guard.get('v')
            if test and outcomes[test][not guard['yes']] - {model.val(ref)}:
                yield test, guard['at']


def operand(model, ref, seen=frozenset()):
    """Keep only entry identities attached to the selected IR value, not sibling operands."""
    if not ref or ref in seen:
        return []
    value = model.values[ref]
    if value.get('imprecise'):
        return []
    seen = seen | {ref}
    if value['k']=='internal_result' and value.get('r'):
        return operand(model,model.frames[value['r']]['out'],seen)
    if arms := value.get('alt'):
        inputs = []
        for _,part in arms:
            for item in operand(model,part,seen):
                if item not in inputs:
                    inputs.append(item)
        # Only a guard with opposing outcomes selecting distinct values is a selector.
        for test,site in selectors(model,arms):
            for origin in operand(model,test,seen):
                item = {**origin,'guard_site':site}
                if item not in inputs:
                    inputs.append(item)
        return inputs
    inputs = []
    for origin in value.get('o', ()):
        if origin in model.inputs:
            role, name = model.inputs[origin]
            inputs.append(dict(role=role, name=name, declaration=int(origin.split(':')[1])))
        elif origin=='sender:entry':
            inputs.append(dict(role='U', origin='msg.sender'))
        elif origin=='value:entry':
            inputs.append(dict(role='U', origin='msg.value'))
    if value['k']=='member' and value['s']=='tx.origin':
        inputs.append(dict(role='originTx',origin='tx.origin'))
    return inputs


def fixed_value(term):
    return term=='S' or term.isdecimal() or (
        term.startswith('0x') and len(term)>2 and all(c in '0123456789abcdefABCDEF' for c in term[2:]))


def selected(graph, effect, field, ref, *, execution=None):
    """A value choice needs a data dependency. Executing a protected effect is a separate axis."""
    model = graph.model
    obj = graph.operands['object']
    if obj=='missing' or not effect.get('at') or (ref and model.values[ref].get('imprecise')):
        graph.influence_gap = f'incomplete source operand for {field}'
        return
    if ref and model.values[ref]['k']=='internal_result':
        frame = model.values[ref].get('r')
        if not frame or not model.frames[frame].get('out'):
            graph.influence_gap = f'unresolved return for {field}'
            return
    inputs = operand(model,ref)
    if inputs and obj in {role for role,_ in model.inputs.values()}:
        # A mandatory equality can remove the choice even when the value came
        # directly from calldata. Disjunctive and opposite guards remain separate.
        equalities = checks(model,model.guards_for(effect))
        if any(obj in pair and any(map(fixed_value,pair)) for pair in equalities):
            inputs = []
    if inputs and ref and model.val(ref)==obj and obj not in ('S','0'):
        mode = 'identity' if obj in ('U','originTx') else 'operand'
        graph.influence = dict(mode=mode, field=field, value=obj, inputs=inputs, ir_value=ref)
    elif execution:
        graph.influence = dict(mode='execution', field=field, value=obj, action=execution,
                               inputs=[dict(role='U',origin='entry invocation')])
    if graph.influence:
        graph.influence.update(frame=effect['f'], site=effect['at'])


def derived(graph, effect, field, inputs, sites):
    """Carry a multi-effect derivation already checked by its producer into the same source map."""
    if inputs and sites and all(sites) and effect.get('at') and graph.operands['object']!='missing':
        graph.influence = dict(mode='derived', field=field, value=graph.operands['object'],
                               inputs=inputs, via=sites, frame=effect['f'], site=effect['at'])


def witness(graph):
    if not graph.influence:
        return
    frame = graph.influence['frame']
    path = []
    while frame:
        call = graph.model.frames[frame]
        path.append(dict(frame=frame,site=call['line'] or call['def']))
        frame = call['p']
    return dict(**graph.influence,call_path=list(reversed(path)))

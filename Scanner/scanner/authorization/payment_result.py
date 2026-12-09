"""Source evidence that the particular transfer succeeded on the path to a response."""
from .immutable import local_frame
from .terms import TRUE, FALSE, both, either, path


def requires_success(model, payment, guard):
    refs = model.references
    test = refs.get('tests', {}).get(str(guard))
    cond = model.ir['conds'][guard]
    if not test or not local_frame(model,cond['f']):
        return False
    pending = [(test,cond.get('yes') is True)]
    seen = set()
    terms = refs['terms']
    while pending:
        ref, holds = pending.pop()
        if (ref,holds) in seen:
            continue
        seen.add((ref,holds))
        term = terms[ref]
        if term == ['external',payment['f']]:
            if holds:
                return True
        elif term[0]=='not':
            pending.append((term[1],not holds))
        elif term[0]=='op':
            op, _, left, right = term[1:5]
            if (op,holds) in (('&&',True),('||',False)):
                pending.extend(((left,holds),(right,holds)))
            elif op in ('==','!='):
                for child, literal in ((left,right),(right,left)):
                    if terms[literal] and terms[literal][0]=='bool':
                        pending.append((child,terms[literal][1] == (holds == (op=='=='))))
    return False


def success_guards(model, payment, effect):
    """Unconditional checks in the successful continuation, including checks after the write."""
    for guard in sorted(set(effect['c']).union(model.root_end or ())):
        if requires_success(model,payment,guard):
            yield guard


def success_at(model, payment, effect):
    observation = model.references.get('effects',{}).get(str(payment['i']))
    if not observation or payment.get('caught'):
        return FALSE
    if payment['k']=='native_transfer_intent' and payment.get('dispatch')=='transfer':
        return TRUE
    if payment['k']=='asset_transfer_intent':
        # EVM call success alone says nothing about the ERC20 return data.
        if model.frames[payment['f']]['k']!='external':
            return FALSE
        if observation.get('voidReturn'):
            return TRUE
        if not observation.get('booleanReturn'):
            return FALSE

    def checked(guards):
        alternatives = []
        for guard in guards:
            cond = model.ir['conds'][guard]
            if requires_success(model,payment,guard):
                alternatives.append(('g',guard))
            elif cond.get('or'):
                alternatives.extend(both(path(arm),checked(arm)) for arm in cond['or'])
        return either(*alternatives)

    return checked(set(effect['c']).union(model.root_end or ()))

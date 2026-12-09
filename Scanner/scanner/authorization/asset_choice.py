"""Project evidence on the choice of an asset spent from the executing contract."""
from dataclasses import dataclass
from scanner.authorization.terms import both, path

@dataclass(frozen=True)
class Spend:
    source: str
    asset: str
    fixed_asset: bool

def configured(model, index, active=frozenset()):
    if not index or index in active:
        return False
    value = model.values[index]
    if value.get('imprecise'):
        return False
    if value['k']=='internal_result' and value.get('r'):
        return configured(model,model.frames[value['r']]['out'],active|{index})
    if value.get('alt'):
        alternatives = value['alt']
        shared = set.intersection(*(set(c) for c,_ in alternatives))
        for conds, part in alternatives:
            if not configured(model,part,active|{index}):
                return False
            for guard in set(conds)-shared:
                predicate = model.ir['conds'][guard]
                if 'or' in predicate or not predicate.get('v'):
                    return False
                origins = model.values[predicate['v']].get('o',[])
                if not origins or not all(o.startswith('state:') for o in origins):
                    return False
        return True
    origins = value.get('o',[])
    if value['k'] not in ('member','state_read') or not origins:
        return False
    written = {w['slot']['id'] for w in model.writes}
    return all(o.startswith('state:') and int(o[6:]) not in written for o in origins)

def spend(model, effect):
    if effect['k']!='asset_transfer_intent' or not all(effect.get(k) for k in ('from','to','asset')):
        return
    source = model.val(effect['from'])
    if source!='S' or not configured(model,effect['to']):
        return
    index = effect['asset']
    asset = model.val(index)
    fixed = configured(model,index)
    # Bind the decision to an actual entry address, including one forwarded
    # through local aliases and internal returns. Opaque derived calls stay open.
    direct = {role for role,_ in model.inputs.values()}
    if fixed or asset in direct:
        return Spend(source,asset,fixed)

def checks(model, condition, positive=True):
    """Address equalities required at this effect, in negation-normal form."""
    op,*xs = condition
    if op=='g':
        return checks(model,model.guards[xs[0]],positive)
    if op=='not':
        return checks(model,xs[0],not positive)
    if op in ('and','or'):
        parts = [checks(model,x,positive) for x in xs]
        conjunction = (op=='and') == positive
        return set.union(*parts) if conjunction else set.intersection(*parts)
    if (op,positive) in (('=',True),('distinct',False)):
        return {tuple(sorted(xs))}
    return set()

def routes(model, index, seen=frozenset()):
    """Recover the guards of each materialized address from the compiler IR."""
    if index in seen:
        return
    value = model.values[index]
    child = model.frames[value['r']]['out'] if value['k']=='internal_result' and value.get('r') else None
    if child:
        yield from routes(model,child,seen|{index})
    elif value.get('alt'):
        for guards,part in value['alt']:
            for address,other in routes(model,part,seen|{index}):
                yield address,tuple(dict.fromkeys((*guards,*other)))
    else:
        yield model.val(index),()

@dataclass(frozen=True)
class AssetChoice:
    effect: dict
    source: str
    recipient: str
    asset: str
    route: tuple
    bindings: tuple


def facts(model):
    # Only a proven control-flow comparison against a stored address can bind
    # this choice. Comparing an input to an unrelated call result is insufficient.
    addresses = set()
    for i,value in enumerate(model.values[1:],1):
        origins = value.get('o',[])
        if value['k']!='state_read' or len(origins)!=1 or not configured(model,i):
            continue
        decl = model.state[origins[0].removeprefix('state:')]
        if decl['type'].startswith(('address','contract ')):
            addresses.add(model.val(i))
    for effect in model.own:
        fact = spend(model,effect)
        if not fact:
            continue
        for recipient,guards in routes(model,effect['to']):
            condition = both(model.guards_for(effect),path(guards))
            bindings = []
            if fact.fixed_asset:
                bindings.append(('object',fact.asset,'configured asset'))
            for left,right in sorted(checks(model,condition)):
                for subject,bound in ((left,right),(right,left)):
                    if bound not in addresses:
                        continue
                    if subject == 'U':
                        bindings.append(('chooser',bound,'caller bound by path'))
                    if subject == fact.asset and not fact.fixed_asset:
                        bindings.append(('object',bound,'asset bound by path'))
            yield AssetChoice(effect,fact.source,recipient,fact.asset,guards,tuple(bindings))

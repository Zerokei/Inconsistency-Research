"""Payment observations used by exchange, claim and refund certificates."""
from ..static_facts import local_frame
from .payment_result import success_at
from .quota import checked_operands
from .terms import FALSE, TRUE


def observation(model, effect):
    return model.references.get('effects', {}).get(str(effect['i']), {})


def committed(model, payment, at):
    """A checked bool, a verified forwarding implementation, or a reverting native transfer."""
    if payment.get('caught') or payment.get('conditional') or not local_frame(model, model.frames[payment['f']]['p']):
        return FALSE
    obs = observation(model, payment)
    if obs.get('checkedWrapper') or obs.get('checkedBytes'):
        return TRUE
    if payment['k'] == 'asset_transfer_intent' and (not obs.get('booleanReturn') or
            model.frames[payment['f']]['n'] not in ('transferFrom(address,address,uint256)', 'transfer(address,uint256)')):
        return FALSE
    return success_at(model, payment, at)


def balance_delta(model, amount, payment, incoming):
    """Net balance measured on the same token and host immediately around the transfer."""
    refs = model.references
    terms = refs['terms']
    asset = observation(model,payment).get('asset')
    if not asset or (terms[asset][0] != 'arg' and not (
            terms[asset][0]=='state' and terms[asset][1] in model.stable_asset_slots)):
        return False
    operands = checked_operands(terms, amount, '-')
    if not operands or not model.compiler_version.startswith('0.8.'):
        return False
    lookups = []
    for ref in operands if incoming else reversed(operands):
        term = terms[ref]
        if term[0] != 'external':
            return False
        frame = model.frames[term[1]]
        rows = [e for e in model.own if e['f'] == term[1] and e['k'] == 'external_call']
        if frame['n'] != 'balanceOf(address)' or len(rows) != 1:
            return False
        read = observation(model, rows[0])
        if (read.get('mutability') != 'view' or not read.get('target') or
                read['target'] != observation(model, payment).get('asset') or
                len(read['args']) != 1 or terms[read['args'][0]] != ['self']):
            return False
        lookups.append(rows[0]['i'])
    after, before = lookups
    if not before < payment['i'] < after:
        return False
    return all(e['i'] == payment['i'] or not before < e['i'] < after
               for e in model.own if 'slot' in e or e['k'] in ('external_call', 'low_level_call',
                   'contract_creation', 'asset_transfer_intent', 'native_transfer_intent'))


def asset_role(model, payment):
    return 'native' if payment['k'] == 'native_transfer_intent' else model.val(payment.get('asset') or payment.get('target'))


def stable_amount(terms, ref):
    return ref and terms[ref][0] in ('arg', 'num', 'callValue')

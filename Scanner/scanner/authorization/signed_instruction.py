"""Bind a locally verified instruction to the exact permission cell and its new value."""
from ..static_facts import local_frame

PERMIT_TYPEHASH = str(int('6e71edae12b1b97f4d1f60370fef10105fa2faae0126114a169c64845d6126c9',16))


def grant_instruction(model, permission):
    refs = model.references
    store = permission.store
    if (not model.token.domains or store['syntax'] != '=' or refs.get('opaqueStorage')
            or model.ir['unknown'] or model.root_end is None
            or any(not local_frame(model, i) for i in range(1, len(model.frames)))):
        return
    terms = refs['terms']
    written_owner, spender = permission.keys
    amount = store['value']
    if not all(ref and terms[ref][0] == 'arg' for ref in (spender, amount)):
        return
    checks = []
    for k in dict.fromkeys([*store['c'], *model.root_end]):
        test = refs['tests'].get(str(k))
        if test and local_frame(model, model.ir['conds'][k]['f']):
            checks.extend((k, op, a, b) for op,a,b in model.token.comparisons(model,k,test))
    for signer_guard,op,a,b in checks:
        if op != '==' or not a or not b:
            continue
        owner, signer = (a,b) if terms[a][0] == 'arg' else (b,a)
        if terms[owner][0] != 'arg':
            continue
        recover = terms[signer]
        if recover[0] != 'ecrecover' or len(recover) not in (5,6):
            continue
        envelope = preimage(terms, recover[1], 'abiencodepacked')
        if len(envelope) != 3 or terms[envelope[0]] != ['typedPrefix']:
            continue
        domain = terms[envelope[1]]
        if domain[0] not in ('state','domainMethod') or domain[1] not in model.token.domains:
            continue
        message = preimage(terms, envelope[2], 'abiencode')
        if (len(message) != 6 or terms[message[0]] != ['num',PERMIT_TYPEHASH]
                or message[1:4] != [owner,spender,amount]):
            continue
        key_guards = []
        if written_owner not in (owner, signer):
            # Reference IR preserves a local alias of an entry operand. Mutable
            # storage reads alone do not establish the value at the write.
            if terms[written_owner][0] not in ('arg','caller','self'):
                continue
            key_guards = [k for k,op,a,b in checks if op == '==' and
                          (a == written_owner and b in (owner,signer) or b == written_owner and a in (owner,signer))]
            if not key_guards:
                continue
        nonce, deadline = message[4:]
        cell = terms[nonce]
        if cell[0] != 'index' or cell[2] != owner or terms[cell[1]][0] != 'state':
            continue
        # A second write through a different key can alias this owner's nonce.
        nonce_root = cell[1]
        writes = [s for s in refs['stores'] if terms[s['ref']][0]=='index' and terms[s['ref']][1]==nonce_root]
        if len(writes) != 1 or writes[0]['ref'] != nonce or writes[0]['syntax'] != '++' or writes[0]['seq'] >= refs['guardOrder'][str(signer_guard)]:
            continue
        guards = set(store['c']).union(model.root_end)
        if not set(writes[0]['c']).issubset(guards):
            continue
        alive = [k for k,op,a,b in checks if ((a == deadline and op in ('>','>=')
                 and terms[b] == ['block','timestamp']) or (b == deadline and op in ('<','<=')
                 and terms[a] == ['block','timestamp']))]
        nonzero = [k for k,op,a,b in checks if op == '!=' and
                   (a in (signer,owner) and terms[b] == ['num','0']
                    or b in (signer,owner) and terms[a] == ['num','0'])]
        if alive and nonzero:
            return dict(guards=sorted({signer_guard,alive[0],nonzero[0],*key_guards[:1]}),domain=domain[1],
                        signed_fields=[model.token.account(model,owner),model.token.account(model,spender),
                                       model.token.account(model,amount),f'nonce:{terms[cell[1]][1]}:{nonce}',
                                       model.token.account(model,deadline) or f'term:{deadline}'],
                        owner=model.token.account(model,owner),spender=model.token.account(model,spender),
                        value=model.token.account(model,amount),nonce=writes[0]['at'],grant=store['at'])


def preimage(terms, ref, encoding):
    hashed = terms[ref]
    if hashed[0] == 'keccak256' and terms[hashed[1]][0] == encoding:
        return terms[hashed[1]][1:]
    return []

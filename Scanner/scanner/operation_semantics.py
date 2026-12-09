"""Attach cached semantic answers to source-bound operations. Does not create graph edges."""
def credit_at(model, write, kind=None):
    file, _, _, start, end = write['at']
    statement = model.source[file][start:end].decode()
    statement = ' '.join(s.split('//')[0].strip() for s in statement.splitlines()).rstrip(';')+';'
    answer = model.decider.choose(statement)
    row = dict(at=write['at'], **answer)
    if kind:
        row['kind'] = kind
    if row not in model.semantic_sites:
        model.semantic_sites.append(row)
    return answer


def interpret_settlements(models):
    known_credits = set()
    for model in models:
        for write in model.writes:
            fact = model.operations.settlements.get(write['i'])
            if not model.proposals and write['i'] in model.operations.claim_posts and not fact and not model.eligible_ledger(write):
                # Ask about the posted account balance. A positive answer never
                # proves that the offset write occurred, or who authorized it.
                credit_at(model,write)
            if fact and fact['role']=='accrual':
                answer = (model.proposals.accepted_write(write, 'credit') if model.proposals
                          else credit_at(model,write,'accrual credit'))
                if answer and answer['choice']=='yes':
                    model.economic_writes.add(write['i'])
                    known_credits.add(tuple(write['at']))
    for model in models:
        for effect,fact in model.operations.settlements.items():
            if any(tuple(site) in known_credits for site in fact.get('accrual_sites',())):
                model.economic_writes.add(effect)

"""Typed, single-cell arithmetic on an account ledger."""
from dataclasses import dataclass


@dataclass
class Movement:
    effect: dict
    store: dict
    keys: tuple
    sign: str
    amount: int
    bounded: bool


class AccountArithmetic:
    def __init__(self, refs):
        self.refs = refs
        self.terms = refs.get('terms', [])

    def comparisons(self, model, index, ref):
        # Only descend into connectives whose outcome forces both operands.
        stack = [(ref, model.ir['conds'][index]['yes'] is True)]
        visited = set()
        opposite = {'<':'>=', '>':'<=', '<=':'>', '>=':'<', '==':'!=', '!=':'=='}
        while stack:
            key, positive = stack.pop()
            if (key,positive) in visited:
                continue
            visited.add((key,positive))
            term = self.terms[key]
            if term[0] == 'not':
                stack.append((term[1],not positive))
            elif term[0] == 'op':
                _, op, _, left, right, *_ = term
                if (op,positive) in (('&&',True),('||',False)):
                    stack.extend(((left,positive),(right,positive)))
                elif op in opposite:
                    yield op if positive else opposite[op], left, right

    def movement(self, model, w, s, keys, writes):
        move = Movement(w, s, keys, '', 0, False)
        ref = s['ref']
        if s['syntax'] in ('-=', '+=') and s['operand']:
            move.sign, move.amount = s['syntax'][0], s['operand']
            unchecked = s['unchecked']
        else:
            term = self.terms[s['value']] if s['value'] else []
            if (s['syntax'] != '=' or len(term) != 6 or term[:1] != ['op'] or term[1] not in ('+','-')
                    or term[2] != 'uint256' or term[3] != ref):
                return move
            move.sign, move.amount, unchecked = term[1], term[4], term[5]
        reads = [r['seq'] for r in self.refs['reads'] if r['ref']==ref and r['seq'] < s['seq']]
        prior = [self.refs['effects'].get(str(v['i']), {}).get('seq') for v in writes if v['i'] < w['i']]
        if (s['syntax'] == '=' and not reads) or any(v is None or (reads and v >= min(reads)) for v in prior):
            move.sign = ''
            return move
        version = model.compiler_version.split('.')
        if len(version)>=2 and version[0]=='0' and version[1].isdigit() and int(version[1]) >= 8 and not unchecked:
            move.bounded = True
        # A state-dependent limit can change between the test and the write.
        if self.terms[move.amount][0] not in ('arg','num'):
            return move
        for guard in w['c']:
            term = self.refs['tests'].get(str(guard))
            if not term or self.refs['guardOrder'][str(guard)] >= s['seq']:
                continue
            for op, left, right in self.comparisons(model, guard, term):
                if ((left,right)==(ref,move.amount) and op in ('>=','>') or
                        (right,left)==(ref,move.amount) and op in ('<=','<')):
                    move.bounded = True
        return move

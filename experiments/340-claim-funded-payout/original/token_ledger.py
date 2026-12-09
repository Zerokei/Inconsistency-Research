"""Typed, host-scoped evidence relating allowance changes and token balance movements."""
from collections import defaultdict
from dataclasses import dataclass

from .terms import both, either, path


@dataclass
class Movement:
    effect: dict
    store: dict
    keys: tuple
    sign: str
    amount: int
    bounded: bool


class LedgerEvidence:
    def __init__(self, model, slots):
        self.balance_slot = slots.get("balance")
        self.permissions = {}
        self.decreases = {}
        self.funding = defaultdict(list)
        self.refs = model.references
        self.terms = self.refs.get('terms', [])
        if not self.terms or not any(slots.values()) or model.ir['limits']['truncated'] or model.root_end is None:
            return
        # External execution, assembly and unresolved writes can invalidate a snapshot.
        if model.ir['unknown'] or any(f['k'] not in ('entry', 'internal', 'modifier', 'library_internal')
                                      for f in model.frames[1:]):
            return
        if any(e['k'] in ('external_call','low_level_call','contract_creation','native_transfer_intent')
               for e in model.effects):
            return
        stores = defaultdict(list)
        for s in self.refs['stores']:
            stores[s['f'], tuple(s['at'])].append(s)
        by_slot = defaultdict(list)
        for w in model.writes:
            slot = w['slot']['id']
            if slot not in slots.values():
                continue
            by_slot[slot].append(w)
        moves = {}
        for slot, writes in by_slot.items():
            depth = 2 if slot == slots.get('allowance') else 1
            for w in writes:
                hits = stores.get((w['f'], tuple(w['at'] or ())), [])
                if len(hits) != 1 or model.val(model.frames[w['f']]['at']) != 'S':
                    continue
                s = hits[0]
                cell = s['ref']
                keys = []
                for _ in range(depth):
                    if self.terms[cell][0] != 'index':
                        break
                    _, cell, key = self.terms[cell]
                    keys.insert(0, key)
                if len(keys) != depth or self.terms[cell] != ['state', slot]:
                    continue
                move = self.movement(model, w, s, tuple(keys), writes)
                moves[w['i']] = move
                if depth == 2:
                    self.permissions[w['i']] = move
                elif move.sign == '-' and move.bounded and w['op'] == 'set':
                    self.decreases[w['i']] = move
        balance = by_slot.get(slots.get('balance'), [])
        if len(balance) != 2 or any(w['i'] not in moves for w in balance):
            return
        debit, credit = sorted((moves[w['i']] for w in balance), key=lambda m:m.sign, reverse=True)
        if (debit.sign, credit.sign) != ('-', '+') or not debit.bounded or debit.amount != credit.amount:
            return
        if self.terms[debit.amount][0] not in ('arg','num') or debit.keys == credit.keys:
            return
        owner = self.account(model, debit.keys[0])
        if owner is None:
            return
        self.funding[credit.effect['i']].append((owner, 'paired balance debit', path(debit.effect['c'])))
        changes = by_slot.get(slots.get('allowance'), [])
        if len(changes) != 1:
            return
        spend = self.permissions.get(changes[0]['i'])
        if (not spend or spend.sign != '-' or not spend.bounded or spend.amount != debit.amount or
                spend.keys[0] != debit.keys[0] or self.terms[spend.keys[1]] != ['caller']):
            return
        permitted = [path(spend.effect['c'])]
        # A true maximum allowance authorizes the full uint256 domain on its own arm.
        for guard, term in self.refs['tests'].items():
            for op, left, right in self.comparisons(model, int(guard), term):
                if op == '==' and spend.store['ref'] in (left, right):
                    other = right if left == spend.store['ref'] else left
                    if self.terms[other] == ['num', str(2**256-1)]:
                        permitted.append(path([int(guard)]))
        authorized = either(*permitted)
        self.funding[debit.effect['i']].append(('U', 'paired allowance consumption', authorized))
        self.funding[credit.effect['i']].append(('U', 'paired allowance consumption',
                                                both(path(debit.effect['c']), authorized)))

    def account(self, model, ref):
        term = self.terms[ref]
        if term == ['caller']:
            return 'U'
        if term[0] == 'arg' and term[1] in model.inputs:
            return model.inputs[term[1]][0]
        return None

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

    def excluded_spends(self, balance_slot):
        # A syntactic allowance candidate cannot override a resolved storage
        # identity or turn an optional bounds check into authority.
        return {i for i, spend in self.permissions.items()
                if balance_slot != self.balance_slot or spend.sign != '-' or not spend.bounded}

    def bases(self, graph, effect):
        for account, label, when in self.funding.get(effect['i'], ()):
            graph.basis('chooser', account, label, when)

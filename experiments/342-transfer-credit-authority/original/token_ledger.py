"""Typed, host-scoped evidence relating allowance changes and token balance movements."""
from collections import defaultdict
from .account_arithmetic import AccountArithmetic

from .terms import both, either, path


class LedgerEvidence(AccountArithmetic):
    def __init__(self, model, slots):
        self.balance_slot = slots.get("balance")
        self.permissions = {}
        self.decreases = {}
        self.funding = defaultdict(list)
        super().__init__(model.references)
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

    def excluded_spends(self, balance_slot):
        # A syntactic allowance candidate cannot override a resolved storage
        # identity or turn an optional bounds check into authority.
        return {i for i, spend in self.permissions.items()
                if balance_slot != self.balance_slot or spend.sign != '-' or not spend.bounded}

    def bases(self, graph, effect):
        for account, label, when in self.funding.get(effect['i'], ()):
            graph.basis('chooser', account, label, when)

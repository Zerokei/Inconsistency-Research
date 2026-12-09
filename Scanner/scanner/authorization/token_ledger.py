"""Typed, host-scoped evidence relating allowance changes and token balance movements."""
from collections import defaultdict
from .account_arithmetic import AccountArithmetic, Movement
from ..static_facts import local_frame

from .terms import both, either, path


class LedgerEvidence(AccountArithmetic):
    def __init__(self, model, slots):
        self.domains = set(slots.get("domains", ()))
        supply = slots.get('supply')
        self.burns = {}
        slots = {key: slots.get(key) for key in ("balance", "allowance")}
        self.balance_slot = slots.get("balance")
        self.permissions = {}
        self.decreases = {}
        self.funding = defaultdict(list)
        self.pairs = {}
        super().__init__(model.references)
        if not self.terms or not any(slots.values()) or model.ir['limits']['truncated'] or model.root_end is None:
            return
        # External execution, assembly and unresolved writes can invalidate a snapshot.
        numeric_proof = not (model.ir['unknown'] or any(f['k'] not in ('entry', 'internal', 'modifier', 'library_internal')
                                      for f in model.frames[1:]) or any(e['k'] in ('external_call','low_level_call','contract_creation','native_transfer_intent')
               for e in model.effects))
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
                # The getter proves the meaning of the cell independently of
                # the snapshot assumptions needed to prove a numerical delta.
                if not numeric_proof:
                    if (depth == 2 and local_frame(model, w['f']) and s['syntax'] == '='
                            and s['value'] and self.terms[s['value']][0] == 'arg'):
                        self.permissions[w['i']] = Movement(w, s, tuple(keys), '', 0, False)
                    continue
                move = self.movement(model, w, s, tuple(keys), writes)
                moves[w['i']] = move
                if depth == 2:
                    self.permissions[w['i']] = move
                elif move.sign == '-' and move.bounded and w['op'] == 'set':
                    self.decreases[w['i']] = move
        balance = by_slot.get(slots.get('balance'), [])
        if len(balance) == 1 and numeric_proof and supply:
            self.bind_burn(model, moves.get(balance[0]['i']), supply)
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
        pair = dict(source=owner, target=model.principal(credit.effect), ledger=self.balance_slot,
                    debit_effect=debit.effect['i'], credit_effect=credit.effect['i'])
        self.pairs.update({debit.effect['i']: pair, credit.effect['i']: pair})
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
        pair['allowance_checks'] = [spend.effect['at']]
        self.funding[debit.effect['i']].append(('U', 'paired allowance consumption', authorized))
        self.funding[credit.effect['i']].append(('U', 'paired allowance consumption',
                                                both(path(debit.effect['c']), authorized)))

    def bind_burn(self, model, debit, supply):
        if not debit or debit.sign != '-' or not debit.bounded or len(self.permissions) != 1:
            return
        owner = self.account(model, debit.keys[0])
        spend, = self.permissions.values()
        if (not owner or spend.sign != '-' or not spend.bounded or spend.amount != debit.amount
                or spend.keys[0] != debit.keys[0] or self.terms[spend.keys[1]] != ['caller']
                or self.terms[debit.amount][0] != 'arg'):
            return
        supply_stores = [s for s in self.refs.get('scalarStores', ())
                         if self.terms[s['ref']] == ['state', supply]]
        if len(supply_stores) != 1:
            return
        delta, = supply_stores
        if (delta['op'] != '-=' or delta['operand'] != debit.amount
                or delta['c'] != debit.store['c'] or delta['f'] != debit.store['f']):
            return
        self.burns[debit.effect['i']] = (owner, path(spend.store['c']))

    def account(self, model, ref):
        term = self.terms[ref]
        if term == ['caller']:
            return 'U'
        if term[0] == 'arg' and term[1] in model.inputs:
            return model.inputs[term[1]][0]
        return None

    def bases(self, graph, effect):
        burn = self.burns.get(effect['i'])
        if burn:
            owner, when = burn
            graph.delegated('chooser','U','allowance for balance burn',when,owner=owner,operator='U',
                            key=('burn allowance','S',self.balance_slot,owner,'U'))
        for account, label, when in self.funding.get(effect['i'], ()):
            graph.transfer_basis(account,label,when,self.pairs[effect['i']],delegated=label=='paired allowance consumption')

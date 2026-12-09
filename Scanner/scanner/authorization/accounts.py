"""Choose an account coordinate from paired writes in the same execution frame."""
from collections import defaultdict
from functools import cached_property
from .terms import Projection as OriginalProjection


def address_key(kind):
    return kind.startswith(("address", "contract "))


class Projection(OriginalProjection):
    def __init__(self, ir, entry, state):
        super().__init__(ir, entry, state)
        self.transfers = {}
        self._pair_writes()

    @cached_property
    def direct_transfers(self):
        """Pair each direct credit with one debit on its own frame, path and resource."""
        groups = defaultdict(list)
        for w in self.writes:
            delta = self._value_id(w.get('delta'))
            if w['op'] in ('subtract','add') and delta and not w.get('caught') and not w.get('conditional'):
                groups[w['f'],w['slot']['id'],tuple(w['c']),delta].append(w)
        result = {}
        for (_, _, _, delta), writes in groups.items():
            matches = defaultdict(list)
            for debit in writes:
                if debit['op'] != 'subtract':
                    continue
                for credit in writes:
                    if credit['op'] != 'add' or credit['i'] <= debit['i'] or not self.same_ledger_transfer(debit,credit):
                        continue
                    if self.principal(debit) == self.principal(credit):
                        continue
                    coords = [v for typ,v in debit['slot']['seg'] if typ!='field']
                    if not self._stable_between([delta,*coords],debit,credit):
                        continue
                    matches[debit['i']].append(credit)
                    matches[credit['i']].append(debit)
            for key, partners in matches.items():
                if len(partners)==1 and len(matches[partners[0]['i']])==1:
                    result[key] = partners[0]
        return result

    def _value_id(self, index):
        # Local aliases share an interned IR value. Follow a resolved helper return
        # as well. Opaque or truncated expressions cannot establish equality.
        seen = set()
        while index and index not in seen:
            seen.add(index)
            v = self.values[index]
            if v.get("imprecise") or any(s in v["k"] for s in ("unknown", "opaque", "unresolved")):
                return None
            if v["k"] != "internal_result":
                return index
            index = self.frames[v["r"]]["out"] if v.get("r") else None
        return None

    def _pair_writes(self):
        groups = defaultdict(list)
        for w in self.writes:
            if w["op"] not in ("add", "subtract"):
                continue
            declared_role = self.state.get(str(w["slot"]["id"]), {}).get("ledger")
            if w.get("ledger") in ("allowance", "supply") or declared_role in ("allowance", "supply"):
                continue
            segments = w["slot"]["seg"]
            if sum(address_key(t) for t, _ in segments) < 2:
                continue  # With only one address the existing rule already selects it.
            keys = tuple(self._value_id(v) for t, v in segments if t != "field")
            amount = self._value_id(w.get("delta"))
            if amount is None or None in keys or self.val(amount) == "0":
                continue
            layout = tuple(("field", v) if t == "field" else ("key", address_key(t)) for t, v in segments)
            # Conditions required by every successful exit also apply to a prior write.
            guards = frozenset(w["c"]).union(self.root_end or ())
            group = (w["f"], guards, w["slot"]["id"], layout, amount)
            groups[group].append((w, keys))

        for (frame, _, _, layout, amount), rows in groups.items():
            sender = self._value_id(self.frames[frame]["sender"])
            if sender is None:
                continue
            types = [is_address for kind, is_address in layout if kind == "key"]
            # Keep ambiguity local to the write. Never choose a partner by source order.
            candidates = defaultdict(list)
            for debit, before in rows:
                if debit["op"] != "subtract":
                    continue
                for credit, after in rows:
                    if credit["op"] != "add":
                        continue
                    changed = [i for i, (left, right) in enumerate(zip(before, after)) if left != right]
                    if len(changed) != 1:
                        continue
                    i = changed[0]
                    if not types[i] or sender not in (before[i], after[i]):
                        continue
                    if not self._stable_between((amount, *before[:i], *before[i+1:]), debit, credit):
                        continue
                    pair = {"index": i + 1, "source": self.val(before[i]), "target": self.val(after[i]),
                            "amount": self.val(amount), "frame": frame, "frame_sender": self.val(sender),
                            "debit_effect": debit["i"], "credit_effect": credit["i"],
                            "debit_at": debit["at"], "credit_at": credit["at"]}
                    candidates[debit["i"]].append(pair)
                    candidates[credit["i"]].append(pair)
            for effect, matches in candidates.items():
                if len(matches) == 1:
                    pair = matches[0]
                    if len(candidates[pair["debit_effect"]]) == len(candidates[pair["credit_effect"]]) == 1:
                        self.transfers[effect] = pair

    def same_ledger_transfer(self, debit, credit):
        before, after = debit['slot'], credit['slot']
        if before['id']!=after['id'] or [t for t,_ in before['seg']]!=[t for t,_ in after['seg']]:
            return False
        keys = [(t,a,b) for (t,a),(_,b) in zip(before['seg'],after['seg'])]
        if sum(address_key(t) for t,_,_ in keys)>1:
            return self.transfers.get(debit['i'],{}).get('credit_effect')==credit['i']
        for typ,a,b in keys:
            if typ=='field' and a!=b:
                return False
            if typ!='field' and not address_key(typ) and (not self._value_id(a) or self._value_id(a)!=self._value_id(b)):
                return False
        return any(address_key(t) for t,_,_ in keys)

    def _stable_between(self, shared_values, first, second):
        # Direct storage reads with the same spelling can denote different values.
        storage = {o[6:] for i in shared_values for o in self.values[i].get("o", ())
                   if o.startswith("state:") and not self.state.get(o[6:], {}).get("constant")}
        if not storage:
            return True
        start, end = sorted((first["i"], second["i"]))
        for e in self.effects:
            if start <= e["i"] < end and (str(e.get("slot", {}).get("id")) in storage or
                    e["k"] in ("external_call", "low_level_call", "contract_creation",
                               "asset_transfer_intent", "native_transfer_intent")):
                return False
        return True

    def principal(self, effect):
        pair = self.transfers.get(effect["i"])
        if pair is None:
            return super().principal(effect)
        return pair["source"] if effect["op"] == "subtract" else pair["target"]

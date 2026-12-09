"""Project a bounded debit and its recipient legs onto existing balance-credit decisions."""
from collections import Counter, defaultdict
from functools import lru_cache

from .account_arithmetic import AccountArithmetic, Movement
from .immutable import local_frame
from .terms import both, either, path


class TransferFunding(AccountArithmetic):
    def __init__(self, model, observation, allowance):
        super().__init__(observation['refs'])
        self.model = model
        self.slot = observation['slot']
        self.allowance = allowance
        self.stores = defaultdict(list)
        for s in self.refs['stores']:
            self.stores[s['f'],tuple(s['at'])].append(s)
        self.checked = model.compiler_version.split('.')[:2] == ['0','8']

    def tests(self, guards):
        for guard in guards:
            ref = self.refs['tests'].get(str(guard))
            if ref and local_frame(self.model,self.model.ir['conds'][guard]['f']):
                yield from self.comparisons(self.model,guard,ref)

    def at_most(self, lower, upper, guards):
        return lower == upper or any(
            (op in ('<=','<','==') and (l,r)==(lower,upper)) or
            (op in ('>=','>','==') and (l,r)==(upper,lower))
            for op,l,r in self.tests(guards))

    def intact_locals(self, effect, *, after_hook=False):
        end = self.refs['effects'][str(effect['i'])]['seq']
        external = {'external_target_implementation_unbound', 'external_instance_identity_unverified',
                    'low_level_target_implementation_unbound'}
        def outside_host(frame):
            while frame:
                call = self.model.frames[frame]
                if call['k'] == 'external':
                    return True
                frame = call['p']
            return False

        return all(gap['reason'] in external or gap.get('after', 0) >= end or
                   (after_hook and outside_host(gap.get('frame'))) for gap in self.refs['gaps'])

    def leg(self, w, slot, depth, *, after_hook=False):
        stores = self.stores[w['f'],tuple(w['at'] or ())]
        if len(stores)!=1 or not local_frame(self.model,w['f']) or not self.intact_locals(w, after_hook=after_hook):
            return
        s, = stores
        ref = s['ref']
        keys = []
        for _ in range(depth):
            if self.terms[ref][0]!='index':
                return
            _,ref,key = self.terms[ref]
            keys.insert(0,key)
        if self.terms[ref]!=['state',slot] or not s['prior']:
            return
        if s['syntax'] in ('+=','-='):
            sign, amount, unchecked = s['syntax'][0],s['operand'],s['unchecked']
        else:
            op = self.terms[s['value']] if s['value'] else ()
            if not (s['syntax']=='=' and len(op)==6 and op[0]=='op' and op[2]=='uint256' and
                    op[1] in ('+','-') and op[3]==s['prior']):
                return
            sign, amount, unchecked = op[1],op[4],op[5]
        if not amount:
            return
        bounded = self.checked and not unchecked or self.at_most(amount,s['prior'],w['c'])
        return Movement(w,s,tuple(keys),sign,amount,bounded)

    def limited_by(self, value, limit, guards):
        """A clamped amount may differ from the approved input on each branch."""
        @lru_cache(None)
        def visit(ref, route):
            if self.at_most(ref,limit,route):
                return True
            n = self.terms[ref]
            return n[0]=='choice' and all(v and visit(v,route+tuple(g)) for v,g in n[1])
        return visit(value,tuple(guards))

    def residual(self, credit, gross):
        """Return the debited portions subtracted from gross to compute this credit."""
        ref, pieces = credit.amount,[]
        while ref!=gross:
            op=self.terms[ref]
            if not (op[0]=='op' and op[1:3]==['-','uint256'] and
                    (self.checked and not op[5] or self.at_most(op[4],op[3],credit.effect['c']))):
                return
            pieces.append(op[4])
            ref=op[3]
        return pieces

    def scopes(self, frame):
        while frame:
            yield frame
            frame=self.model.frames[frame]['p']

    def local_allowances(self):
        """A caller can set its own grant or consume a bounded grant to itself."""
        if not self.allowance:
            return
        model,terms=self.model,self.terms
        def role(ref):
            t=terms[ref]
            return 'U' if t==['caller'] else model.inputs.get(t[1],(None,))[0] if t[0]=='arg' else None
        for w in model.writes:
            if w['slot']['id']!=self.allowance or not local_frame(model,w['f']):
                continue
            matches=self.stores[w['f'],tuple(w['at'] or ())]
            if len(matches)!=1 or not self.intact_locals(w, after_hook=True):
                continue
            s,=matches
            cell=terms[s['ref']]
            if cell[0]!='index' or terms[cell[1]][0]!='index':
                continue
            _,root,owner=terms[cell[1]]
            if terms[root]!=['state',self.allowance]:
                continue
            grantee=cell[2]
            owner_role,grantee_role=role(owner),role(grantee)
            source='allowance owner'
            if owner_role!='U':
                if grantee_role!='U':
                    continue
                change=self.leg(w,self.allowance,2,after_hook=True)
                if not change or change.sign!='-' or not change.bounded:
                    continue
                source='bounded allowance reduction'
            yield w['i'],(owner_role,grantee_role,source)

    def decreases(self):
        for w in self.model.writes:
            if w['slot']['id']!=self.slot or w['op']!='set':
                continue
            change=self.leg(w,self.slot,1)
            if change and change.sign=='-' and change.bounded:
                term=self.terms[change.amount]
                amount=self.model.inputs.get(term[1],(None,))[0] if term[0]=='arg' else None
                yield w['i'],(amount,dict(ledger=self.slot,debit=w['at']))

    def gather(self):
        m=self.model
        balances=defaultdict(list)
        grants=[]
        for w in m.writes:
            slot=w['slot']['id']
            if slot==self.allowance:
                spend=self.leg(w,slot,2)
                if spend and spend.sign=='-' and spend.bounded and self.terms[spend.keys[1]]==['caller']:
                    # A newly created or possibly replaced grant cannot authorize its own use.
                    if self.terms[spend.store['prior']][2:]==[0,0]:
                        grants.append(spend)
            if slot==self.slot:
                leg=self.leg(w,slot,1)
                for frame in self.scopes(w['f']):
                    balances[frame].append(leg)
        return balances,grants

    def certificates(self):
        balances,grants=self.gather()
        terms,m=self.terms,self.model
        @lru_cache(None)
        def precise(ref):
            if not ref:
                return False
            n=terms[ref]
            if n[0] in ('num','arg','caller','self'):
                return True
            if n[0]=='snapshot':
                cell=terms[n[1]]
                while cell[0] in ('index','field'):
                    if cell[0]=='index' and not precise(cell[2]):
                        return False
                    cell=terms[cell[1]]
                return cell[0]=='state'
            if n[0]=='op':
                return precise(n[3]) and precise(n[4])
            return n[0]=='choice' and bool(n[1]) and all(precise(v) for v,_ in n[1])

        for frame, legs in balances.items():
            if any(leg is None for leg in legs):
                continue
            debits=[leg for leg in legs if leg.sign=='-']
            if len(debits)!=1:
                continue
            debit,=debits
            if debit.effect['f']!=frame or not debit.bounded or not precise(debit.amount):
                continue
            payer=terms[debit.keys[0]]
            owner='U' if payer==['caller'] else m.inputs.get(payer[1],(None,))[0] if payer[0]=='arg' else None
            if not owner:
                continue
            credits=[leg for leg in legs if leg.sign=='+' and leg.effect['i']>debit.effect['i']]
            if len(credits)!=len(legs)-1:
                continue
            principals=[(c,parts) for c in credits if precise(c.amount) and
                        (parts:=self.residual(c,debit.amount)) is not None]
            if len(principals)!=1:
                continue
            net,parts=principals[0]
            quantities=Counter(c.amount for c in credits)
            # One charge cannot cover two identical payouts. An unbound leg
            # has no evidence even if another credit in the call is covered.
            selected=[net]+[c for c in credits if c is not net and c.amount in parts and quantities[c.amount]==1]
            for c in selected:
                if not precise(c.amount):
                    continue
                first=debit.effect['i']
                last=max(c.effect['i'],net.effect['i'])
                effects=self.refs['effects']
                start,end=effects[str(first)]['seq'],effects[str(last)]['seq']
                if any(start <= gap.get('after',0) < end for gap in self.refs['gaps']) or any(
                        not local_frame(m,e['f']) or e['k'] in ('external_call','low_level_call','contract_creation')
                        for e in m.effects if first<e['i']<=last):
                    continue
                guards=debit.effect['c']
                required=path(guards if c is net else [*guards,*net.effect['c']])
                bases=[(owner,required)]
                grant_sites=[]
                for spend in grants:
                    if spend.keys[0]!=debit.keys[0] or not self.limited_by(debit.amount,spend.amount,guards):
                        continue
                    allowed=[path(spend.effect['c'])]
                    for idx,ref in self.refs['tests'].items():
                        for op,l,r in self.comparisons(m,int(idx),ref):
                            if op=='==' and spend.store['prior'] in (l,r):
                                other=r if l==spend.store['prior'] else l
                                if terms[other]==['num',str(2**256-1)]:
                                    allowed.append(path([int(idx)]))
                    bases.append(('U',both(required,either(*allowed))))
                    grant_sites.append(spend.effect['at'])
                evidence=dict(source=owner,target=m.principal(c.effect),debit=debit.effect['at'],credit=c.effect['at'],
                    principal=net.effect['at'],ledger=self.slot,portion='net' if c is net else 'deducted fee',
                    allowance=grant_sites, debit_effect=first, credit_effect=c.effect['i'],
                    principal_effect=net.effect['i'])
                yield c.effect['i'],(bases,evidence)
                if c is net and grant_sites and owner!='U':
                    yield debit.effect['i'],(bases[1:],dict(evidence,portion='delegated debit'))

"""Anonymous graph for one protected choice at one effect. Source provenance stays with the caller."""
from .relations import CHOICES, PARTIES, SCHEMA, Relations
from .terms import ARG, TRUE, FALSE, eq, path


class Graph(Relations):
    def __init__(self, model, effect, scope, obj):
        super().__init__()
        self.model = model
        self.effect = effect
        self.nft = None
        self.influence = None
        self.influence_gap = None
        self.terms = []
        self.ids = {}
        self.guards = {}
        self.symbols = {}
        self.operands = dict(scope=scope,chooser="U",object=obj)
        self.scopes = [self.value(x) for x in scope]
        self.allows = []
        self.provenance = []
        self.basis_sites = []
        self.fact_sites = {}
        self.guard_sites = {}
        self.operation = self.operation_node(effect)
        self.path = [self.predicate(model.guards_for(effect))]

    def intern(self, key, row):
        if key not in self.ids:
            self.ids[key] = len(self.terms)
            self.terms.append(row)
        return self.ids[key]

    def value(self, val):
        import re
        variables = re.findall(r"(?<![\w$])A\d+(?:_other)?\b",val)
        if variables and val not in variables:
            shape = re.sub(r"(?<![\w$])A(\d+)_other\b",r"A\1",val)
            fn = self.symbols.setdefault(shape,len(self.symbols))
            return self.intern(("v",val),["uf",fn,*(self.value(v) for v in dict.fromkeys(variables))])
        is_int = val.isdecimal() and len(val) <= 78
        return self.intern(("v",val), ["integer", int(val)] if is_int else ["atom"])

    def choice_may_vary(self, effect, operands):
        # Hold the caller and state fixed; two successful parameter assignments
        # must be able to change at least one protected dispatch operand.
        varying = {arg for value in operands for arg in ARG.findall(value)}
        if not varying:
            return
        def alternate(value):
            return ARG.sub(lambda m: m[0]+"_other" if m[0] in varying else m[0],value)
        def translate(f):
            op,*xs=f
            if op=="g":
                return translate(self.model.guards[xs[0]])
            return (op,*(translate(x) if isinstance(x,tuple) else alternate(x) if isinstance(x,str) else x for x in xs))
        self.path.append(self.predicate(translate(self.model.guards_for(effect))))
        from .terms import either
        self.path.append(self.predicate(either(*[("distinct",v,alternate(v)) for v in operands])))

    def predicate(self, f):
        op, *args = f
        if op == "g":
            i, = args
            if i not in self.guards:
                self.guards[i] = self.predicate(self.model.guards[i])
            return self.guards[i]
        if f in (TRUE,FALSE):
            z = self.value("0")
            row = ["eq" if f == TRUE else "ne",z,z]
        elif op in ("not","and","or"):
            row = [op,*(self.predicate(a) for a in args)]
        elif op in ("=","distinct","<","<=",">",">="):
            row = [{"=":"eq","distinct":"ne"}.get(op,op),*(self.value(a) for a in args)]
        elif op == "pred":
            return self.value(args[0])
        else:
            raise ValueError(f"Unknown source predicate {op}")
        return self.intern(("p",f),row)

    def address(self, role):
        return self.node('address', [self.value(role)])

    def object_node(self, kind, *keys):
        return self.node(kind, [self.value(str(key)) for key in keys])

    def host(self, effect):
        frame = effect.get('f', 0)
        if not frame:
            return 'S'
        host = self.model.val(self.model.frames[frame].get('at'))
        return host if host != 'missing' else f'instance(frame:{frame})'

    def operation_node(self, effect):
        return self.object_node('operation', self.host(effect), effect.get('f', 0), effect.get('i', 0))

    def resource(self):
        e = self.effect
        if self.nft is not None:
            return self.nft
        if e.get('k') in ('native_transfer_intent','asset_transfer_intent'):
            _, payer, _, asset = self.payment_tuple(e)
            return self.object_node('resource','balance',asset,payer)
        if e.get('k')=='low_level_call':
            return self.object_node('resource','dispatch',self.model.val(self.model.frames[e['f']]['sender']))
        if 'slot' in e:
            return self.cell_resource(e)
        return self.node('resource', [self.value(self.host(e)), *self.scopes])

    def cell_resource(self, effect):
        cell = effect['slot']
        keys = [str(v) if tag=='field' else self.model.val(v) for tag,v in cell['seg']]
        return self.object_node('resource', self.host(effect), 'R'+str(cell['id']), *keys)

    def conditions(self, when):
        if when == TRUE:
            return []
        term = self.predicate(when)
        self.guard_sites.setdefault(term,set()).update(self.guard_locations(when))
        return [term]

    def guard_locations(self, when):
        if when[0]=='g':
            cond = self.model.ir['conds'][when[1]]
            if cond.get('at'):
                yield tuple(cond['at'])
            for arm in cond.get('or', ()):
                for child in arm:
                    yield from self.guard_locations(('g',child))
        else:
            for part in when[1:]:
                if isinstance(part,tuple):
                    yield from self.guard_locations(part)

    def source_spans(self, sites):
        for site in sites:
            if not site:
                continue
            if len(site)==3:
                file, lo, hi = site
                raw = getattr(self.model,'source',{}).get(file)
                if raw is not None:
                    yield (file,raw.count(b'\n',0,lo)+1,raw.count(b'\n',0,max(lo,hi-1))+1,lo,hi)
                    continue
            yield tuple(site)

    def cite(self, edges, sites):
        locations = set(self.source_spans(sites))
        for edge in edges:
            self.fact_sites.setdefault(edge,set()).update(locations)

    def permit_choice(self, axis, bound, source, when, proof, *, sites=()):
        if when == FALSE or bound in ('missing', None):
            return
        if not proof:
            raise ValueError('An authorization must cite source facts')
        self.allows.append(dict(kind='ALLOWS', src=self.address('U'), dst=self.operation,
                                axis=axis, bound=self.value(bound), resource=self.resource(), scope=list(self.scopes), support=list(proof)))
        self.provenance.append(source)
        evidence = set(self.guard_locations(when))
        evidence.update(self.source_spans(sites))
        for edge in proof:
            evidence.update(self.fact_sites.get(edge, ()))
        self.basis_sites.append(evidence)

    def held(self, axis, bound, source, when=TRUE):
        """A holder can exercise the particular right recognized at this use."""
        if when == FALSE or bound in (None, 'missing'):
            return
        resource = self.resource()
        holder = self.edge('HOLDS', self.address(bound), resource, state='before', when=self.conditions(when))
        self.cite([holder], [self.effect.get('at')])
        self.permit_choice(axis, bound, source, when, [holder])

    def administrator(self, principal):
        right = self.object_node('resource','administration',self.host(self.effect))
        holder = self.edge('HOLDS', self.address(principal), right, state='before', when=[])
        authority = self.edge('BIND', right, self.resource(), relation='scope', when=[])
        self.cite([holder,authority], [self.model.entry_owner['guard']])
        self.permit_choice('chooser',principal,'mandatory contract owner',TRUE,[holder,authority])

    def designated(self, axis, bound, source, when=TRUE, *, role='operator', sites=()):
        """A checked policy or committed record fixes one party on this operation."""
        if when == FALSE or bound in (None, 'missing'):
            return
        grant = self.object_node('grant', 'policy', self.effect.get('f',0),
                                                                    self.effect.get('i',0), role, bound)
        scope = self.edge('BIND', grant, self.resource(), relation='scope', when=[])
        party = self.edge('PARTY', grant, self.address(bound), role=role, when=self.conditions(when))
        self.cite([scope,party], sites)
        self.permit_choice(axis, bound, source, when, [scope, party])

    def delegated(self, axis, bound, source, when, *, owner, operator, key, issuer=None, recipient=None, resource_holder=None):
        if when == FALSE or None in (owner, operator, bound) or 'missing' in (owner, operator, bound):
            return
        grant = self.object_node('instruction' if issuer is not None else 'grant', *key)
        guards = self.conditions(when)
        resource = self.resource()
        proof = [self.edge('BIND', grant, resource, relation='scope', when=guards),
                 self.edge('PARTY', grant, self.address(owner), role='source', when=guards),
                 self.edge('PARTY', grant, self.address(operator), role='operator', when=guards)]
        if issuer is not None:
            if resource_holder in (None, 'missing'):
                return
            proof.append(self.edge('ISSUES', self.address(issuer), grant, when=guards))
            proof.append(self.edge('HOLDS', self.address(resource_holder), resource, state='before', when=guards))
        if recipient is not None:
            proof.append(self.edge('PARTY', grant, self.address(recipient), role='recipient', when=guards))
        self.permit_choice(axis, bound, source, when, proof)

    def flow(self, payer, recipient, resource, operation, unit, when=TRUE):
        return self.edge('FLOW', self.address(payer), self.address(recipient), resource=resource,
                         operation=operation, unit=unit, when=self.conditions(when))

    def observed_payment(self, payment):
        from .payment_result import success_at
        when = success_at(self.model,payment,self.effect)
        op, payer, payee, asset = self.payment_tuple(payment)
        if when == FALSE or 'missing' in (payer,payee,asset):
            return False
        token = self.object_node('resource','asset',asset)
        flow = self.flow(payer,payee,token,op,'asset',when)
        scope = self.edge('BIND',op,token,relation='scope',when=self.conditions(when))
        self.cite([flow,scope], [payment['at']])
        return True

    def principal_funding(self, payments, source, when):
        from .payment_result import success_at
        from .terms import both
        when = both(when, *(success_at(self.model,p,self.effect) for p in payments if p is not None))
        tuples = [self.native_payment() if p is None else self.payment_tuple(p) for p in payments]
        self.funded(tuples,source,when,sites=[p['at'] for p in payments if p is not None])

    def funded(self, payments, source, when, *, sites=()):
        """Each tuple is a bound principal payment. A fee with no consideration link cannot authorize."""
        if when == FALSE or not payments:
            return
        proof = []
        for operation, payer, payee, asset in payments:
            if None in (payer, payee, asset) or 'missing' in (payer, payee, asset) or payer != payments[0][1]:
                return
            resource = self.object_node('resource', 'asset', asset)
            proof.append(self.flow(payer, payee, resource, operation, 'asset', when))
            proof.append(self.edge('PARTY',operation,self.address(payee),role='recipient',when=self.conditions(when)))
            proof.append(self.edge('BIND',operation,resource,relation='scope',when=self.conditions(when)))
            proof.append(self.edge('BIND', operation, self.operation, relation='consideration', when=self.conditions(when)))
        self.cite(proof, sites)
        self.permit_choice('chooser', payments[0][1], source, when, proof)

    def payment_tuple(self, payment):
        return (self.operation_node(payment), self.model.val(payment.get('from')), self.model.val(payment.get('to')),
                'native' if payment['k']=='native_transfer_intent' else self.model.val(payment.get('asset') or payment.get('target')))

    def redemption(self, axis, holder, source, when, debit, ledger):
        if when == FALSE:
            return
        right = self.object_node('resource', 'S', ledger, holder)
        charge = self.operation_node(debit)
        guards = self.conditions(when)
        proof = [self.edge('HOLDS', self.address(holder), right, state='before', when=guards),
                 self.edge('BIND', charge, right, relation='scope', when=guards),
                 self.edge('BIND', charge, self.operation, relation='consideration', when=guards)]
        self.cite(proof, [debit['at']])
        self.permit_choice(axis, holder, source, when, proof)

    def apply_certificates(self, kind):
        applied = []
        for projection, cert in self.model.exchange_projections.get((self.effect['i'], kind), ()):
            if projection.scope != tuple(self.operands['scope']) or projection.selected != self.operands['object']:
                continue
            count = len(self.allows)
            payments = [self.model.effects_by_id[i] if i is not None else None for i in cert.payments]
            if cert.operation_kind == 'prepayment refund':
                incoming, = payments
                op,payer,receiver,asset = self.payment_tuple(incoming) if incoming is not None else self.native_payment()
                guards = self.conditions(cert.when)
                token = self.object_node('resource','asset',asset)
                grant = self.object_node('grant','refund',cert.frame,self.effect['i'])
                support = [self.flow(payer,receiver,token,op,'asset',cert.when),
                           self.edge('BIND',op,self.operation,relation='consideration',when=guards),
                           self.edge('BIND',grant,self.resource(),relation='scope',when=guards),
                           self.edge('PARTY',grant,self.address(payer),role='recipient',when=guards)]
                self.permit_choice('object',payer,cert.operation_kind,cert.when,support,
                                   sites=[incoming['at'] if incoming else self.model.frames[1]['def'],self.effect['at']])
            elif cert.operation_kind == 'principal exchange':
                label = 'principal for this credit'
                tuples = [self.payment_tuple(p) if p is not None else self.native_payment() for p in payments]
                self.funded(tuples, label, cert.when, sites=[p['at'] for p in payments if p is not None])
            else:
                debit = self.model.effects_by_id[cert.debit]
                payment, = payments
                axis = 'object' if cert.operation_kind == 'same-account settlement' else 'chooser'
                start = len(self.edges)
                # For the debit projection the compulsory payout is the consideration.
                # Tie the paid party and the pre-debit holder to this exact discharge.
                if kind in ('debit', 'redeemable debit'):
                    guards = self.conditions(cert.when)
                    op, payer, recipient, asset = self.payment_tuple(payment)
                    token = self.object_node('resource', 'asset', asset)
                    grant = self.object_node('grant','same-account discharge',cert.frame,cert.debit,payment['i'])
                    proof = [self.flow(payer, recipient, token, op, 'asset', cert.when),
                             self.edge('BIND', op, self.operation, relation='consideration', when=guards),
                             self.edge('BIND', grant, self.resource(), relation='scope', when=guards),
                             self.edge('PARTY', grant, self.address(recipient), role='source', when=guards)]
                    self.permit_choice(axis, recipient, cert.operation_kind, cert.when, proof,
                                       sites=[debit['at'], payment['at']])
                else:
                    self.redemption(axis, cert.actor, cert.operation_kind, cert.when, debit, cert.ledger)
                    self.cite(range(start, len(self.edges)), [payment['at']])
            if len(self.allows) > count:
                # Membership records allocation. The solver consumes the per-choice
                # proof above; membership alone cannot grant any coordinate.
                parent = self.object_node('operation','exchange',cert.frame,cert.operation_kind,
                                          *(p.effect for p in cert.projections))
                member = self.edge('BIND', self.operation, parent, relation='part', when=self.conditions(cert.when))
                self.cite([member], [self.effect['at']])
                applied.append(cert.record(self.model))
        return applied

    def configured_asset(self, bound, source):
        record = self.object_node('grant', 'configuration', self.effect.get('f',0), self.effect.get('i',0))
        asset = self.object_node('resource', bound)
        linked = self.edge('BIND', record, asset, relation='scope', when=[])
        scope = self.edge('BIND', record, self.resource(), relation='scope', when=[])
        self.permit_choice('object', bound, source, TRUE, [scope, linked])

    def native_payment(self):
        return self.object_node('operation', 'S', 'call-value', 1), 'U', 'S', 'native'

    def consumption(self, axis, proof, source, when=TRUE):
        site = proof.get('consume') or proof['debit']
        matches = [w for w in self.model.writes if w['at'] == site and w['slot']['id'] == proof['ledger']]
        if len(matches) == 1:
            self.redemption(axis, proof['holder'], source, when, matches[0], proof['ledger'])

    def ledger_flow(self, owner, target, debit, credit, when=TRUE):
        if owner is None or target is None:
            return []
        operation = self.operation_node(credit)
        pair = getattr(self.model,'transfers',{}).get(debit['i'])
        keys = [v for i,(_,v) in enumerate(self.model.keys(debit),1)
                if i != (pair['index'] if pair else 1)]
        resource = self.object_node('resource', self.host(debit), 'R'+str(debit['slot']['id']), *keys)
        flow = self.flow(owner,target,resource,operation,'claim',when)
        guards = self.conditions(when)
        part = self.edge('BIND', self.operation_node(debit), operation, relation='part', when=guards)
        accounts = [self.edge('BIND', self.cell_resource(w), resource, relation='part', when=guards) for w in (debit, credit)]
        self.cite([flow,part], [debit['at'],credit['at']])
        for ref, write in zip(accounts,(debit,credit)):
            self.cite([ref], [write['at']])
        return [flow, part, *accounts]

    def transfer_basis(self, bound, source, when, pair, *, delegated):
        debit = self.model.effects_by_id[pair['debit_effect']]
        credit = self.model.effects_by_id[pair['credit_effect']]
        owner, target = pair['source'], pair['target']
        proof = self.ledger_flow(owner,target,debit,credit,when)
        if not proof or when == FALSE:
            return
        resource = self.resource()
        if delegated:
            grant = self.object_node('grant','allowance','S',pair['ledger'],owner,bound)
            grant_facts = [self.edge('BIND', grant, resource, relation='scope', when=self.conditions(when)),
                           self.edge('PARTY', grant, self.address(owner), role='source', when=[]),
                           self.edge('PARTY', grant, self.address(bound), role='operator', when=[])]
            self.cite(grant_facts, pair.get('allowance_checks',pair.get('allowance',())))
            proof.extend(grant_facts)
        else:
            proof.append(self.edge('HOLDS',self.address(owner),resource,state='before',when=self.conditions(when))
                         if self.effect['i']==debit['i'] else
                         self.edge('PARTY',self.operation_node(credit),self.address(owner),role='source',when=self.conditions(when)))
        self.permit_choice('chooser',bound,source,when,proof)

    def collection(self, cert):
        owner, target = cert['source'], cert['target']
        if None in (owner,target):
            return
        nft = self.object_node('resource','S','R'+str(cert['item_ledger']),cert['item_key'])
        self.nft = nft
        guards = self.conditions(path(cert['guards']))
        x = self.operation_node(self.model.effects_by_id[cert['credit_effect']])
        proof = [self.edge('HOLDS',self.address(owner),nft,state='before',when=guards),
                 self.edge('BIND',self.operation,nft,relation='scope',when=guards)]
        self.edge('HOLDS',self.address(target),nft,state='after',when=guards)
        self.flow(owner,target,nft,x,'asset',path(cert['guards']))
        # The verified disjunction certifies the operator for this NFT. It does
        # not assert that any single arm (e.g. an approval by the owner) held.
        policy = self.object_node('grant','nft-transfer','S',cert['item_ledger'],cert['item_key'])
        proof += [self.edge('BIND',policy,nft,relation='scope',when=guards),
                  self.edge('PARTY',policy,self.address('U'),role='operator',when=guards)]
        self.cite(proof, [cert['guard'],cert.get('source_guard'),*cert['authorization_checks']])
        self.permit_choice('chooser','U','authorized item transfer',TRUE,proof)

    def allowance_write(self, owner, operator, source):
        if source=='allowance owner':
            self.held('chooser',owner,source)
            grant = self.object_node('grant','allowance','S',self.effect['slot']['id'],owner,operator)
            # The write is attributable to the owner only on their successful branch.
            e = self.effect
            if e.get('op') not in ('set','add') or not e.get('value'):
                return
            from .terms import both
            when = self.conditions(both(eq('U',owner),('>',self.model.val(e['value']),'0')))
            self.edge('ISSUES',self.address(owner),grant,when=when)
            self.edge('PARTY',grant,self.address(operator),role='operator',when=when)
            self.edge('BIND',grant,self.resource(),relation='scope',when=when)
        else:
            self.delegated('chooser',operator,source,TRUE,owner=owner,operator=operator,
                           key=('allowance','S',self.effect['slot']['id'],owner,operator))

    def export(self, kind=None):
        """Without a choice this is a path-feasibility query, with no invented decision."""
        conditions = list(self.path)
        if ('v','S.balance') in self.ids:
            conditions.append(self.predicate(('>=','S.balance','0')))
        edges = list(self.edges)
        if kind is not None:
            if not self.influence:
                raise ValueError('A decision needs source evidence of caller influence')
            if self.effect.get('k') in ('native_transfer_intent','asset_transfer_intent'):
                self.observed_payment(self.effect)
            field = CHOICES[kind]
            slot = 'trigger' if self.influence and self.influence['mode'] == 'execution' else field
            obj = self.operands['object']
            if field in PARTIES:
                self.edge('PARTY', self.operation, self.address(obj), role=field, when=[])
            else:
                target = self.object_node('instruction' if field == 'instruction' else 'resource', obj)
                self.edge('BIND', self.operation, target, relation='scope', when=[])
            r = self.resource()
            self.edge('BIND', self.operation, r, relation='scope', when=[])
            edges = [*self.edges, dict(kind='DECIDES', src=self.address('U'), dst=self.operation,
                                       slot=slot, field=field, resource=r, scope=self.scopes, value=self.value(obj))]
            edges.extend(dict(b, slot=slot, field=field) for b in self.allows)
        return dict(schema=SCHEMA, terms=self.terms, path=conditions, nodes=self.nodes, edges=edges)

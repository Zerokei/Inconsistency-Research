"""Lower source semantics to decisions and evidence. Detector labels are report metadata."""

from .signed_instruction import grant_instruction
from ..operation_semantics import credit_at
from .boolean_returns import resolve as resolve_boolean_returns
from .graph import Graph
from .influence import operand, selected as select_operand
from .field_use import field_scope, postponed
from .payees import AutoFunding
from .terms import GRANT, MINT, TRANSFER, atoms, both, path


class Extractor(AutoFunding):
    def __init__(self, ir, entry, state, bindings, source, decider, *, references=None):
        super().__init__(ir,entry,state,bindings)
        self.references = references if references is not None else {}
        self.effects_by_id = {e["i"]: e for e in self.effects}
        self.empty_array_model = None
        self.proposals = None
        self.token = None
        self.claim_payouts = {}
        self.quota_writes = set()
        self.quota_payments = {}
        self.native_receipts = {}
        self.exchange_projections = {}
        self.asset_redemptions = {}
        self.collection_transfers = {}
        self.funded_transfers = {}
        self.local_allowances = {}
        self.local_decreases = {}
        self.snapshot_debits = {}
        self.writeback_pairs = {}
        self.transfer_instructions = {}
        self.claim_fields = {}
        self.exercise_fields = {}
        self.control_planes = {}
        self.settlement_slots = set()
        self.source = source
        self.decider = decider
        self.semantic_sites = []
        self.guards = resolve_boolean_returns(self)
        self.positive = sorted({a for f in self.guards[1:] for a in atoms(f)})

    def facts(self, selected):
        for e in self.own:
            if not e.get("at"):
                continue
            if "slot" in e:
                yield from self.ledger(e,selected)
                if "T4" in selected:
                    yield from self.control_plane(e)
            kind = e["k"]
            if kind in MINT and "E3" in selected:
                obj = self.val(e.get("receiver") or e.get("share_receiver"))
                if obj != "missing":
                    yield self.credit(e,obj,self.val(e.get("vault") or e.get("asset")),"issuance")
            if kind in TRANSFER and "from" in e and "E2" in selected:
                payer, dest = self.val(e["from"]),self.val(e.get("to"))
                asset = "native" if kind=="native_transfer_intent" else self.val(e.get("asset") or e.get("target"))
                if kind=="asset_transfer_intent" and payer not in ("S","U"):
                    source = self.decision(e,[asset,dest],payer)
                    select_operand(source,e,"payment source",e["from"])
                    source.held("chooser",payer,"own payment account")
                    yield "E2","payment source",e,source
                if e.get("to"):
                    scope = [asset,payer]
                    g = self.decision(e,scope,dest)
                    select_operand(g,e,"payment recipient",e["to"])
                    g.held("chooser",payer,"payment origin")
                    if e['i'] in self.quota_payments:
                        g.consumption("object",self.quota_payments[e['i']],"consumed account quota")
                    if e['i'] in self.asset_redemptions:
                        g.consumption("object",self.asset_redemptions[e['i']],"asset-keyed account redemption")
                    if claim := self.claim_payouts.get(e["i"]):
                        g.consumption("chooser",claim,"funded claim consumed",path(claim["guards"]))
                    for call in self.own:
                        if call["i"] >= e["i"] or call.get("method") != "permit" or len(call.get("args",[])) != 7:
                            continue
                        holder, spender = map(self.val,call["args"][:2])
                        if not e.get('operator') or asset!=self.val(call.get('target')) or payer!=holder:
                            continue
                        permission = self.decision(e,scope,self.val(e.get("operator") or self.frames[e["f"]]["sender"]))
                        select_operand(permission,e,"exercised spender",e.get("operator") or self.frames[e["f"]]["sender"],
                                       execution="submit the pull using the spender after permit")
                        permission.path.append(permission.predicate(path(call['c'])))
                        if permission.influence:
                            permission.influence['via'] = [call['at'],e['at']]
                        # An external call supplies arguments, not evidence of a verified signature.
                        permission.edge('PARTY', permission.operation_node(call), permission.address(spender),
                                        role='operator', when=permission.conditions(path(call['c'])))
                        yield "E2","spender",e,permission
                    yield "E2","destination",e,g
            if kind in GRANT and "C2" in selected:
                peer = self.val(e.get("spender") or e.get("approved_address") or e.get("approved") or e.get("operator"))
                if peer != "missing":
                    yield self.peer(e,peer,"spender")
            if e.get("dispatch") or kind in ("low_level_call","native_transfer_intent","external_call"):
                frame = self.frames[e["f"]]
                ref = frame["recv"] if frame["k"]=="low_level" else e.get("target")
                target = self.val(ref)
                args = frame["args"]
                data = self.val(args[0]) if args else ""
                method = e.get("dispatch") or e.get("method")
                raw = frame["k"]=="low_level" and frame['line']==e['at'] and method in ("call","delegatecall","callcode")
                if "C1" in selected and raw and args:
                    if not e.get('fixedDispatch'):
                        instruction_ref = e.get('dispatchOperand',args[0])
                        instruction = self.val(instruction_ref)
                        g = self.decision(e,[self.val(frame["sender"]),target],instruction)
                        select_operand(g,e,"dispatch calldata",instruction_ref)
                        g.choice_may_vary(e,(instruction,))
                        yield "C1","instruction",e,g
                    if kind=="low_level_call" or data not in ('""',"''",'hex""',"hex''"):
                        peer=self.decision(e,[self.val(frame["sender"]),data],target)
                        select_operand(peer,e,"dispatch target",ref)
                        peer.choice_may_vary(e,(target,))
                        yield "C1","dispatch target",e,peer
                if "C2" in selected and kind=="external_call" and operand(self,e.get('target')):
                    origin = f"return:frame:{e['f']}"
                    for w in self.writes:
                        if w["i"] <= e["i"]:
                            continue
                        if self.proposals:
                            if self.proposals.writes.get(w['i'], {}).get('outcome') != 'accepted':
                                continue
                        elif not self.eligible_ledger(w):
                            continue
                        operands = [w.get("delta"),w.get("value"),*(self.ir["conds"][i].get("v") for i in w["c"])]
                        if any(origin in self.values[v].get("o",[]) for v in operands if v):
                            item = self.peer(e,target,"attesting instance")
                            if item[3].influence:
                                item[3].influence['via'] = [e['at'],w['at']]
                            yield item
                            break

    def decision(self,e,scope,obj,*,balance_transfer=False):
        g = Graph(self,e,scope,obj)
        instruction = self.transfer_instructions.get(e['i'])
        if balance_transfer and instruction and scope[0]=='R'+str(instruction[1]['ledger']) and self.principal(e)==obj:
            for who, label, when in instruction[0]:
                g.transfer_basis(who, label, when, instruction[1], delegated=label=='source allowance for caller')
        funding = self.funded_transfers.get(e['i'])
        if funding and funding[1]['portion']!='delegated debit' and scope[0]=='R'+str(funding[1]['ledger']) and self.principal(e)==obj:
            for who,when in funding[0]:
                g.transfer_basis(who,'funded balance transfer',when,funding[1],delegated=who!=funding[1]['source'])
        transfer = self.collection_transfers.get(e["i"])
        if transfer and scope[0] == "R"+str(transfer["balance"]) and self.principal(e)==obj:
            g.collection(transfer)
        return g

    def peer(self,e,peer,role):
        g = self.decision(e,[self.val(e.get("asset") or e.get("target"))],peer)
        ref = e.get('target') if role=='attesting instance' else (
            e.get('spender') or e.get('approved_address') or e.get('approved') or e.get('operator'))
        select_operand(g,e,role,ref)
        return "C2",role,e,g

    def control_plane(self, e):
        if e.get("caught") or e.get("conditional"):
            return
        frame = e['f']
        while frame and self.frames[frame]['k'] in ('entry', 'modifier', 'internal', 'library_internal'):
            frame = self.frames[frame]['p']
        if frame:
            return
        slot = e['slot']
        fields = tuple(v for k, v in slot['seg'] if k == 'field')
        key = ((self.entry['host_file'], self.entry['host']), slot['id'], fields)
        review = self.control_planes.get(key)
        if not review or review.get('outcome') != 'accepted':
            return
        scope = ['R' + str(slot['id']), *(str(v) if tag == 'field' else self.val(v) for tag, v in slot['seg'])]
        value_ref = e.get('value') or e.get('delta')
        obj = self.val(value_ref) if value_ref else 'R' + str(slot['id'])
        if obj == 'missing':
            obj = 'R' + str(slot['id'])
            value_ref = None
        g = self.decision(e, scope, obj)
        select_operand(g, e, 'control plane value', value_ref, execution='write control plane configuration')
        if g.influence:
            g.influence['control_plane_semantics'] = dict(
                declaration=slot['id'], fields=list(fields),
                request=review.get('proposal', {}).get('request_sha256'))
        yield 'T4', 'control plane write', e, g

    def credit(self,e,who,resource,kind,receipt=None):
        g = self.decision(e,[resource],who,balance_transfer=kind=='ledger credit')
        ref = self.account_ref(e,who) if 'slot' in e else e.get('receiver') or e.get('share_receiver')
        select_operand(g,e,"credited account",ref,execution="trigger "+kind)
        if g.influence:
            if receipt:
                g.influence['credit_semantics'] = dict(interpretation='semantic receipt',request=receipt['request_sha256'])
            else:
                g.influence['credit_semantics'] = dict(interpretation=kind if 'slot' not in e else 'ledger classification',
                                                      operation=e.get('op',e['k']))
        settlement = self.operations.settlements.get(e["i"], {})
        if settlement.get("position_use"):
            g.held("object",settlement["position_holder"],"settled existing account entitlement")
        native = self.native_receipts.get(e['i'])
        if kind == 'ledger credit' and native and who == native[1]['holder']:
            g.principal_funding([None],"native payment for ledger asset",native[0])
        if self.token:
            self.token.bases(g,e)
        return "E3",kind,e,g

    def account_ref(self,e,role):
        return next((v for t,v in e['slot']['seg'] if t.startswith(('address','contract ')) and self.val(v)==role),None)

    def ledger(self,e,selected):
        holder = self.principal(e)
        if holder is None:
            return
        eligible = self.proposals is None and self.eligible_ledger(e)
        resource = "R"+str(e["slot"]["id"])
        settlement = self.operations.settlements.get(e['i'], {})
        if settlement.get('role')=='unpaired advance' and e['i'] in self.economic_writes and 'E1' in selected:
            g = self.decision(e,[resource],holder)
            select_operand(g,e,"advanced account baseline",self.account_ref(e,holder),execution="advance an outstanding position")
            g.path.append(g.predicate(both(('>',self.val(e['value']),f'{resource}[{holder}]'),
                                          ('>',f"R{settlement['position']}[{holder}]",'0'))))
            g.held('chooser',holder,'own account')
            yield 'E1','unsettled account entitlement',e,g
        field = self.claim_fields.get(e['i'])
        deadline = self.exercise_fields.get(e['i'])
        if deadline and 'E1' in selected:
            position = self.val(e['slot']['seg'][deadline.coordinate][1])
            g = self.decision(e,field_scope(self,e,deadline.coordinate),position)
            select_operand(g,e,"exercise condition",e['slot']['seg'][deadline.coordinate][1],
                           execution="postpone exercise of the bound position")
            g.held('chooser',position,'own exercise condition')
            g.path.append(g.predicate(postponed(self,e,deadline)))
            yield 'E1','exercise condition',e,g
        amount = self.val(e.get("delta") or e.get("value"))
        proven_clear = e["op"]=="delete" and e["slot"]["id"] in getattr(self,"redemptions",{})
        permission = self.token and self.token.permissions.get(e["i"])
        if (e['i'] in self.local_allowances or permission) and 'E3' not in selected:
            return
        if e['i'] in self.local_allowances:
            owner,spender=self.keys(e)
            source,target,label=self.local_allowances[e['i']]
            g=self.decision(e,[resource,source or owner[1]],target or spender[1])
            select_operand(g,e,"allowance update",self.account_ref(e,g.operands['object']),execution="change a stored permission")
            g.allowance_write(source or owner[1], target or spender[1], label)
            yield 'E3','allowance update',e,g
            return
        if permission:
            owner, spender = self.keys(e)
            owner_role = self.token.account(self,permission.keys[0])
            spender_role = self.token.account(self,permission.keys[1])
            instruction = grant_instruction(self, permission)
            if instruction:
                owner_role = instruction['owner']
            g = self.decision(e,[resource,owner_role or owner[1]],spender_role or spender[1])
            select_operand(g,e,"allowance update",self.account_ref(e,g.operands['object']),execution="change a stored permission")
            if instruction:
                g.delegated('object',instruction['spender'],'signed grant terms',path(instruction['guards']),
                            owner=instruction['owner'],operator=instruction['spender'],issuer=instruction['owner'],
                            resource_holder=owner_role,
                            key=('signed', 'S', instruction['domain'], *instruction['signed_fields']))
                g.signed_instruction = instruction
            if owner_role:
                g.allowance_write(owner_role,spender_role or spender[1],"allowance owner")
            cleared = e["op"] == "delete" or self.val(e.get("value")) == "0"
            if spender_role and (cleared or permission.bounded and permission.sign == "-"):
                g.allowance_write(owner_role or owner[1],spender_role,"bounded allowance reduction")
            yield "E3","allowance update",e,g
            return
        balance_decrease = self.token and self.token.decreases.get(e["i"])
        if balance_decrease:
            amount = self.token.account(self, balance_decrease.amount) or amount
        decrease = self.local_decreases.get(e['i'])
        if decrease:
            amount=decrease[0] or amount
            eligible=True
        snapshot = self.snapshot_debits.get(e['i'])
        if snapshot:
            amount = snapshot['amount'] or amount
        if e["op"] == "subtract" or balance_decrease or decrease or snapshot or proven_clear or (e["op"] in ("set","delete") and self.val(e.get("value")) == "0"):
            redemption = (e["op"] in ("set","delete") and
                          e["slot"]["id"] in getattr(self,"redemptions",{}))
            debit_receipt = None
            if self.proposals:
                debit_receipt = self.proposals.accepted_write(e, 'debit')
                if not debit_receipt:
                    return
                debit = True
                typed_balance = False
            else:
                typed_balance = e['slot']['id'] == getattr(self, 'balance_slot', None)
                classified_ledger = eligible and e['slot']['id'] not in self.settlement_slots
                debit = classified_ledger or typed_balance or field or balance_decrease or decrease or redemption
            if debit and "E1" in selected:
                if field:
                    holder = self.val(e['slot']['seg'][field.coordinate][1])
                scope = field_scope(self,e,field.coordinate) if field and not typed_balance else [resource]
                g = self.decision(e,scope,holder,balance_transfer=True)
                select_operand(g,e,"debited account",self.account_ref(e,holder),execution="consume the account balance")
                if debit_receipt and g.influence:
                    g.influence['debit_semantics'] = dict(request=debit_receipt['request_sha256'])
                funding = self.funded_transfers.get(e['i'])
                if funding and funding[1]['portion']=='delegated debit':
                    for who,when in funding[0]:
                        g.transfer_basis(who,'funded balance transfer',when,funding[1],delegated=who!=funding[1]['source'])
                if redemption:
                    amount=f"{resource}[{holder}]"
                    g.path.append(g.predicate((">",amount,"0")))
                if self.token:
                    self.token.bases(g,e)
                g.held("chooser",holder,"own balance")
                yield "E1","redeemable debit" if redemption else "debit",e,g
            if (self.proposals or eligible) and "E2" in selected:
                w = self.direct_transfers.get(e['i'])
                if w is not None:
                    dest = self.principal(w)
                    if dest is None:
                        return
                    credit_receipt = self.proposals.accepted_write(w, 'credit') if self.proposals else None
                    if self.proposals and not credit_receipt:
                        return
                    g = self.decision(w,[resource,holder],dest,balance_transfer=True)
                    select_operand(g,w,"ledger recipient",self.account_ref(w,dest))
                    if debit_receipt and credit_receipt and g.influence:
                        g.influence['transfer_semantics'] = dict(debit=debit_receipt['request_sha256'],
                                                                  credit=credit_receipt['request_sha256'])
                    if self.token:
                        self.token.bases(g,w)
                    proof = g.ledger_flow(holder,dest,e,w,path(e['c']))
                    proof.append(g.edge('PARTY',g.operation,g.address(holder),role='source',when=[]))
                    g.permit_choice('chooser',holder,'ledger instruction origin',path(e['c']),proof)
                    yield "E2","ledger destination",w,g
            return
        if "E3" not in selected or e["op"] not in ("add","set","append") or holder=="0":
            return
        if e['i'] in self.operations.offset_resets:
            return
        if e['i'] in self.quota_writes:
            return
        partner = self.direct_transfers.get(e['i'])
        if partner is not None and (self.proposals.accepted_write(partner,'debit') if self.proposals
                                    else self.eligible_ledger(partner)):
            return
        meaning = self.operations.settlements.get(e["i"])
        receipt = None
        if self.proposals:
            receipt = self.proposals.accepted_write(e, 'credit')
            if not receipt:
                return
        elif meaning and not eligible:
            return
        elif not eligible:
            receipt = credit_at(self,e)
            if receipt["choice"]!="yes":
                return
        yield self.credit(e,holder,resource,"ledger credit",receipt)

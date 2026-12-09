"""Lower source semantics to decisions and evidence. Detector labels are report metadata."""
import re

from .boolean_returns import resolve as resolve_boolean_returns
from .graph import Graph
from .field_use import field_scope, postponed
from .payees import AutoFunding
from .terms import FALSE, TRUE, GRANT, MINT, TRANSFER, atoms, both, either, eq, path


class Extractor(AutoFunding):
    def __init__(self, ir, entry, state, bindings, source, decider):
        super().__init__(ir,entry,state,bindings)
        self.token = None
        self.claim_payouts = {}
        self.quota_writes = set()
        self.quota_payments = {}
        self.collection_transfers = {}
        self.funded_transfers = {}
        self.local_allowances = {}
        self.local_decreases = {}
        self.snapshot_debits = {}
        self.writeback_pairs = {}
        self.claim_fields = {}
        self.exercise_fields = {}
        self.settlement_slots = set()
        self.source = source
        self.decider = decider
        self.semantic_sites = []
        self.guards = resolve_boolean_returns(self)
        self.positive = sorted({a for f in self.guards[1:] for a in atoms(f)})
        for w in self.writes:
            if w["op"] != "set" or not w.get("value"):
                continue
            val = self.values[w["value"]]
            keys = w["slot"]["seg"]
            if val.get("op") not in ("+","-") or len(val.get("x",())) != 2 or not keys:
                continue
            actual = "R"+str(w["slot"]["id"])+ "".join(
                "."+v if k=="field" else "["+self.val(v)+"]" for k,v in keys)
            lhs,delta = val["x"]
            if self.val(lhs)==actual and "state:"+str(w["slot"]["id"]) in self.values[lhs].get("o",()):
                w.update(op="subtract" if val["op"]=="-" else "add",delta=delta)

    def signed_order(self, g, payer, dest, amount, axis):
        for atom in self.positive:
            if atom[0] != "=" or payer not in atom[1:]:
                continue
            signer = atom[2] if atom[1]==payer else atom[1]
            if not signer.startswith("ecrecover(keccak256(abi.encodePacked("):
                continue
            packed = re.search(r"keccak256\(abi\.encode\(R(\d+),([^,()]+),([^,()]+),([^,()]+),([^,()]+),([^,()]+)\)\)\)\)",signer)
            if not packed:
                continue
            decl,owner,to,value,nonce,_ = packed.groups()
            domain = re.match(r'ecrecover\(keccak256\(abi\.encodePacked\("[^"]+",R(\d+),keccak256\(abi\.encode\(',signer)
            if not domain or self.state.get(domain[1],{}).get("type") != "bytes32":
                continue
            schema = self.state.get(decl,{}).get("constant","")
            if not re.fullmatch(r'keccak256\("Transfer\(address (?:owner|from),address (?:to|recipient),uint256 (?:value|amount),uint256 nonce,uint256 deadline\)"\)',schema):
                continue
            if not re.fullmatch(r"R\d+\["+re.escape(owner)+r"\]",nonce):
                continue
            evidence = both(eq(owner,payer),eq(value,amount),("distinct",signer,"0"),eq(signer,payer))
            if axis == "source":
                g.basis("object",owner,"signed transfer source",both(evidence,eq(to,dest)))
            else:
                g.basis("object",to,"signed transfer destination",evidence)

    def facts(self, selected):
        for e in self.own:
            if not e.get("at"):
                continue
            if "slot" in e:
                yield from self.ledger(e,selected)
            kind = e["k"]
            if kind in MINT and "E3" in selected:
                obj = self.val(e.get("receiver") or e.get("share_receiver"))
                if obj != "missing":
                    yield self.credit(e,obj,self.val(e.get("vault") or e.get("asset")),"issuance")
            if kind in TRANSFER and "from" in e and "E2" in selected:
                payer, dest = self.val(e["from"]),self.val(e.get("to"))
                if payer != "S" or self.actor(dest):
                    scope = [self.val(e.get("asset") or e.get("target")),payer]
                    g = self.decision(e,scope,dest)
                    g.basis("chooser",payer,"payment origin",scope=scope)
                    if e['i'] in self.quota_payments:
                        g.basis("object",self.quota_payments[e['i']]['holder'],"consumed account quota")
                    if claim := self.claim_payouts.get(e["i"]):
                        g.basis("chooser",claim["holder"],"funded claim consumed",path(claim["guards"]))
                    amount = self.val(e.get("amount") or e.get("quantity") or e.get("third_argument"))
                    self.signed_order(g,payer,dest,amount,"destination")
                    for call in self.own:
                        if call["i"] >= e["i"] or call.get("method") != "permit" or len(call.get("args",[])) != 7:
                            continue
                        holder, spender = map(self.val,call["args"][:2])
                        permission = self.decision(e,scope,self.val(e.get("operator") or self.frames[e["f"]]["sender"]))
                        permission.decision["slot"] = 1
                        permission.basis("object",spender,"permit spender",path(call["c"]),
                                         [self.val(call.get("target")),holder],slot=1)
                        yield "E2","spender",e,permission
                        g.basis("object",spender,"permit spender",path(call["c"]),
                                [self.val(call.get("target")),holder],slot=1)
                    yield "E2","destination",e,g
            if kind in GRANT and "C2" in selected:
                peer = self.val(e.get("spender") or e.get("approved_address") or e.get("approved") or e.get("operator"))
                if peer != "missing":
                    yield self.peer(e,peer,"spender")
            if kind in ("low_level_call","native_transfer_intent","external_call"):
                frame = self.frames[e["f"]]
                target = self.val(e.get("target") or frame["recv"])
                args = e.get("args",frame["args"])
                data = self.val(args[0]) if args else ""
                raw = frame["k"] == "low_level" or (kind=="low_level_call" and e.get("method") in ("call","delegatecall"))
                if "C1" in selected and raw and (self.actor(data) or self.actor(target)) and not re.search(r"encodeWith(?:Selector|Signature)|encodeCall",data):
                    g = self.decision(e,[self.val(frame["sender"]),target],data)
                    g.choice_may_vary(e,(target,data))
                    yield "C1","instruction",e,g
                if "C2" in selected and kind=="external_call" and self.actor(target):
                    origin = f"return:frame:{e['f']}"
                    for w in self.writes:
                        if w["i"] <= e["i"] or not self.eligible_ledger(w):
                            continue
                        operands = [w.get("delta"),w.get("value"),*(self.ir["conds"][i].get("v") for i in w["c"])]
                        if any(origin in self.values[v].get("o",[]) for v in operands if v):
                            yield self.peer(e,target,"attesting instance")
                            break

    def decision(self,e,scope,obj):
        g = Graph(self,e,scope,obj)
        funding = self.funded_transfers.get(e['i'])
        if funding and funding[1]['portion']!='delegated debit' and scope[0]=='R'+str(funding[1]['ledger']) and self.principal(e)==obj:
            for who,when in funding[0]:
                g.basis('chooser',who,'funded balance transfer',when)
        transfer = self.collection_transfers.get(e["i"])
        if transfer and scope[0] == "R"+str(transfer["balance"]) and self.principal(e)==obj:
            g.basis("chooser","U","authorized item transfer",path(transfer["guards"]))
        approval = self.authority("U")
        if approval != FALSE:
            g.basis("chooser","U","role check",approval)
        return g

    def peer(self,e,peer,role):
        g = self.decision(e,[self.val(e.get("asset") or e.get("target"))],peer)
        if not self.actor(peer) and "unknown_" not in peer and peer != "missing":
            g.basis("object",peer,"protocol-selected address")
        g.basis("object",peer,"authenticated instance",self.authority(peer,peer=True))
        return "C2",role,e,g

    def credit(self,e,who,resource,kind):
        g = self.decision(e,[resource],who)
        charges = list(self.fee_recipients(e))
        for recipient, when in charges:
            g.basis("object",recipient,"accrued fee recipient",when)
        funding_path = ("not",either(*(when for _,when in charges))) if charges else TRUE
        for p in self.pulls:
            if p["k"]=="asset_transfer_intent" and p["i"]<e["i"]:
                g.basis("chooser",self.val(p["from"]),f"self receipt {p['i']}",
                        both(funding_path,path(p["c"]),eq(self.val(p["to"]),"S")))
        for payments, guards in self.payee_edges.get(e["i"],()):
            g.basis("chooser","U",f"bound payment {payments}",both(funding_path,path(guards),eq(who,"U")))
        if self.token:
            self.token.bases(g,e)
        return "E3",kind,e,g

    def ledger(self,e,selected):
        holder = self.principal(e)
        if holder is None:
            return
        eligible = self.eligible_ledger(e)
        resource = "R"+str(e["slot"]["id"])
        field = self.claim_fields.get(e['i'])
        deadline = self.exercise_fields.get(e['i'])
        if deadline and 'E1' in selected:
            position = self.val(e['slot']['seg'][deadline.coordinate][1])
            g = self.decision(e,field_scope(self,e,deadline.coordinate),position)
            g.basis('object','U','own exercise condition')
            g.path.append(g.predicate(postponed(self,e,deadline)))
            yield 'E1','exercise condition',e,g
        amount = self.val(e.get("delta") or e.get("value"))
        proven_clear = e["op"]=="delete" and e["slot"]["id"] in getattr(self,"redemptions",{})
        permission = self.token and self.token.permissions.get(e["i"])
        if e['i'] in self.local_allowances and 'E3' in selected:
            owner,spender=self.keys(e)
            source,target,label=self.local_allowances[e['i']]
            g=self.decision(e,[resource,source or owner[1]],target or spender[1])
            g.basis('chooser','U',label)
            yield 'E3','allowance update',e,g
            return
        if permission and "E3" in selected:
            owner, spender = self.keys(e)
            owner_role = self.token.account(self,permission.keys[0])
            spender_role = self.token.account(self,permission.keys[1])
            g = self.decision(e,[resource,owner_role or owner[1]],spender_role or spender[1])
            if owner_role:
                g.basis("chooser",owner_role,"allowance owner")
            cleared = e["op"] == "delete" or self.val(e.get("value")) == "0"
            if spender_role and (cleared or permission.bounded and permission.sign == "-"):
                g.basis("chooser",spender_role,"bounded allowance reduction")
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
            typed_balance = (e['ledger']=='balance' or self.state.get(str(e['slot']['id']),{}).get('ledger') in ('balance','balance_getter'))
            # Keep the earlier heuristic for ledgers without an observed redemption use.
            legacy_ledger = eligible and e['slot']['id'] not in self.settlement_slots
            if (legacy_ledger or typed_balance or field or e['i'] in self.transfers or balance_decrease or decrease or redemption) and "E1" in selected:
                if field:
                    holder = self.val(e['slot']['seg'][field.coordinate][1])
                scope = field_scope(self,e,field.coordinate) if field and not typed_balance else [resource]
                g = self.decision(e,scope,holder)
                funding = self.funded_transfers.get(e['i'])
                if funding and funding[1]['portion']=='delegated debit':
                    for who,when in funding[0]:
                        g.basis('chooser',who,'funded balance transfer',when)
                if redemption:
                    amount=f"{resource}[{holder}]"
                    g.path.append(g.predicate((">",amount,"0")))
                if self.token:
                    self.token.bases(g,e)
                g.basis("object","U","own balance")
                excluded = self.token.excluded_spends(e["slot"]["id"]) if self.token else ()
                g.basis("chooser","U","consumed allowance",self.allowance(holder,amount,excluded))
                for w in self.writes:
                    if (w["f"]==e["f"] and w["slot"]["id"]==e["slot"]["id"] and w["i"]>e["i"]
                        and w["op"]=="add" and w.get("delta")==e.get("delta") and w["c"]==e["c"]):
                        self.signed_order(g,holder,self.principal(w),amount,"source")
                yield "E1","redeemable debit" if redemption else "debit",e,g
            if eligible and "E2" in selected:
                for w in self.writes:
                    if (w["f"]!=e["f"] or w["slot"]["id"]!=e["slot"]["id"] or w["i"]<=e["i"]
                        or w["op"]!="add" or not e.get("delta") or w.get("delta")!=e["delta"] or w["c"]!=e["c"]):
                        continue
                    dest = self.principal(w)
                    if dest is None:
                        continue
                    g = self.decision(w,[resource,holder],dest)
                    if self.token:
                        self.token.bases(g,w)
                    g.basis("chooser",holder,"ledger instruction origin")
                    self.signed_order(g,holder,dest,amount,"destination")
                    yield "E2","ledger destination",w,g
            return
        if "E3" not in selected or e["op"] not in ("add","set","append") or holder=="0":
            return
        if e['i'] in self.quota_writes:
            return
        if any(w["f"]==e["f"] and w["slot"]["id"]==e["slot"]["id"] and w["c"]==e["c"] and
               w["op"]=="subtract" for w in self.writes):
            return
        if not eligible:
            file,_,_,a,b = e["at"]
            statement = self.source[file][a:b].decode().strip()
            statement = " ".join(s.split("//")[0].strip() for s in statement.splitlines()).rstrip(";")+";"
            receipt = self.decider.choose(statement)
            self.semantic_sites.append({"at":e["at"], **receipt})
            if receipt["choice"]!="yes":
                return
        yield self.credit(e,holder,resource,"ledger credit")

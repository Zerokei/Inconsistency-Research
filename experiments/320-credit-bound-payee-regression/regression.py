"""Paired replay using source-reviewed, build-local payment/use links. No general inference."""
import argparse
import json
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
sys.path.insert(0,str(EX / "315-role-graph-regression"))
from bench import solve
from inputs import profiles, read, sha, source_bytes
from local_accounts import Projection
from semantics import FALSE, both, either, path
from solve import Program
import importlib.util

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

original = load("self_funding",EX/"318-role-only-credit-funding/replay.py")
PANEL = {
    "FlanBackstop": ("formal-c4-behodler","purchasePyroFlan(address,uint256)"),
    "EUSDMiningIncentives": ("formal-c4-lybra","purchaseOtherEarnings(address,bool)"),
    "Router": ("formal-c4-vader-2021-04-production-v2","addLiquidity(address,uint256,address,uint256)"),
    "Vader": ("formal-c4-vader-2021-04-production-v2","upgrade(uint256)"),
    "MintableAutoCompundRelockBonus": ("deployment-3c305b2cdabb0a64","stake(uint256)"),
}

class SelfFunding(Projection):
    funding = original.funding_by_role

class BoundFunding(SelfFunding):
    # Only these manually reviewed frozen graphs can supply a new proof.
    # The profile loader verifies the complete source set and bytecode host.
    sites = {
        "c486d39a3306eac38d948023de21b97b7104b1ff7002de4a31dd4a10cc891d0b": "backstop",
        "b12e663a6436b6c1cae3ab9b48a37511a9a036c9867f15432e864fa735b3c88e": "buyout",
        "40566c6b5befa5e84ebdf0dd31a867bf55106ccb0712ce376149dbccdd67153a": "liquidity",
        "9bd7784ba0631e2409ab4fbbcff35165f3f0319bd1cf1e796cce1a6ef211d523": "conversion",
        "5f9421745f27ebd964ef5cdab1cc23bde525e2ec9d25176147949a6c2355d158": "stake"
    }
    links = True
    delayed_self = False
    checked_only = False
    masked = frozenset()
    substitutes = {}

    def funding(self, amount, beneficiary, effect):
        base = super().funding(amount,beneficiary,effect)
        method = self.sites.get(self.entry.get("ir"))
        if method is None or beneficiary != "U":
            return base
        if (method == "stake" and not self.delayed_self) or (method != "stake" and not self.links):
            return base
        return either(base,getattr(self,method)(effect))

    def transfer(self,eid,asset,destination):
        match = next((p for p in self.pulls if p["i"]==eid and p["k"]=="asset_transfer_intent"),None)
        if not match or eid in self.masked:
            return FALSE
        actual = self.substitutes.get(eid,self.val(match.get("to")))
        # Roles must be bound to the audited expressions, rather than merely
        # admitting a valuation where arbitrary input equals the intended payee.
        if (self.val(match["from"]),self.val(match["asset"]),actual)!=("U",asset,destination):
            return FALSE
        return path(match["c"])

    def call(self,i,signature,receiver):
        frame=self.frames[i]
        return frame["n"]==signature and self.val(frame["recv"])==receiver

    def backstop(self,e):
        if self.checked_only or e["i"]!=16 or self.val(e["asset"])!="R4022.pyroFlan":
            return FALSE
        # Both pools are selected by the SAME payment asset; each also receives
        # mint instructions in this purchase. Only the final purchaser mint.
        flan,pyro="R4022.flanLPs[A0]","R4022.pyroFlanLPs[A0]"
        if not (self.call(9,"mint(address)",flan) and self.call(15,"mint(address)",pyro)):
            return FALSE
        return both(self.transfer(4,"A0",flan),self.transfer(10,"A0",pyro))

    def buyout(self,e):
        if e["i"]!=26 or self.val(e["asset"])!="R4972" or not self.call(39,"distributeRewards()","R4964"):
            return FALSE
        # Only EUSD settlement. The sibling LBR burn does not issue a payee receipt.
        return both(self.transfer(23,"R4970","R4964"),path([30]))

    def liquidity(self,e):
        if e["i"] not in (12,13) or not self.call(17,"addLiquidity(address,address,address)","R10375"):
            return FALSE
        # Key the deposit to its own helper return and the same asset as the
        # corresponding argument of Pools.addLiquidity. Never use the other leg.
        leg,write_name,helper,transfers = (
            (0,"mapMemberToken_depositBase",2,(2,4)) if e["i"]==12 else
            (1,"mapMemberToken_depositToken",9,(8,10)))
        settle=self.frames[17]
        asset=self.val(settle["args"][leg])
        if (self.val(settle["args"][2])!="U" or e["slot"]["name"]!=write_name or
            self.val(e["delta"])!=self.val(self.frames[helper]["out"]) or
            self.val(self.frames[helper]["args"][0])!=asset):
            return FALSE
        if self.checked_only:
            # The balance-delta branch uses the actual Pools balance change.
            transfers=transfers[1:]
        return either(*(self.transfer(i,asset,"R10375") for i in transfers))

    def conversion(self,e):
        if e["i"] not in (2,5) or not self.call(2,"transferFrom(address,address,uint256)","R15677"):
            return FALSE
        if self.frames[e["f"]]["n"]!="_mint(address,uint256)":
            return FALSE
        # The original require consumes this transfer's return before _mint.
        return both(self.transfer(0,"R15677","R15683"),path([1]))

    def stake(self,e):
        if e["i"]!=8 or e["slot"]["name"]!="_balances" or e["f"]!=27:
            return FALSE
        # In _stake the principal pull is after the credit, but mandatory on
        # successful exit. Fees are in different frames and have other payees.
        return self.transfer(10,"R4479.stakingToken","S")

def classify(model,compiler,scenario=None):
    queries=model.queries(compiler)
    claims=[]
    for q in queries:
        if q["family"]!="E3":continue
        if scenario is not None:
            q=dict(q,assume=both(q["assume"],scenario))
        program=Program(model)
        program.question(q)
        smt,answers,_=program.run()
        (_,success,gap),=answers
        assert success in ("sat","unsat") and gap in ("sat","unsat")
        claims.append(dict(effect=q["effect_index"],kind=q["kind"],location=q["at"][:3],
               checks=[success,gap],smt_sha256=sha(smt),risk=gap=="sat"))
    return claims

def panel_entry(raw,entry,state,compiler):
    ir=json.loads(raw)
    host=entry["host"]
    baseline=SelfFunding(ir,entry,state)
    bound=BoundFunding(ir,entry,state)
    assert bound.entry["ir"] in bound.sites
    result=dict(ir=entry["ir"],entry=entry["signature"],source=entry["file"],
                baseline=classify(baseline,compiler),bound=classify(bound,compiler))
    bound.checked_only=True
    result["checked"]=classify(bound,compiler)
    bound.checked_only=False

    # Counterfactuals delete or change only the proposed evidence, never the expected label.
    masks={"FlanBackstop":[4,10],"EUSDMiningIncentives":[23],"Router":[2,4,8,10],"Vader":[0]}
    branch_guards={"EUSDMiningIncentives":{"EUSD":[28],"burn":[29]},
                   "Router":{"base_transferTo":[3,5],"base_transferFrom":[3,6],"base_balance_delta":[4],
                             "token_transferTo":[9,11],"token_transferFrom":[9,12],"token_balance_delta":[10]}}
    if host in branch_guards:
        result["branches"]={}
        for branch,ids in branch_guards[host].items():
            result["branches"][branch]=dict(before=classify(baseline,compiler,path(ids)),after=classify(bound,compiler,path(ids)))
    if host in masks:
        result["substitute_payee"]={}
        for idx in masks[host]:
            bound.substitutes={idx:"unbound_payee"}
            result["substitute_payee"][str(idx)]=classify(bound,compiler)
        bound.substitutes={}
    if host=="MintableAutoCompundRelockBonus":
        # Separate the after-write self receipt from the external-payee comparison.
        bound.delayed_self=True
        result["principal_on_success"]=classify(bound,compiler)
        bound.masked={6,7}
        result["principal_without_fees"]=classify(bound,compiler)
        bound.masked={10}
        result["fee_only_both_active"]=classify(bound,compiler,path([8,22]))
    return result

def samples(original_positive):
    keys={tuple(x["key"]) for x in original_positive["evidence"].values()}
    for job,profile,graph in profiles():
        n=profile["number"]
        for gi,g in enumerate(graph["groups"]):
            for ei,entry in enumerate(g["entries"]):
                key=(job,n,gi,ei)
                selected=n==1 and PANEL.get(entry["host"])==(job,entry["signature"])
                if selected or key in keys:
                    yield key,entry,g["state"],profile,selected

def positive_results(reference,replays):
    results={}
    for root,rec in reference["roots"].items():
        result={}
        for mode,claims in replays.items():
            ids=[]
            for op in rec["evidence_ids"]:
                a=reference["evidence"][op]
                q=claims.get(op)
                if q and q["checks"]==["sat","sat"] and q["family"]==a["family"] and q["operands"]==a["operands"] and q["at"]==a["at"] and (not rec["strict"] or a["codegen"]):
                    ids.append(op)
            result[mode]=ids
        results[root]=result
    return results

def run():
    import unittest.mock as mock
    cache=EX/"315-role-graph-regression"
    assert sha((cache/"ir.zip").read_bytes())==read(cache/"cache.json")["ir_zip_sha256"]
    reference=read(cache/"positive-reference.json")
    reference_keys={tuple(x["key"]) for x in reference["evidence"].values()}
    profile_locks={}
    modes={"frozen":Projection,"self":SelfFunding,"bound":BoundFunding}
    recs={name:{} for name in modes}
    panel={}
    with zipfile.ZipFile(cache/"ir.zip") as archive:
        for key,entry,state,profile,selected in samples(reference):
            compiler=profile["compiler"]["version"]
            raw=archive.read(entry["ir"])
            assert sha(raw)==entry["ir"]
            if selected:
                assert entry["codegen"] and entry["host"] not in panel
                panel[entry["host"]]=panel_entry(raw,entry,state,compiler)
                for unit in profile["sources"]:
                    source_bytes(unit["sha256"])
                profile_locks[key[0]]=dict(config=profile["config_sha256"],compiler=compiler,
                    source_hashes={u["path"]:u["sha256"] for u in profile["sources"]})
            if key in reference_keys:
                for name,cls in modes.items():
                    claims=solve(raw,entry,state,compiler,list(key[:2]),cls)["claims"]
                    recs[name].update({c["id"]:c for c in claims})
    assert set(panel)==set(PANEL)
    positive=positive_results(reference,recs)
    for record in positive.values():
        assert record["frozen"]
    ev=original.evaluate
    class EnabledBound(BoundFunding):
        candidate=None
        def eligible_ledger(self,e):
            return e is self.candidate or super().eligible_ledger(e)
    with mock.patch.object(ev,"Projection",BoundFunding),mock.patch.object(ev,"Enabled",EnabledBound):
        small=ev.main()
    paired=read(EX/"318-role-only-credit-funding/results.json")
    assert small["stats"]==paired["current"]
    return dict(panel=panel,positive=positive,short_panel=small["stats"],profiles=profile_locks)

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--freeze",action="store_true")
    args=cli.parse_args()
    result=run()
    data=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    out=HERE/"results.json"
    if args.freeze:
        with out.open("x") as f:f.write(data)
    else:assert out.read_text()==data
    for h,r in result["panel"].items():
        print(h,{k:[c["effect"] for c in r[k] if c["risk"]] for k in ("baseline","bound","checked")})
    print("Positive evidence lost",{k:[m for m,ev in v.items() if not ev] for k,v in result["positive"].items() if not all(v.values())})

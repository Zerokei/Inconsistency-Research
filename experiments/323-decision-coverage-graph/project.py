"""Map known source slices and declared policies to a graph. No prior verdicts or allowed formula."""
from functools import cache


class Graph:
    def __init__(self, raw):
        self.raw = raw
        self.terms, self.ids, self.functions, self.slots = [], {}, {}, {}
        self.decisions, self.bases, self.sites = [], [], []
        self.path = [self.ref(self.expr(e["condition"])) for e in raw["events"] if e["kind"] == "guard"]

    @cache
    def expr(self, index):
        op, *args = self.raw["terms"][index]
        if op == "atom":
            return args[0]
        return (op, *(self.expr(i) for i in args))

    def ref(self, x):
        if x not in self.ids:
            if isinstance(x, str):
                row = ["constant" if x.isdecimal() else "atom"]
            else:
                op, *args = x
                if op == "call":
                    op = ("call", args.pop(0))
                ops = {"!":"not","&&":"and","||":"or","==":"eq","!=":"ne","ite":"ite"}
                prefix = [ops[op]] if op in ops else ["uf", self.functions.setdefault(op,len(self.functions))]
                row = prefix + [self.ref(a) for a in args]
            self.ids[x] = len(self.terms)
            self.terms.append(row)
        return self.ids[x]

    def key(self, slot, scope):
        return dict(slot=self.slots.setdefault(slot,len(self.slots)), scope=[self.ref(x) for x in scope])

    def decision(self, slot, scope, chooser, obj, site):
        self.decisions.append(dict(**self.key(slot,scope),chooser=self.ref(chooser),object=self.ref(obj)))
        self.sites.append([site["unit"],site["line"]])

    def basis(self, slot, scope, axis, bound, *conditions):
        self.bases.append(dict(**self.key(slot,scope),axis=axis,bound=self.ref(bound),
                               when=[self.ref(x) for x in conditions]))

    def export(self):
        return dict(terms=self.terms,path=self.path,decisions=self.decisions,bases=self.bases)


def project(raw, policy):
    g = Graph(raw)
    x = {k:g.expr(i) for k,i in raw["operands"].items()}
    events = raw["events"]
    def calls(name):
        return [e for e in events if e.get("symbol") == name]
    def call(name):
        e, = calls(name)
        return e
    def args(e):
        return [g.expr(i) for i in e["args"]]
    def val(e,k):
        return g.expr(e[k])
    def returned(e):
        return ("call",e["symbol"],val(e,"receiver"),*args(e))
    def write(target):
        e, = [e for e in events if e["kind"]=="write" and val(e,"target")==target]
        return e

    mode = policy["decision"]
    if mode == "account_dispatch":
        use = call("call")
        account = val(use,"at")
        g.decision("invoke", [account], val(use,"sender"), ("tuple", x["target"],x["calldata"]), use)
        g.basis("invoke", [account], "chooser", policy["owner"])
        guard = ("call",policy["approval_method"],policy["approval_registry"],account,"caller")
        g.basis("invoke", [account], "chooser", "caller", guard)
    elif mode == "market_identity":
        trade, report = call("IBabyPair.swap"), call("ISwapMining.swap")
        account, a, b, _ = args(report)
        pid = ("index",policy["index_by_pair"],x["credited_pool"])
        user = ("index",("index",policy["credit_registry"],pid),account)
        credit = write(("field",user,"quantity"))
        scope = [val(credit,"at"),account,a,b]
        g.decision("market",scope,"caller",val(trade,"receiver"),credit)
        pool = x["credited_pool"]
        registered = ("field",("index",policy["pool_registry"],("index",policy["index_by_pair"],pool)),"pair")
        g.decision("market",scope,"caller",registered,credit)
        g.basis("market",[val(report,"receiver"),account,a,b],"object",pool)
    elif mode == "debit_holder":
        w = write(x["balance"])
        _, ledger, holder = val(w,"target")
        g.decision("debit", [val(w,"at"),ledger],val(w,"sender"),holder,w)
        g.basis("debit", [val(w,"at"),policy["balances"]],"object",val(w,"sender"))
        assert not calls(policy["spend_authority"])  # these slices contain no allowance consumption
    elif mode == "order_destination":
        if "message_type" in policy:
            w = write(("index",policy["balances"],x["destination"]))
            token, holder, dest = x["token"],x["holder"],x["destination"]
            g.decision("destination",[token,holder],"caller",dest,w)
            g.basis("destination",[token,holder],"chooser",holder)
            for recovery in calls("ecrecover"):
                digest = args(recovery)[0]
                outer = digest[3]
                payload_hash = outer[5]
                payload = payload_hash[3]
                assert digest[:2] == payload_hash[:2] == ("call","keccak256")
                assert outer[:3] == ("call","encodePacked","abi") and outer[4] == policy["domain"]
                assert payload[:4] == ("call","encode","abi",policy["message_type"])
                owner, signed_to, _, nonce, _ = payload[4:]
                assert nonce == ("index",policy["nonces"],owner)
                signer = returned(recovery)
                g.basis("destination",[val(recovery,"at"),owner],"object",signed_to,
                        ("!=",signer,"0"),("==",signer,owner))
        else:
            use = call("call")
            asset, holder = val(use,"receiver"),x["holder"]
            g.decision("destination",[asset,holder],"caller",x["destination"],use)
            g.basis("destination",[asset,holder],"chooser",holder)
            for p in calls(policy["token_allowance"]):
                owner, spender, *_ = args(p)
                g.decision("spender",[asset,holder],"caller",val(use,"at"),use)
                g.basis("spender",[val(p,"receiver"),owner],"object",spender)
    elif mode == "credit_recipient":
        mint = call("TwabController.mint")
        recipient = args(mint)[0]
        controller = val(mint,"receiver")
        scope = [controller,x["origin"]]
        g.decision("recipient",scope,"caller",recipient,mint)
        if "entitled" in x:
            g.basis("recipient",[policy["controller"],policy["fee_ledger"]],"object",policy["fee_recipient"])
        else:
            pay = call("SafeERC20.safeTransferFrom")
            asset, buyer, recv, _ = args(pay)
            g.basis("recipient",[policy["controller"],asset],"chooser",buyer,("==",recv,val(mint,"at")))
    else:
        raise ValueError(mode)
    return g

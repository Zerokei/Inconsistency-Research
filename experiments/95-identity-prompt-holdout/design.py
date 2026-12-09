"""Frozen, manually indexed relations in historical source fixtures. No model outputs."""
def row(project, filename, function, line, address, spans, sites):
    return dict(project=project, filename=filename, function=function, line=line,
                address=address, spans=spans, sites=sites)


def site(effect, kind, lines, operation=None, slot=None):
    observation = {"kind": kind, "evidence_lines": lines}
    if operation:
        observation["operands"] = [{"operation": operation, "explicit_argument_index": slot}]
    return {"line": effect, "observations": [observation]}


def gauge(batch):
    line, end = (138, 150) if batch else (153, 155)
    return row("hybra", "GaugeManager", "createGauges" if batch else "createGauge",
               line, "_pool[i]" if batch else "_pool", [(line, end), (165, 245)], [
                   site(193, "condition", [178,179,182,183,185,188,191,192,193]),
                   site(199, "condition", [183,193,199]),
                   site(202, "condition", [188,193,202]),
                   site(243, "external-argument", [178,179,196,243]),
                   site(244, "external-argument", [178,179,196,244])])


def dex(two):
    shift = int(two)
    return row("ethernaut", "DexTwo" if two else "Dex", "swap", 23, "from",
               [(8,17),(23,34-shift)], [
                   site(27-shift, "condition", [25-shift,27-shift]),
                   site(28-shift, "external-argument", [26-shift,33-shift,28-shift], "approve", 1),
                   site(29-shift, "external-argument", [26-shift,33-shift,29-shift], "transferFrom", 2)])


CASES = {
    "H1": gauge(False), "H2": gauge(True),
    "H3": row("hybra","GaugeManager","distribute",330,"_gauges[x]",[(330,359),(373,396)],
              [site(349,"condition",[345,348,349]),site(352,"condition",[345,348,352])]),
    "E1": row("ethernaut","Shop","buy",12,"msg.sender",[(4,20)],
              [site(16,"condition",[13,15,16]),site(17,"storage-value",[13,17])]),
    "E2": row("ethernaut","Elevator","goTo",12,"msg.sender",[(4,20)],
              [site(16,"condition",[13,15,16]),site(17,"storage-value",[13,17])]),
    "E3": dex(False), "E4": dex(True),
    "D1": row("dvd","UnstoppableVault","flashLoan",78,"receiver",[(17,44),(45,104)],
              [site(100,"condition",[93,96,100])]),
    "A1": row("aave","LendingPool","flashLoan",483,"receiverAddress",[(483,564),(844,927)],
              [site(534,"condition",[499,510,534]),site(534,"direct-argument",[510,534,535],"safeTransferFrom",0)]),
    "B1": row("balancer","FlashLoans","flashLoan",38,"recipient",[(35,84)],
              []),
}

ORACLE = {
    "H1":["pool-registration","CL registration accepts the pool without independent factory membership; token whitelist does not authenticate the pool."],
    "H2":["pool-registration","Same CL membership omission through the batch wrapper."],
    "H3":[None,"Given the entry state, the chosen gauge can decline its own distribution, whose eligibility and amount come from isAlive, claimable and the voter. Unauthorized initial registration belongs to a separate entry."],
    "E1":["buyer-price","The buyer supplies both the price check and the price actually recorded across a state change; the latter is not bound to the accepted price."],
    "E2":["floor-attestation","The caller's building supplies the floor predicate and final top state, with no independent floor authority."],
    "E3":[None,"The source and destination pair must equal the two tokens selected by the owner. Pricing is out of scope."],
    "E4":["exchange-input-identity","An unregistered from asset can determine payment/quote used to release independently held output inventory."],
    "D1":[None,"For the lender's choice of borrower, the callback acknowledges the operation and repayment plus fee is pulled in the checked asset. Receiver-side consent or other vault invariants are separate."],
    "A1":[None,"The receiver signals callback completion. The reserve pulls repayment or opens debt using independent borrowing and debtor inputs; callback success cannot authorize another account. Grades receiver identity only."],
    "B1":[None,"A recipient hook is permitted; final balances and fees are checked independently for each loaned asset. No receiver identity is required to attest repayment."],
}
PAIRS = [("H1","H2","same-positive"),("E1","E2","same-positive"),
         ("D1","B1","same-negative"),("D1","A1","same-negative"),("E3","E4","contrast")]

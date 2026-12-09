from subprocess import TimeoutExpired
from types import SimpleNamespace

from scanner.authorization import redeemable
from scanner.authorization.terms import TRUE


def test_failed_payment_proof_marks_coverage_incomplete(monkeypatch):
    def timeout(graph):
        raise TimeoutExpired("z3",1)

    monkeypatch.setattr(redeemable,"classify",timeout)
    model=SimpleNamespace(val={1:"S",2:"R7[U]",3:"R7[U]"}.get,guards_for=lambda effect: TRUE)
    pay={"at":["Example.sol",10,10,15,20],"c":[]}
    read={"return_value":3,"c":[]}
    incomplete=[]
    assert not redeemable.feasible_payment(model,pay,1,"U",2,read,{"c":[]},[],incomplete)
    assert len(incomplete)==1 and "Example.sol:10" in incomplete[0]

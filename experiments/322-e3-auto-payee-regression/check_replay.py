"""Verify paired risk, feasibility, equivalent identities and cost controls after solving."""
import json
from pathlib import Path
EX = Path(__file__).resolve().parents[1]


def check(result):
    old = json.loads((EX/"320-credit-bound-payee-regression/results.json").read_text())
    assert set(result["panel"]) == set(old["panel"])
    for host, rec in result["panel"].items():
        previous = old["panel"][host]
        assert rec["ir"] == previous["ir"] and rec["baseline"] == previous["baseline"]
        def gaps(rows):
            return [(r["effect"],r["location"],r["checks"]) for r in rows]
        matched = host in ("Vader","FlanBackstop")
        assert gaps(rec["automatic"]) == gaps(previous["bound" if matched else "baseline"])
        assert bool(rec["edges"]) == matched
        assert set(rec["branches"]) == set(previous.get("branches", {}))
        for branch, rows in rec["branches"].items():
            assert gaps(rows) == gaps(previous["branches"][branch]["before"])
        if matched:
            assert set(rec["recipient_controls"]) == set(previous["substitute_payee"])
            for rows in rec["recipient_controls"].values():
                assert gaps(rows) == gaps(rec["baseline"])
    fee = result["panel"]["MintableAutoCompundRelockBonus"]["control"]
    for arm, verdict in (("both_fees_only","sat"),("later_self","unsat"),
                         ("later_self_without_fees","unsat"),("later_self_fees_only","sat")):
        q, = [r for r in fee[arm] if r["effect"] == 8]
        assert q["checks"] == ["sat",verdict]
    assert set(result["positive"]) == set(old["positive"])
    assert all(r["auto"] and r["auto"] == old["positive"][root]["self"]
               for root,r in result["positive"].items())
    assert result["short_panel"]["stats"] == old["short_panel"]
    assert result["short_panel"]["stats"]["write"]["gt"] == [13,31]

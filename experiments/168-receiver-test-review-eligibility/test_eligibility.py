from pathlib import Path
from runpy import run_path

eligible = run_path(str(Path(__file__).with_name("trial.py")))["eligible"]


def test_unresolved_duty_survives_without_a_state_witness():
    claims = {"p0": "reported effect", "d0": "earlier obligation"}
    assert eligible(claims, {"p0": {}, "d0": {}}) == {"d0": "earlier obligation"}


def test_an_assertion_for_one_effect_is_not_inherited_by_its_sibling():
    claims = {"p0": "balance", "p1": "classification"}
    refs = {"p0": {"test-01/2": "balance"}, "p1": {}}
    assert eligible(claims, refs) == {"p0": "balance"}

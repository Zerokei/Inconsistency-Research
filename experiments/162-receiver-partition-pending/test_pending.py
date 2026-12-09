from copy import deepcopy
from unittest.mock import patch

import pytest

import policy


@pytest.mark.parametrize("checks,expected", [
    ((("completed","indeterminate"),("completed","indeterminate")),"unresolved"),
    ((("completed","indeterminate"),("completed","effective")),"confirmed"),
    ((("completed","indeterminate"),("completed","isolated")),"confirmed"),
    ((("completed","indeterminate"),("invalid_answer",None)),"confirmed"),
    ((),"confirmed")
])
def test_only_two_matching_valid_pending_decisions_change_the_alarm(checks,expected):
    base = {"effects":[{"verdict":"confirmed","authority_basis":"designated_component"},
                       {"verdict":"excluded","authority_basis":"no_source_gap"}]}
    draws = [{"status":s,**({"answer":{"p0":{"basis":b}}} if b else {})} for s,b in checks]
    with patch.object(policy,"review",return_value=(deepcopy(base),draws)):
        result,_ = policy.apply({},base,{},None)
    assert result["effects"][0]["verdict"] == expected
    assert result["effects"][1] == base["effects"][1]
    assert ("review_reason" in result["effects"][0]) == (expected == "unresolved")

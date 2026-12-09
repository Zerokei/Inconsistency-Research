"""Regression cases for polarity, event position and retained uncertainty."""
from copy import deepcopy

import pytest
from review import attribute


def ref(line):
    return {"file": "F", "line": line}


PACKET = {"documents": [{"file":"F", "lines":[f"{n} evidence" for n in (1, 2, 3, 4, 5, 7)]}],
          "review_paths": {
              "P1": {"frames":[ref(2),ref(5)], "earlier_entry_calls":[ref(3)],
                     "directional_reads":[{**ref(2), "self_is_owner":True, "self_is_spender":False}]},
              "P2": {"frames":[ref(7)], "earlier_entry_calls":[], "directional_reads":[]}}}
HELD = {"path":"P1", "basis":"allowance", "grantor":"asset_holder", "grantee":"forwarder",
        "resource_owner":"asset_holder", "event":"exercise", "location":"selected_call",
        "changes_with_function":"yes", "boundary":"exceeded", "decision":"disposition",
        "authorization_basis":"scoped authority", "conditions":"sufficient allowance",
        "event_ref":ref(5), "direction_refs":[ref(4)], "effect_refs":[ref(5)]}
GIVEN = {**HELD, "grantor":"forwarder", "grantee":"downstream", "resource_owner":"forwarder",
         "event":"grant", "direction_refs":[ref(2)], "event_ref":ref(3), "effect_refs":[ref(3),ref(5)]}


def result(*effects, choice="free"):
    return attribute(PACKET, {"choice":choice,"choice_basis":"source rule","choice_refs":[ref(1)],
                             "effects":list(effects),"unresolved":""})


def test_two_independent_authority_directions():
    row = result(HELD, GIVEN)
    assert row["verdict"] == "confirmed"
    assert [(f["category"], f["disposition"]) for f in row["findings"]] == [
        ("holder_to_forwarder_allowance","c1"), ("forwarder_to_downstream_allowance","independent")]
    assert result(GIVEN)["verdict"] == "unresolved"


@pytest.mark.parametrize("changes,reason", [
    ({"direction_refs":[ref(2)]}, "direction_conflicts_with_typed_read"),
    ({"grantee":"unknown"}, "unbound_allowance_parties"),
    ({"grantor":"forwarder"}, "unbound_allowance_parties"),
    ({"event_ref":ref(3),"effect_refs":[ref(3),ref(5)]}, "event_precedes_selected_call"),
    ({"path":"P2"}, "selected_call_not_cited"),
    ({"direction_refs":[ref(99)]}, "missing_or_unbound_reference"),
    ({"event_ref":ref(4)}, "missing_or_unbound_reference"),
    ({"location":"other_branch"}, "other_branch"),
    ({"location":"other_entry"}, "other_entry"),
    ({"changes_with_function":"no"}, "separate_from_function_choice"),
])
def test_counterevidence(changes, reason):
    row = result({**HELD, **changes})
    assert row["verdict"] == "unresolved"
    assert row["findings"][0]["reason"] == reason


def test_other_authorities_and_legal_controls():
    assert result({**HELD, "basis":"role", "grantor":"protocol"})["verdict"] == "confirmed"
    assert result({**HELD, "boundary":"authorized"})["verdict"] == "refuted"
    assert result(HELD, choice="bound")["verdict"] == "refuted"
    assert result(HELD, choice="unknown")["verdict"] == "unresolved"


def test_use_of_forwarder_owned_assets_through_selected_operation():
    use = {**GIVEN, "event":"exercise", "event_ref":ref(5)}
    row = result(use)
    assert row["verdict"] == "confirmed"
    assert row["findings"][0]["category"] == "forwarder_to_downstream_allowance"


def test_role_as_spender_cannot_support_outgoing_grant():
    packet = deepcopy(PACKET)
    read = packet["review_paths"]["P1"]["directional_reads"][0]
    read.update(self_is_spender=True,self_is_owner=False)
    assert attribute(packet, {"choice":"free","choice_basis":"source","choice_refs":[ref(1)],"effects":[GIVEN],
                              "unresolved":""})["findings"][0]["reason"] == "direction_conflicts_with_typed_read"

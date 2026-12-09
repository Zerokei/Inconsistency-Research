from finalize import normalize
from test_attribution import GIVEN, HELD, PACKET, ref


def apply(*effects, sites=None):
    slot = {"assessment":"", "effects":[]}
    return normalize(PACKET, {
        "choice":"free","choice_refs":[ref(1)],"choice_basis":"entry","unresolved":"",
        "received_authority":{**slot,"effects":list(effects)}, "managed_authority":slot, "outgoing_authority":slot,
    }, {"P1":[ref(3)]} if sites is None else sites)


def test_labels_do_not_overrule_a_grounded_grant():
    wrong = {**GIVEN, "grantor":"asset_holder", "resource_owner":"asset_holder"}
    record = apply(wrong, HELD)
    assert record["verdict"] == "confirmed"
    assert [(f["category"],f["disposition"]) for f in record["findings"]] == [
        ("forwarder_to_downstream_allowance","independent"), ("holder_to_forwarder_allowance","c1")]
    assert record["grounded_grants"][0]["model_fields"]["grantor"] == "asset_holder"
    assert apply(wrong)["verdict"] == "unresolved"


def test_correction_needs_matching_path_event_and_typed_grant():
    wrong = {**GIVEN, "grantor":"asset_holder", "resource_owner":"asset_holder"}
    assert not apply(wrong, sites={"P2":[ref(3)]})["grounded_grants"]
    assert not apply({**wrong,"event":"exercise"})["grounded_grants"]
    assert not apply({**wrong,"event_ref":ref(4)})["grounded_grants"]

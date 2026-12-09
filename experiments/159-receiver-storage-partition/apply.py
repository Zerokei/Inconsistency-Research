"""Review source-bound storage partition evidence against already reported effects."""
import json
from copy import deepcopy
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "152-receiver-claim-review"))
from review_claims import api, request as review_request, validate


def requests_for(packet, primary, proof):
    if packet["id"] != primary["task_id"] or packet["id"] != proof["task"]:
        raise ValueError("Mismatched receiver")
    certificate = proof["certificate"]
    if certificate is None:
        return None
    if certificate["kind"] != "all_writes_under_immediate_caller" or any(
        packet["entry"][k] != certificate["entry"][k] for k in ("path", "start", "end")
    ):
        raise ValueError("Unbound certificate")
    claims = {
        f"p{i}": {k: effect[k] for k in ("effect", "obligation", "entry_difference", "conditions_or_gaps")}
        for i, effect in enumerate(primary["effects"]) if effect["verdict"] == "confirmed"
    }
    if not claims:
        return None
    body = json.loads(review_request(packet, claims))
    body["instructions"] = (HERE / "prompt.txt").read_text()
    body["input"] = json.dumps(dict(packet=packet, certificate=certificate, claims=claims), ensure_ascii=False)
    return api.encode(body), claims


def apply(packet, primary, proof, directory, live=False):
    result = deepcopy(primary)
    prepared = requests_for(packet, primary, proof)
    if prepared is None:
        return result, []
    body, claims = prepared
    digest = api.sha(body)
    checks = []
    for slot in ("first", "repeat"):
        api.HERE = directory
        rec = api.request(digest, slot, body, not live)
        check = dict(status=rec["status"], sha256=digest)
        if check["status"] == "completed":
            try:
                check["answer"] = validate(rec["answer"], packet, claims)
            except (KeyError, ValueError, TypeError) as exc:
                check.update(status="invalid_answer", error=str(exc))
        checks.append(check)
    for key in claims:
        if all(c.get("answer", {}).get(key, {}).get("judgment") == "refuted" for c in checks):
            effect = result["effects"][int(key[1:])]
            effect.update(verdict="excluded", authority_basis="no_source_gap",
                          original_authority_basis=effect["authority_basis"], original_verdict="confirmed")
    return result, checks

"""Annotate each static child with the shadow recommendation, keeping all Taint tasks."""
from hashlib import sha256

from prepare import encoded, read
from run import runner


def annotate(inventory, cohort, requests, receipts, response_version):
    if set(inventory) != set(cohort) or set(inventory) != set(requests):
        raise ValueError("Static inventory and Decisions requests differ")
    if {p.stem for p in receipts.glob("*.json")} - set(inventory):
        raise ValueError("Unknown shadow receipt")
    recommendations = {}
    for key in inventory:
        digest = sha256(encoded(requests[key])).hexdigest()
        if digest != cohort[key]["request_sha256"]:
            raise ValueError(f"Request identity mismatch: {key}")
        path = receipts / (key + ".json")
        status, choice = "pending", None
        if path.exists():
            record = read(path)
            if (record["key"], record["request_sha256"]) != (key, digest):
                raise ValueError(f"Receipt identity mismatch: {key}")
            status = record["status"]
            if status == "answered":
                choice = runner.api.validated_answer(record["response"], response_version)["choice"]
        recommendations[key] = dict(status=status, choice=choice,
                                    would_defer=choice in {"compliant", "out_of_scope"},
                                    taint_eligible=True)
    return recommendations

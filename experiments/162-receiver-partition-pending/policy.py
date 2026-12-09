"""Keep a proven namespace's repeatedly ungrounded claims in the manual queue."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SCOPE = HERE.parent / "161-receiver-partition-entitlement"
sys.path.insert(0,str(SCOPE))
from rights import review


def apply(packet, primary, proof, directory, live=False):
    result, checks = review(packet,primary,proof,directory,live)
    if len(checks) != 2 or any(c["status"] != "completed" for c in checks):
        return result, checks
    for i,e in enumerate(result["effects"]):
        if e["verdict"] != "confirmed":
            continue
        key = f"p{i}"
        if all(c["answer"][key]["basis"] == "indeterminate" for c in checks):
            e.update(original_verdict=e["verdict"],original_authority_basis=e["authority_basis"],
                     verdict="unresolved",authority_basis="undetermined",
                     review_reason="repeated_unestablished_entitlement_under_proven_partition")
    return result, checks

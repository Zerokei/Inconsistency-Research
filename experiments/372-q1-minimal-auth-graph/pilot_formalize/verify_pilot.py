"""Offline replay of the five completed single-path formalizations."""

from q1_graph import analyze_q1

from formalize_f1_behodler import build_s01
from formalize_f2_quixotic import build_f2
from formalize_f3_anyswap_permit import build_f3
from formalize_f4_oneinch_rfq import build_f4
from formalize_f6_anyswap_v6_twp import build_f6


CASES = (
    ("F1", build_s01, "SUSPICIOUS", {"m1": ("sender", "S", "SUSPICIOUS")}, None),
    ("F2", build_f2, "SUSPICIOUS", {
        "m1": ("seller", "buyer", "COVERED_SHIELD"),
        "m2": ("buyer", "royaltyRecipient", "SUSPICIOUS"),
        "m3": ("buyer", "_makerWallet", "SUSPICIOUS"),
        "m4": ("buyer", "seller", "SUSPICIOUS"),
    }, "HARD_RED_LINE_CONTRACT_SPENDER"),
    ("F3", build_f3, "SUSPICIOUS", {
        "m1": ("from", "path[0]", "SUSPICIOUS"),
    }, "HARD_RED_LINE_EXTERNAL_PERMIT"),
    ("F4", build_f4, "SAFE", {
        "m1": ("order.maker", "target", "COVERED_SHIELD"),
        "m2": ("U", "order.maker", "COVERED_REACH"),
    }, None),
    ("F6", build_f6, "SAFE", {"m1": ("target", "to", "COVERED_SHIELD")}, None),
)


def main():
    print("CASE  VERDICT     CHECKED EDGES  |  REQUIRED REJECTION")
    for case, build, expected_verdict, expected_edges, required_code in CASES:
        graph = build().build()
        errors = graph.validate()
        if errors != []:
            raise AssertionError(f"{case} invalid graph: {errors}")
        report = analyze_q1(graph)
        if report.verdict != expected_verdict:
            raise AssertionError(f"{case}: expected {expected_verdict}, got {report.verdict}")
        statuses = {edge.edge_id: edge.status for edge in report.checked_edges}
        for edge_id, expected in expected_edges.items():
            edge = graph.money_edges[edge_id]
            actual = (edge.src, edge.dst, statuses.get(edge_id))
            if actual != expected:
                raise AssertionError(f"{case} {edge_id}: expected {expected}, got {actual}")
        if case == "F2" and graph.money_edges["m1"].asset != "NFT(contractAddress, tokenId)":
            raise AssertionError("F2 m1: expected the seller's NFT")
        codes = {item.code.value for item in graph.rejected_evidence}
        if required_code is not None and required_code not in codes:
            raise AssertionError(f"{case}: missing {required_code}, got {sorted(codes)}")
        summary = ", ".join(f"{key}={value}" for key, value in statuses.items())
        print(f"{case:<4}  {report.verdict:<10}  {summary}  |  {required_code or '—'}")
    print(f"{len(CASES)}/{len(CASES)} passed")


if __name__ == "__main__":
    main()

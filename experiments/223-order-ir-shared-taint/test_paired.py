from cohort import HERE, DEBIT, bind, read
from score import static_matches


def test_shared_question_and_evidence_parity():
    shared = read(HERE / "inputs.json")
    dedicated = read(HERE / "order-specialist/inputs.json")
    debit = read(DEBIT / "inputs.json")
    used = set()
    for row in read(HERE / "inventory.json"):
        key = row["task"]
        if not key:
            assert row["candidate_count"] == 0
            continue
        used.add(key)
        left = shared[key]
        right = (debit[row["prior_task"]] if row["family"]=="debit" else dedicated[row["specialist_task"]])
        assert left["question"] == (HERE / "question.txt").read_text().strip()
        assert left["documents"] == right["documents"] and left["observations"] == right["observations"]
        assert left["question"] != right["question"]
        assert set(left) == {"question", "observations", "documents"}
    assert used == set(shared)


def test_signed_order_pair_keeps_all_effects_and_correct_signers():
    static = read(HERE / "order-static.json")
    for name, signer, guard in [("fillBuyOrder", "buyer", 1695), ("fillSellOrder", "seller", 1650)]:
        row, = (r for r in static if r["function"] == name)
        assert len(row["candidates"]) == 3
        for c in row["candidates"]:
            assert c["roles"]["payer"]["text"] == "buyer"
            s, = c["signer_checks"]
            assert s["expected_signer"]["text"] == signer and s["check"]["start_line"] == guard
            assert "price" in s["digest"]["text"] and "paymentERC20" in s["digest"]["text"]
            assert "signature" == s["signature_arguments"][0]["text"]


def test_static_matching_requires_identical_member_and_site():
    row, = (r for r in read(HERE / "order-static.json") if r["function"] == "migrate")
    def check(term, line):
        return static_matches(row, {"effects":[{"payer_path":term,"site_line":line}]})
    assert check("#0.recipient", 1082) == [True]
    assert check("#0.pair", 1082) == [False]
    assert check("#0.recipient", 918) == [False]

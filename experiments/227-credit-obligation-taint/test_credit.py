import gzip
import json

from batch import COMMON, CREDIT, HERE, ROOT, obligation, read, verify


def test_same_prompt_and_all_prior_bindings():
    verify()
    for name in ("prompt.txt", "question.txt"):
        assert (HERE / name).read_bytes() == (COMMON / name).read_bytes()
    old = read(COMMON / "inputs.json").values()
    assert sum(len(p["obligations"]) for p in old) == 68
    for p in old:
        assert [obligation(c) for c in p["observations"]["candidates"]] == p["obligations"]


def test_ten_inputs_use_only_archived_evidence_and_one_rule():
    inputs = read(HERE / "inputs.json")
    inventory = read(HERE / "inventory.json")
    archive = json.loads(gzip.decompress((CREDIT / "inputs.json.gz").read_bytes()))
    assert len(inputs) == len(inventory) == 10
    assert len({o["action"] for p in inputs.values() for o in p["obligations"]}) == 1
    for r in inventory:
        p, a = inputs[r["task"]], archive[r["archive_key"]]
        assert p["observations"]["typed_effects"] == a["effects"]
        assert len(p["documents"]) == len(a["documents"])
        assert r["host"] == a["host"] and r["entry"] == a["entry"]
        for doc in p["documents"]:
            original = a["documents"][doc["fragment"]]
            assert [s.split(" ",1)[1] for s in doc["lines"]] == original["code"].splitlines()
        for c,o in zip(p["observations"]["candidates"],p["obligations"],strict=True):
            assert c["source"] in a["effects"] and o == obligation(c)
        assert p["question"] == (COMMON / "question.txt").read_text().strip()
        body = json.dumps(p).lower()
        assert all(term not in body for term in ("ground_truth","evaluation_reference","datasets/test_cases/",
                                                 "/buggy/","/fixed/","archive_key","old_verdict","classification"))


def test_prespecified_gt_effects_and_safe_contrasts():
    inv = {r["archive_key"]:r for r in read(HERE / "inventory.json")}
    ps = read(HERE / "inputs.json")
    scope = read(CREDIT / "evaluation.json")
    expected = {27:("balance",330), 46:("external_allowance",2684), 51:("balance",379),
                65:("balance",39), 91:("external_issuance",31), 99:("share_deposit",4683)}
    for k,e in scope["targets"].items():
        c = ps[inv[e["key"]]["task"]]["observations"]["candidates"]
        assert expected[int(k)] in {(x["source"]["kind"],x["source"]["line"]) for x in c}
    def obligations(e):
        return ps[inv[e["key"]]["task"]]["obligations"]
    grant, = obligations(scope["targets"]["46"])
    own, = obligations(next(e for e in scope["controls"] if e["host"]=="cERC20"))
    assert grant["principal"]=="LevErc20" and own["principal"]=="owner"
    shares, pool_approval = obligations(scope["targets"]["99"])
    assert shares["amount"].startswith("return ") and shares["recipient"]=="msg.sender"
    assert shares["principal"] != shares["recipient"] and pool_approval["principal"]=="UlyssesRouter"
    assert all(obligations(e) for e in scope["controls"])


def test_receipts_match_archived_requests_and_root_scoring():
    from evaluate import results
    data = results()
    assert data==read(HERE / "results.json")
    assert data["valid"]==10 and data["obligations"]==11
    for r in data["rows"]:
        assert 2<=len(set(r["source_lines"]))<=5 and not r["unseen"]

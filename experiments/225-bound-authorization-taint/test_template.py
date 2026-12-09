from batch import HERE, BASE, DEBIT, SPECIAL, PATCH, RULES, artifacts, obligation, read


def test_all_queued_effects_retain_their_evidence_and_use_one_question():
    frozen=artifacts()
    for name,data in frozen.items():
        assert (HERE/name).read_bytes()==data
    packets=read(HERE/"inputs.json")
    parents={d.name:read(d/"inputs.json") for d in (DEBIT,SPECIAL,PATCH)}
    assert {p["question"] for p in packets.values()}=={(HERE/"question.txt").read_text().strip()}
    count=0
    for r in read(HERE/"inventory.json"):
        if not r["task"]:
            assert r["candidate_count"]==0
            continue
        p=packets[r["task"]]
        old=parents[r["specialist_source"]][r["specialist_task"]]
        assert p["documents"]==old["documents"] and p["observations"]==old["observations"]
        candidates=old["observations"]["candidates"]
        assert p["obligations"]==[obligation(c) for c in candidates]
        count+=len(candidates)
    assert count==68


def test_bindings_are_independent_of_static_risk_hint_and_evaluation():
    packets=read(HERE/"inputs.json")
    for p in packets.values():
        for c,o in zip(p["observations"]["candidates"],p["obligations"],strict=True):
            assert obligation({**c,"static_hint":{},"gt":0,"family_verdict":"refuted"})==o
            assert {"action","effect","actor","principal","executor","asset","amount"}<=o.keys()
            if c["kind"]=="delegated_payment":
                assert (o["principal"],o["executor"],o["actor"])==tuple(c["roles"][x]["text"] for x in ("payer","operator","caller"))
            else:
                assert (o["principal"],o["account"],o["unit"])==(c["holder"]["text"],c["ledger"]["slot"],c["amount"]["units"])
    assert len(RULES)==2

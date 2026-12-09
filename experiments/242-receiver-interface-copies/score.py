"""Reconcile the two pilot adjudications with the frozen routing and model receipts."""
import json
from pilot import HERE, inputs, read, sha, stage, taint

def score():
    entries,jobs = inputs()
    roots = read(HERE / "adjudications.json")
    assert set(roots) == set(jobs)
    results = {}
    for gt, (packet, _) in jobs.items():
        entry = entries[gt]
        row = roots[gt]
        receipt = HERE / "receipts" / (entry["taint_sha256"] + "-taint.json")
        assert sha(receipt.read_bytes()) == row["receipt_sha256"]
        journal = read(receipt)
        assert journal["request_sha256"] == entry["taint_sha256"]
        attempt, = journal["attempts"]
        assert attempt["state"] == "received" and attempt["http_status"] == 200
        response = json.loads(attempt["raw_response"])
        assert response["status"] == "completed"
        output, = [c["text"] for item in response["output"] for c in item.get("content",[]) if c["type"]=="output_text"]
        answer = taint.validate_answer(packet,json.loads(output))
        effect = answer["effects"][row["effect_index"]]
        assert effect["effect"] == row["reported_effect"] and effect["verdict"] == row["verdict"]
        assert "confirmed" not in [e["verdict"] for e in answer["effects"]]
        route = None
        if entry["stage"] == "review":
            receipt_path = HERE/"decider"/(packet["id"]+".json")
            assert sha(receipt_path.read_bytes()) == row["decider_receipt_sha256"]
            _,route = stage.inspect_packet(packet,HERE/"decider")
            assert route["request_sha256"] == entry["decider_sha256"] and route["status"] == "answered"
        results[gt] = dict(static_stage=entry["stage"],decider_choice=route["choice"] if route else None,
                           normal_taint=bool(route and route["route"]=="taint"),taint_status=response["status"],
                           target_verdict=effect["verdict"],confirmed_target=False)
    return results

if __name__ == "__main__":
    print(json.dumps(score(),ensure_ascii=False,indent=2))

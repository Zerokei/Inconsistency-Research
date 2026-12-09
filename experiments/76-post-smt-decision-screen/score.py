"""Score the frozen fact questions and project their workload without editing previous runs."""
import argparse
from collections import Counter
import json
from pathlib import Path

import trial

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "71-forwarding-census"
YES, NO, UNKNOWN = trial.CONFIG["choices"]


def load(path):
    return json.loads(path.read_bytes())


def pinned(path, expected):
    raw = path.read_bytes()
    if trial.digest(raw) != expected:
        raise ValueError(f"Evaluation artifact changed: {path.name}")
    return json.loads(raw)


def evaluation_sets(routes):
    parent = load(PARENT / "v5" / "manifest.json")["evaluation_only"]
    oracle = pinned(HERE.parent / "73-smt-path-feasibility" / "oracle.json", parent["completion_oracle_sha256"])
    v4 = pinned(PARENT / "v4" / "evaluation.json", parent["v4_evaluation_sha256"])
    cases = dict(oracle["registered_branches"])
    cases["gt-081-conditional"] = [p["witness_id"] for p in v4["case_081"]["paths"]
                                    if p["branch_review"] == "source_consistent_if_configured"]
    controls = set().union(*oracle["registered_branches"].values(), [r["id"] for r in oracle["compatible_siblings"]])
    tail = pinned(PARENT / "oracle.json", parent["selector_oracle_sha256"])["composite_gt"]["required_call_trace"][-1]
    converter = [r["id"] for r in routes if r["first_site"]["sha"] == tail["source"]["sha256"] and
                 r["first_site"]["line"] == tail["selector_callsite"]]
    if len(controls) != 15 or len(cases) != 6 or sum(map(len, cases.values())) != 7 or len(converter) != 1:
        raise ValueError("Unexpected frozen control sets")
    return cases, controls, converter[0]


def receipt(name, expected):
    path = HERE / "responses" / f"{name}.json"
    if not path.exists():
        return {"state": "missing"}, {}
    out = load(path)
    if out["request_sha256"] != expected:
        raise ValueError(f"Receipt request hash mismatch: {name}")
    if out["state"] != "received":
        return {"state": out["state"]}, {}
    body = out["body"]
    if body["model"] != trial.CONFIG["model"] or len(body["answers"]) != 1:
        raise ValueError(f"Invalid model or answer count: {name}")
    answer = body["answers"][0]
    p = {r["value"]: r["probability"] for r in answer["probabilities"]}
    if (answer["name"] != "caller_gate" or answer["type"] != "choice" or
            set(p) != {YES, NO, UNKNOWN} or len(answer["probabilities"]) != 3 or answer["choice"] not in p or
            any(not 0 <= v <= 1 for v in p.values()) or abs(sum(p.values()) - 1) > 0.04):
        raise ValueError(f"Invalid typed response: {name}")
    usage = body["usage"]
    return {"state": "received", "choice": answer["choice"], "probabilities": p}, {
        "input_tokens": usage["input_tokens"], "output_tokens": usage["output_tokens"],
        "cached_tokens": usage.get("input_tokens_details", {}).get("cached_tokens", 0),
        "cache_write_tokens": usage.get("input_tokens_details", {}).get("cache_write_tokens", 0),
    }


def group_stats(keys, results):
    valid = [results[k] for k in keys if all(v["state"] == "received" for v in results[k]["answers"].values())]
    return {
        "items": len(keys), "two_responses": len(valid),
        "agreement": sum(p["agreement"] for p in valid),
        "correct_both_orders": sum(all(a["choice"] == p["reference"] for a in p["answers"].values()) for p in valid),
        "required_reference": sum(results[k]["reference"] == YES for k in keys),
        "positive_at_threshold": sum(results[k]["model_move"] for k in keys),
        "wrong_positive_at_threshold": sum(results[k]["model_move"] and results[k]["reference"] != YES for k in keys),
    }


def evaluate():
    manifest, bodies = trial.build()
    trial.frozen("manifest.json", trial.encoded(manifest), False)
    trial.frozen("requests.json", trial.encoded(bodies), False)
    inputs = load(HERE / "inputs.json")
    routes = inputs["routes"]
    ref = load(HERE / "reference.json")
    real = {c["packet"] for r in routes for c in r["checks"]}
    control_ids = set(inputs["controls"].values())
    references = {k: ref["real"][k[:12]]["answer"] for k in real}
    for control, key in inputs["controls"].items():
        label = ref["controls"][control]
        if key in references and references[key] != label:
            raise ValueError("Inconsistent labels for identical question")
        references[key] = label
    cases, controls, converter = evaluation_sets(routes)
    usage, status = Counter(), Counter()
    results = {}
    for p in inputs["packets"]:
        key = p["id"]
        answers = {}
        for order in trial.ORDERS:
            name = f"{key[:16]}-{order}"
            answer, cost = receipt(name, manifest["requests"][name])
            answers[order] = answer
            usage.update(cost)
            status[answer["state"]] += 1
        agreement = all(v["state"] == "received" for v in answers.values()) and len({v["choice"] for v in answers.values()}) == 1
        positive = agreement and all(v["choice"] == YES and v["probabilities"][YES] >= trial.CONFIG["threshold"]
                                     for v in answers.values())
        results[key] = {**p, "reference": references[key], "answers": answers, "agreement": agreement,
                        "model_move": positive, "real": key in real}

    all_ids = {r["id"] for r in routes}
    fixed = {r["id"] for r in routes if r["fixed"]}
    flags = {}
    per_path = []
    for i, r in enumerate(routes, 1):
        packets = {c["packet"] for c in r["checks"]}
        moved = {tag: any(results[k][tag] for k in packets) for tag in ("direct", "composed", "model_move")}
        flags[r["id"]] = moved
        per_path.append({"order": i, "id": r["id"], "project": r["project"], "entry": r["entry"],
                         "fixed": r["fixed"], "packets": sorted(packets), **moved})

    def workload(ids):
        return {"paths": len(ids), "entries": len({r["entry"] for r in routes if r["id"] in ids}),
                "known_cases_any": sum(bool(ids.intersection(group)) for group in cases.values()),
                "known_witnesses": sum(len(ids.intersection(group)) for group in cases.values()),
                "case_witnesses": {gt: len(ids.intersection(group)) for gt, group in cases.items()},
                "controls": len(ids & controls), "controls_moved": sorted(controls - ids),
                "terminal_056": converter in ids}

    active = all_ids - fixed
    arms = {"smt": workload(all_ids), "static_prefix": workload(active)}
    queues = {}
    for tag in ("direct", "composed", "model_move"):
        queue = {rid for rid in active if flags[rid][tag]}
        queues[tag] = queue
        arms[tag] = workload(active - queue)
        arms[tag]["secondary_paths"] = len(queue)
        arms[tag]["secondary_entries"] = len({r["entry"] for r in routes if r["id"] in queue})
        arms[tag]["secondary_orders"] = [i for i, r in enumerate(routes, 1) if r["id"] in queue]
    return {
        "experiment": 76, "requests": dict(status), "usage": dict(usage), "threshold": trial.CONFIG["threshold"],
        "local": {"all_distinct": group_stats(set(results), results), "real": group_stats(real, results),
                  "controls": group_stats(control_ids, results), "controls_only": group_stats(control_ids - real, results),
                  "overlap": len(real & control_ids)},
        "eligible": {"paths": sum(bool(r["checks"]) for r in routes),
                     "entries": len({r["entry"] for r in routes if r["checks"]}),
                     "no_packet_post_prefix": sum(not r["fixed"] and not r["checks"] for r in routes)},
        "arms": arms,
        "model_extra_vs_composed": sorted(queues["model_move"] - queues["composed"]),
        "composed_extra_vs_model": sorted(queues["composed"] - queues["model_move"]),
        "paths": per_path, "packets": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    result = evaluate()
    if args.save:
        if set(result["requests"]) != {"received"}:
            raise SystemExit("Use the read-only summary for an incomplete run")
        trial.frozen("results.json", trial.encoded(result), True)
    print(json.dumps({k: v for k, v in result.items() if k not in ("paths", "packets")}, ensure_ascii=False, indent=2))

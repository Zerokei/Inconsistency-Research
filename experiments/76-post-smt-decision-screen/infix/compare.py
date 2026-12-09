"""Compare identical frozen decisions by representation, with and without the probability gate."""
import argparse
from collections import Counter

import run_infix
from run_infix import HERE, trial
import score


def read_answers(plan, key, usage):
    answers = {}
    for order in trial.ORDERS:
        name = f"{key[:16]}-{order}"
        out = score.load(HERE / "responses" / f"{name}.json")
        if out["state"] != "received" or out["request_sha256"] != plan["requests"][name]:
            raise ValueError(f"Incomplete receipt: {name}")
        body = out["body"]
        [answer] = body["answers"]
        probs = {r["value"]: r["probability"] for r in answer["probabilities"]}
        if (body["model"] != plan["model"] or answer["name"] != "caller_gate" or answer["type"] != "choice"
                or set(probs) != set(trial.CONFIG["choices"]) or len(answer["probabilities"]) != 3
                or answer["choice"] not in probs or any(not 0 <= x <= 1 for x in probs.values())
                or abs(sum(probs.values()) - 1) > 0.04):
            raise ValueError(f"Invalid response: {name}")
        usage.update({k: body["usage"][k] for k in ("input_tokens", "output_tokens")})
        details = body["usage"].get("input_tokens_details", {})
        usage.update({k: details.get(k, 0) for k in ("cached_tokens", "cache_write_tokens")})
        answers[order] = {"state": "received", "choice": answer["choice"], "probabilities": probs}
    return answers


def flow(routes, packets, threshold):
    move = {k for k, p in packets.items() if all(a["choice"] == score.YES and a["probabilities"][score.YES] >= threshold
                                                for a in p["answers"].values())}
    secondary = [r for r in routes if not r["fixed"] and move.intersection(r["packets"])]
    moved = {r["id"] for r in secondary}
    primary = [r for r in routes if not r["fixed"] and r["id"] not in moved]
    ids = {r["id"] for r in primary}
    src_routes = score.load(HERE.parent / "inputs.json")["routes"]
    cases, controls, converter = score.evaluation_sets(src_routes)
    return {"primary_paths": len(primary), "primary_entries": len({r["entry"] for r in primary}),
            "secondary_orders": [r["order"] for r in secondary],
            "extra_moved_vs_static": [r["order"] for r in secondary if not r["composed"]],
            "cases_any": sum(bool(ids.intersection(g)) for g in cases.values()),
            "case_witnesses": {k: len(ids.intersection(v)) for k, v in cases.items()},
            "known_witnesses": sum(len(ids.intersection(g)) for g in cases.values()),
            "controls": len(ids & controls), "controls_moved": sorted(controls - ids), "terminal_056": converter in ids}


def compare():
    plan, outbound = run_infix.build()
    run_infix.freeze_or_check("manifest.json", plan, False)
    run_infix.freeze_or_check("requests.json", outbound, False)
    base = score.evaluate()
    trial.frozen("results.json", trial.encoded(base), False)
    real = {k for k, p in base["packets"].items() if p["real"]}
    controls = set(score.load(HERE.parent / "inputs.json")["controls"].values())
    usage = Counter()
    packets = {}
    for k, prior in base["packets"].items():
        answers = read_answers(plan, k, usage)
        packets[k] = {**prior, "answers": answers, "agreement": len({a["choice"] for a in answers.values()}) == 1,
                      "model_move": all(a["choice"] == score.YES and a["probabilities"][score.YES] >= base["threshold"]
                                        for a in answers.values())}
    return {"usage": dict(usage), "local": {name: score.group_stats(keys, packets) for name, keys in
            (("real", real), ("controls", controls), ("controls_only", controls - real), ("all_distinct", set(packets)))},
            "workload": {arm: {policy: flow(base["paths"], items, threshold) for policy, threshold in
                               (("registered_threshold", base["threshold"]), ("both_orders_only", 0))}
                         for arm, items in (("prefix_notation", base["packets"]), ("infix_notation", packets))},
            "packets": packets}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    result = compare()
    run_infix.freeze_or_check("results.json", result, parser.parse_args().save)
    print(trial.json.dumps({k: v for k, v in result.items() if k != "packets"}, ensure_ascii=False, indent=2))

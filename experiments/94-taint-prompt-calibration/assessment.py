"""Evaluate answer-level judgments against the preregistered regression gates."""
from collections import Counter
from pathlib import Path
import argparse
import json

HERE = Path(__file__).resolve().parent
ADDITIONAL_CONTROLS = frozenset("""
0c68244fe0ecc2adc74e 4b4581d15178045841af 554a5b3fdfb0fa857ea4
7864aaae4904017ef6b2 9b2b348a82d98d64e394 c37a0b2ba3bb270df5aa
""".split())


def assess(rows, review, full=False):
    if len(rows) not in ((126,) if full else (10,14,20)):
        raise ValueError("Unexpected number of frozen entries")
    alerts = {k for k,r in rows.items() if r["entry_verdict"] == "confirmed"}
    targets = {k for k in alerts if rows[k]["gt"]}
    if targets != review["strict"].keys():
        raise ValueError("Every alerted target requires an independent root match")
    strict = {k for k in targets if review["strict"][k]["matched"]}
    mechanisms = {int(rows[k]["gt"]) for k in strict}
    statuses = Counter(r["entry_verdict"] for r in rows.values())
    control_alerts = sum(bool(rows[k]["control"]) for k in alerts)
    complete = all(r["complete"] for r in rows.values() if r["gt"] or not full)
    required = {17,43,56,57,66,69,72} if full else {56,57,69}
    passed = (complete and required <= mechanisms and control_alerts == 0
              and review["025_evidence_ceiling"]["correct"])
    if full:
        deferred = sum(not row["complete"] or row["entry_verdict"] in ("unresolved", "incomplete")
                       for row in rows.values())
        passed = passed and 2 * len(strict) >= len(alerts) and deferred <= 34
    elif len(rows) == 14:
        passed = passed and all(r["entry_verdict"] == "refuted" for r in rows.values() if r["control"])
    elif len(rows) == 20:
        assert ADDITIONAL_CONTROLS <= rows.keys() and all(rows[k]["control"] for k in ADDITIONAL_CONTROLS)
        prior = [r for k,r in rows.items() if k not in ADDITIONAL_CONTROLS and r["control"]]
        passed = (passed and all(r["entry_verdict"] == "refuted" for r in prior)
                  and sum(rows[k]["entry_verdict"] == "refuted" for k in ADDITIONAL_CONTROLS) >= 4)
    return dict(passed=passed, strict_mechanisms=sorted(mechanisms), strict_entries=len(strict),
                all_alerts=len(alerts), control_alerts=control_alerts, verdicts=dict(statuses),
                tokens={metric:sum((r["usage"] or {}).get(metric,0) for r in rows.values())
                        for metric in ("input_tokens", "output_tokens")})


def evaluate(directory, phase):
    def read(name):
        return json.loads((directory / name).read_bytes())
    return assess(read(phase+"-scores.json"), read(phase+"-review.json"), full=phase=="full")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("phase", choices=("dev", "full"))
    args = parser.parse_args()
    print(json.dumps(evaluate(HERE/args.version, args.phase), ensure_ascii=False, indent=2))

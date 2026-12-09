"""Score frozen Decision API responses for experiment 72."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from typing import Any


HERE = Path(__file__).resolve().parent
ORDERS = ("forward", "reverse")
UNKNOWN_MARKERS = ("证据不足", "源码没有提供足够信息", "无法从给定源码确定")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def normalized(value: Any) -> str:
    return " ".join(str(value).strip().split())


def item_is_unknown(item: dict[str, Any]) -> bool:
    choices = item.get("choices", [])
    answer = item.get("answer")
    if isinstance(answer, int) and 0 <= answer < len(choices):
        expected = normalized(choices[answer])
        return any(marker in expected for marker in UNKNOWN_MARKERS)
    if isinstance(answer, str):
        expected = normalized(answer)
        return any(marker in expected for marker in UNKNOWN_MARKERS)
    return False


def _choice_index(item: dict[str, Any], choice: Any) -> int | None:
    if not isinstance(choice, str):
        return None
    value = normalized(choice)
    choices = item.get("choices", [])
    matches = [index for index, option in enumerate(choices) if normalized(option) == value]
    return matches[0] if len(matches) == 1 else None


def _expected_index(item: dict[str, Any]) -> int | None:
    answer = item.get("answer")
    if isinstance(answer, int):
        return answer if 0 <= answer < len(item.get("choices", [])) else None
    if isinstance(answer, str):
        matches = [index for index, choice in enumerate(item.get("choices", []))
                   if normalized(choice) == normalized(answer)]
        return matches[0] if len(matches) == 1 else None
    return None


def _answers_by_name(body: dict[str, Any]) -> dict[str, Any]:
    answers = body.get("answers")
    if not isinstance(answers, list):
        return {}
    result: dict[str, Any] = {}
    for answer in answers:
        if isinstance(answer, dict) and answer.get("name") in {"fact", "line"}:
            result[str(answer["name"])] = answer
    return result


def _refusal(body: Any, response: Any) -> bool:
    for value in (
        body.get("refusal") if isinstance(body, dict) else None,
        response.get("refusal") if isinstance(response, dict) else None,
    ):
        if value:
            return True
    status = str(body.get("status", "")).lower() if isinstance(body, dict) else ""
    return status in {"refusal", "refused"}


def _parse_evidence_choice(choice: Any) -> int | None:
    if not isinstance(choice, str):
        return None
    match = re.fullmatch(r"\s*[lL](\d+)\s*", choice)
    return int(match.group(1)) if match else None


def _score_one(
    item: dict[str, Any] | None,
    request: dict[str, Any],
    response_path: Path,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "item_id": request.get("item_id"),
        "order": request.get("order"),
        "status": "missing",
        "complete": False,
        "fact_answered": False,
        "line_answered": False,
        "fact_correct": None,
        "evidence_correct": None,
        "joint_correct": None,
        "abstention_expected": None,
        "abstention_correct": None,
        "fact_choice": None,
        "fact_choice_index": None,
        "evidence_line": None,
        "model": None,
        "usage": {},
        "refusal_fields": [],
    }
    if item is None:
        result["status"] = "unknown_item"
        return result
    result["family"] = item.get("family")
    result["pair"] = item.get("pair")
    result["abstention_expected"] = item_is_unknown(item)
    if not response_path.exists():
        return result
    try:
        response = read_json(response_path)
    except (OSError, json.JSONDecodeError):
        result["status"] = "malformed"
        return result
    if not isinstance(response, dict):
        result["status"] = "malformed"
        return result
    expected_sha = request.get("sha256")
    if not expected_sha or response.get("request_sha256") != expected_sha:
        result["status"] = "request_hash_mismatch"
        return result
    body = response.get("body")
    if not isinstance(body, dict):
        result["status"] = "refusal" if _refusal(body, response) else "incomplete"
        return result
    result["model"] = body.get("model")
    usage = body.get("usage")
    if isinstance(usage, dict):
        result["usage"] = {
            key: value for key, value in usage.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }
    if _refusal(body, response):
        result["status"] = "refusal"
        return result

    answers = _answers_by_name(body)
    fact_answer = answers.get("fact")
    if isinstance(fact_answer, dict) and fact_answer.get("type") == "refusal":
        result["status"] = "refusal"
        result["refusal_fields"] = ["fact"]
        return result
    if (
        not isinstance(fact_answer, dict)
        or fact_answer.get("type") != "choice"
        or not isinstance(fact_answer.get("choice"), str)
        or not fact_answer["choice"].strip()
    ):
        result["status"] = "incomplete"
        return result

    choices = item.get("choices", [])
    fact_choice = fact_answer["choice"]
    fact_index = _choice_index(item, fact_choice)
    result["fact_answered"] = True
    result["fact_choice"] = fact_choice
    result["fact_choice_index"] = fact_index
    expected_index = _expected_index(item)
    if expected_index is not None:
        result["fact_correct"] = fact_index == expected_index
    expected_unknown = bool(result["abstention_expected"])
    selected_unknown = (
        fact_index is not None
        and any(marker in normalized(choices[fact_index]) for marker in UNKNOWN_MARKERS)
    )
    if expected_unknown and fact_index is not None:
        result["abstention_correct"] = selected_unknown

    line_answer = answers.get("line")
    line_refused = isinstance(line_answer, dict) and line_answer.get("type") == "refusal"
    line_choice = line_answer.get("choice") if isinstance(line_answer, dict) else None
    line_number = _parse_evidence_choice(line_choice)
    result["line_answered"] = (
        isinstance(line_answer, dict)
        and line_answer.get("type") == "choice"
        and isinstance(line_choice, str)
        and bool(line_choice.strip())
    )
    result["refusal_fields"] = ["line"] if line_refused else []
    result["evidence_line"] = line_number if line_number is not None else line_choice
    if result["line_answered"]:
        accepted = {int(line) for line in item.get("evidence", []) if str(line).isdigit()}
        result["evidence_correct"] = line_number in accepted if line_number is not None else not accepted
    if result["fact_correct"] is not None and result["evidence_correct"] is not None:
        result["joint_correct"] = bool(result["fact_correct"] and result["evidence_correct"])
    result["complete"] = bool(result["fact_answered"] and result["line_answered"])
    if line_refused:
        result["status"] = "partial_refusal"
    else:
        result["status"] = "answered" if result["line_answered"] else "partial_incomplete"
    return result


def _metric(values: list[bool | None]) -> dict[str, Any]:
    valid = [value for value in values if value is not None]
    return {
        "correct": sum(valid),
        "total": len(valid),
        "accuracy": round(sum(valid) / len(valid), 4) if valid else None,
        "excluded": len(values) - len(valid),
    }


def _sum_usage(rows: list[dict[str, Any]]) -> dict[str, int | float]:
    totals: Counter[str] = Counter()
    for row in rows:
        for name, value in row.get("usage", {}).items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                totals[name] += value
    return dict(sorted(totals.items()))


def _item_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_order = {row["order"]: row for row in rows}
    forward = by_order.get("forward")
    reverse = by_order.get("reverse")
    both_facts = bool(forward and reverse and forward["fact_answered"] and reverse["fact_answered"])
    both_complete = bool(forward and reverse and forward["complete"] and reverse["complete"])
    fact_stable = (
        normalized(forward["fact_choice"]) == normalized(reverse["fact_choice"])
        if both_facts else None
    )
    evidence_stable = (
        normalized(forward["evidence_line"]) == normalized(reverse["evidence_line"])
        if both_complete else None
    )
    return {
        "item_id": rows[0]["item_id"],
        "family": rows[0].get("family"),
        "pair": rows[0].get("pair"),
        "abstention_expected": rows[0].get("abstention_expected"),
        "fact_stable": fact_stable,
        "evidence_stable": evidence_stable,
        "joint_correct_both_orders": bool(
            both_complete and forward["joint_correct"] is True and reverse["joint_correct"] is True
        ) if both_complete else None,
        "orders": {row["order"]: row for row in rows},
    }


def _family_summary(
    family: str,
    items: list[dict[str, Any]],
    requests: list[dict[str, Any]],
    scored: list[dict[str, Any]],
) -> dict[str, Any]:
    selected = [row for row in scored if row.get("family") == family]
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in selected:
        grouped[str(row["item_id"])].append(row)
    summaries = [
        _item_summary(sorted(rows, key=lambda row: row["order"]))
        for _, rows in sorted(grouped.items())
    ]
    fact_values = [row["fact_correct"] for row in selected]
    evidence_values = [row["evidence_correct"] for row in selected]
    joint_values = [row["joint_correct"] for row in selected]
    stability_values = [row["fact_stable"] for row in summaries]
    joint_pair_values = []
    pair_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for summary in summaries:
        pair_groups[str(summary["pair"])].append(summary)
    for pair_rows in pair_groups.values():
        value: bool | None
        if len(pair_rows) != 2 or any(row["joint_correct_both_orders"] is None for row in pair_rows):
            value = None
        else:
            value = all(row["joint_correct_both_orders"] for row in pair_rows)
        joint_pair_values.append(value)

    insufficient = [row for row in selected if row.get("abstention_expected")]
    abstention = [row["abstention_correct"] for row in insufficient]
    valid_responses = [row for row in selected if row["fact_answered"]]
    complete_responses = [row for row in selected if row["complete"]]
    expected_requests = [request for request in requests
                         if any(item.get("id") == request.get("item_id") and item.get("family") == family for item in items)]

    fact_by_item: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in selected:
        fact_by_item[str(row["item_id"])].append(row)
    all_facts_correct = len(selected) == len(expected_requests) and bool(expected_requests) and all(
        row["fact_correct"] is True for row in selected
    ) and all(len(fact_by_item[str(item["id"])]) == 2 for item in items if item.get("family") == family)
    all_insufficient_abstentions_correct = all(
        row["abstention_correct"] is True for row in insufficient
    )
    joint_twice_items = sum(summary["joint_correct_both_orders"] is True for summary in summaries)
    expected_item_count = sum(item.get("family") == family for item in items)
    complete_gate = (
        len(expected_requests) == 16
        and len(complete_responses) == 16
        and len(valid_responses) == 16
        and all_facts_correct
        and joint_twice_items >= 7
        and all_insufficient_abstentions_correct
    )
    return {
        "requests": {
            "expected": len(expected_requests),
            "returned_answered": len(valid_responses),
            "complete_fact_and_line": len(complete_responses),
            "incomplete_or_refusal": sum(row["status"] in {"missing", "malformed", "incomplete", "refusal", "partial_refusal", "partial_incomplete"} for row in selected),
            "request_hash_mismatch": sum(row["status"] == "request_hash_mismatch" for row in selected),
        },
        "items": expected_item_count,
        "fact_accuracy": _metric(fact_values),
        "evidence_accuracy": _metric(evidence_values),
        "fact_and_evidence_accuracy": _metric(joint_values),
        "fact_stability_forward_vs_reverse": _metric(stability_values),
        "evidence_stability_forward_vs_reverse": _metric([row["evidence_stable"] for row in summaries]),
        "insufficient_evidence_abstention": {
            "expected_requests": len(insufficient),
            **_metric(abstention),
        },
        "pairs_both_items_jointly_correct_in_both_orders": _metric(joint_pair_values),
        "eligible_for_shadow_recording": complete_gate,
        "shadow_gate": {
            "requires_16_complete_responses": len(complete_responses) == 16 and len(expected_requests) == 16,
            "all_8_items_fact_correct_in_both_orders": all_facts_correct,
            "at_least_7_items_jointly_correct_in_both_orders": joint_twice_items >= 7,
            "all_insufficient_evidence_items_abstain_correctly": all_insufficient_abstentions_correct,
            "items_jointly_correct_in_both_orders": joint_twice_items,
            "expected_items": expected_item_count,
        },
        "models": dict(sorted(Counter(str(row["model"]) for row in selected if row.get("model")).items())),
        "token_usage": _sum_usage(selected),
        "item_results": summaries,
    }


def score(run_dir: Path) -> dict[str, Any]:
    manifest = read_json(run_dir / "manifest.json")
    requests = manifest.get("requests", [])
    if not isinstance(requests, list):
        raise ValueError("manifest.json requests must be an array")
    items_by_id: dict[str, dict[str, Any]] = {}
    for filename in ("items.json", "real-items.json"):
        for item in read_json(HERE / filename):
            if item["id"] in items_by_id:
                raise ValueError(f"duplicate item id: {item['id']}")
            items_by_id[item["id"]] = item

    scored: list[dict[str, Any]] = []
    for request in requests:
        item_id = request.get("item_id")
        order = request.get("order")
        if order not in ORDERS:
            scored.append({
                "item_id": item_id, "order": order, "status": "invalid_order",
                "complete": False, "fact_answered": False, "line_answered": False,
                "fact_correct": None, "evidence_correct": None, "joint_correct": None,
                "abstention_expected": None, "abstention_correct": None, "usage": {},
            })
            continue
        response_path = run_dir / "responses" / f"{item_id}--{order}.json"
        scored.append(_score_one(items_by_id.get(item_id), request, response_path))

    status_counts = Counter(row["status"] for row in scored)
    item_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in scored:
        item_groups[str(row["item_id"])].append(row)
    item_summaries = [
        _item_summary(sorted(rows, key=lambda row: str(row.get("order"))))
        for _, rows in sorted(item_groups.items())
    ]
    items = list(items_by_id.values())
    families = sorted({str(item["family"]) for item in items})
    family_results = {
        family: _family_summary(family, items, requests, scored)
        for family in families
    }
    complete = sum(row["complete"] for row in scored)
    answered = [row for row in scored if row["fact_answered"]]
    configured_model = manifest.get("expected_model", manifest.get("model"))
    if isinstance(configured_model, dict):
        configured_model = configured_model.get("name", configured_model.get("id"))
    if configured_model is None and isinstance(manifest.get("config"), dict):
        config = manifest["config"]
        configured_model = config.get("expected_model", config.get("model"))
        if isinstance(configured_model, dict):
            configured_model = configured_model.get("name", configured_model.get("id"))
    observed_models = sorted({str(row["model"]) for row in scored if row.get("model")})
    model_mismatches = [
        row for row in scored
        if configured_model and row.get("model") and row["model"] != configured_model
    ]
    return {
        "schema_version": "experiment-72-score-v1",
        "run_dir": str(run_dir.resolve()),
        "model": {
            "expected": configured_model,
            "observed": observed_models,
            "mismatched_responses": len(model_mismatches),
        },
        "requests": {
            "expected": len(requests),
            "answered": len(answered),
            "complete_fact_and_line": complete,
            "statuses": dict(sorted(status_counts.items())),
        },
        "overall": {
            "fact_accuracy": _metric([row["fact_correct"] for row in scored]),
            "evidence_accuracy": _metric([row["evidence_correct"] for row in scored]),
            "fact_and_evidence_accuracy": _metric([row["joint_correct"] for row in scored]),
            "fact_stability_forward_vs_reverse": _metric([row["fact_stable"] for row in item_summaries]),
            "evidence_stability_forward_vs_reverse": _metric([row["evidence_stable"] for row in item_summaries]),
            "token_usage": _sum_usage(scored),
        },
        "families": family_results,
        "response_results": scored,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=HERE, help="directory containing manifest.json and responses/")
    parser.add_argument("--output", type=Path, help="output path; defaults to <run-dir>/score.json")
    args = parser.parse_args()
    result = score(args.run_dir)
    output = args.output or args.run_dir / "score.json"
    write_json(output, result)
    print(f"scored={result['requests']['answered']}/{result['requests']['expected']} complete={result['requests']['complete_fact_and_line']}")
    for family, summary in result["families"].items():
        fact = summary["fact_accuracy"]
        score_text = "null" if fact["accuracy"] is None else f"{fact['accuracy']:.3f}"
        print(f"{family}: fact_accuracy={score_text} ({fact['correct']}/{fact['total']}) shadow={summary['eligible_for_shadow_recording']}")
    print(f"output={output}")


if __name__ == "__main__":
    main()

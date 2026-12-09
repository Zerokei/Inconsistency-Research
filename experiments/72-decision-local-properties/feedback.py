"""Record Decision answers against a single, locally anchored static fact.

This module is a pure postprocessor. It never changes a task, candidate set,
or static-analysis result. A confirmed record means the answer matches the
provided local source anchor, not that any authorization policy is satisfied.
"""

from __future__ import annotations

import re
from typing import Any


_EXPECTED_MODEL = "gpt-6-luna"
_ANSWER_NAMES = {"fact", "line"}
_LOCAL_LINE = re.compile(r"^L([1-9][0-9]*)$")
_UNKNOWN_LABELS = (
    "证据不足",
    "无法确定",
    "unknown",
    "insufficient evidence",
    "evidence insufficient",
    "cannot determine",
)


def _text(value: Any) -> str:
    return value.strip().casefold() if isinstance(value, str) else ""


def _record(task: dict[str, Any], status: str, reason: str, **fields: Any) -> dict[str, Any]:
    record = {
        "schema_version": "decision-local-property-feedback-v1",
        "fact_id": task.get("fact_id"),
        "family": task.get("family"),
        "property": task.get("property"),
        "branch": task.get("branch"),
        "status": status,
        "reason": reason,
        "authority": "none",
        "selected_choice": None,
        "local_line": None,
        "absolute_line": None,
        "source_text": None,
        "model": None,
    }
    record.update(fields)
    return record


def _validate_task(task: dict[str, Any]) -> tuple[list[str], list[str], dict[str, list[int]], int, str | None]:
    source = task.get("source")
    choices = task.get("choices")
    anchors = task.get("anchors")
    start_line = task.get("start_line")
    if not isinstance(source, list) or not source or not all(isinstance(line, str) for line in source):
        return [], [], {}, 0, "invalid_source_slice"
    if not isinstance(start_line, int) or isinstance(start_line, bool) or start_line < 1:
        return [], [], {}, 0, "invalid_source_start_line"
    if not isinstance(choices, list) or len(choices) < 2 or not all(isinstance(choice, str) and choice.strip() for choice in choices):
        return [], [], {}, 0, "invalid_choices"
    if len({_text(choice) for choice in choices}) != len(choices):
        return [], [], {}, 0, "duplicate_choices"
    if not isinstance(anchors, dict):
        return [], [], {}, 0, "invalid_anchors"

    normalized_anchors: dict[str, list[int]] = {}
    for choice, lines in anchors.items():
        if not isinstance(choice, str) or choice not in choices or not isinstance(lines, list):
            return [], [], {}, 0, "invalid_anchor_entry"
        if any(not isinstance(line, int) or isinstance(line, bool) or not 1 <= line <= len(source) for line in lines):
            return [], [], {}, 0, "anchor_outside_source_slice"
        normalized_anchors[choice] = sorted(set(lines))

    unknown = [choice for choice in choices if any(label in _text(choice) for label in _UNKNOWN_LABELS)]
    if len(unknown) != 1:
        return [], [], {}, 0, "expected_one_unknown_choice"
    return source, choices, normalized_anchors, start_line, None


def _answers(response: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], str | None]:
    if response.get("model") != _EXPECTED_MODEL:
        return {}, "unexpected_model"
    answers = response.get("answers")
    if not isinstance(answers, list):
        return {}, "missing_answers"

    named: dict[str, dict[str, Any]] = {}
    for answer in answers:
        if not isinstance(answer, dict):
            return {}, "malformed_answer"
        name = answer.get("name")
        answer_type = answer.get("type")
        if answer_type == "refusal":
            return {}, "model_refusal"
        if name not in _ANSWER_NAMES or name in named or answer_type != "choice":
            return {}, "malformed_answer"
        if not isinstance(answer.get("choice"), str):
            return {}, "malformed_answer"
        named[name] = answer

    if "fact" not in named:
        return {}, "missing_fact_answer"
    return named, None


def _parse_local_line(value: str) -> int | None:
    match = _LOCAL_LINE.fullmatch(value.strip())
    return int(match.group(1)) if match else None


def apply_feedback(task: dict[str, Any], response: dict[str, Any] | None, enabled_families: set[str]) -> dict[str, Any]:
    """Return an evidence-bound record without mutating static-analysis data.

    `response` is an OpenAI Decisions API response body. Line answers use the
    task-local form ``L1``. The source hash/request identity remains the
    runner's responsibility.
    """
    if not isinstance(task, dict):
        return _record({}, "degraded", "invalid_task")
    source, choices, anchors, start_line, task_error = _validate_task(task)
    if task_error:
        return _record(task, "degraded", task_error)
    family = task.get("family")
    if not isinstance(family, str) or not family:
        return _record(task, "degraded", "invalid_family")
    if family not in enabled_families:
        return _record(task, "disabled", "family_not_enabled")
    if response is None:
        return _record(task, "degraded", "service_unavailable")
    if not isinstance(response, dict):
        return _record(task, "degraded", "malformed_response")

    named, response_error = _answers(response)
    if response_error:
        return _record(task, "degraded", response_error, model=response.get("model"))

    selected = named["fact"]["choice"]
    if selected not in choices:
        return _record(task, "degraded", "choice_outside_candidates", model=response["model"], selected_choice=selected)

    unknown = next(choice for choice in choices if any(label in _text(choice) for label in _UNKNOWN_LABELS))
    line_answer = named.get("line")
    if selected == unknown:
        if line_answer is not None:
            line_number = _parse_local_line(line_answer["choice"])
            if line_number is not None and not 1 <= line_number <= len(source):
                return _record(task, "degraded", "line_outside_source_slice", model=response["model"], selected_choice=selected)
            if line_number is None and _text(line_answer["choice"]) not in {"", "无", "无可引行", "unknown", "证据不足", "无法确定"}:
                return _record(task, "degraded", "malformed_line_answer", model=response["model"], selected_choice=selected)
            if line_number is not None:
                return _record(
                    task, "uncertain", "model_could_not_determine_fact", model=response["model"],
                    selected_choice=selected, local_line=line_number,
                    absolute_line=start_line + line_number - 1, source_text=source[line_number - 1],
                )
        return _record(task, "uncertain", "model_could_not_determine_fact", model=response["model"], selected_choice=selected)

    if line_answer is None:
        return _record(task, "degraded", "missing_line_answer", model=response["model"], selected_choice=selected)
    line_number = _parse_local_line(line_answer["choice"])
    if line_number is None:
        return _record(task, "degraded", "malformed_line_answer", model=response["model"], selected_choice=selected)
    if not 1 <= line_number <= len(source):
        return _record(task, "degraded", "line_outside_source_slice", model=response["model"], selected_choice=selected)

    row = {
        "model": response["model"],
        "selected_choice": selected,
        "local_line": line_number,
        "absolute_line": start_line + line_number - 1,
        "source_text": source[line_number - 1],
    }
    allowed_lines = anchors.get(selected, [])
    if not allowed_lines:
        return _record(task, "uncertain", "no_static_anchor_observation_only", **row)
    if line_number not in allowed_lines:
        return _record(task, "degraded", "line_not_anchored_to_selected_choice", **row)

    return _record(task, "confirmed", "choice_and_source_anchor_match", authority="local_fact_record_only", **row)


def reconcile_feedback(forward_observation: dict[str, Any], reverse_observation: dict[str, Any]) -> dict[str, Any]:
    """Detect disagreement among records for the same local fact and branch.

    The result preserves every input record. It is informational and does not
    choose a value or update a static-analysis fact.
    """
    rows = [forward_observation, reverse_observation]
    keys = {(row.get("fact_id"), row.get("family"), row.get("property"), row.get("branch")) for row in rows}
    if len(keys) != 1:
        return {"status": "degraded", "reason": "incompatible_fact_keys", "records": rows}
    confirmed = [
        row for row in rows
        if row.get("status") == "confirmed" and row.get("selected_choice") is not None
    ]
    if len(confirmed) == 2 and confirmed[0]["selected_choice"] != confirmed[1]["selected_choice"]:
        return {"status": "conflict", "reason": "confirmed_answers_disagree", "records": rows}
    if len(confirmed) == 2:
        return {"status": "confirmed", "reason": "confirmed_answers_agree", "records": rows}
    if any(row.get("status") == "degraded" for row in rows):
        return {"status": "degraded", "reason": "one_or_more_observations_degraded", "records": rows}
    return {"status": "uncertain", "reason": "both_confirmations_required", "records": rows}

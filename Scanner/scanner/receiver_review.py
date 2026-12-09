TEXT_FIELDS = ("effect", "obligation", "authorized_sources", "current_checks", "entry_difference",
               "repair_and_legal_paths", "conditions_or_gaps")
VERDICTS = ("confirmed", "excluded", "unresolved")
FIELDS = {name: {"type": "string"} for name in TEXT_FIELDS}
FIELDS.update(verdict={"type": "string", "enum": list(VERDICTS)},
              evidence_ids={"type": "array", "items": {"type": "string"}})


def validate_answer(task, answer):
    if not isinstance(answer, dict) or set(answer) != {"task_id", "effects"} or answer["task_id"] != task["id"]:
        raise ValueError("Response does not match this task")
    effects = answer["effects"]
    if not isinstance(effects, list) or not effects:
        raise ValueError("Expected at least one effect decision")
    available = {e["id"] for e in task["evidence"]}
    entry = set((task["entry"] or {}).get("evidenceIds", []))
    sites = {ref for edge in task["edges"] for ref in (edge["site"] or {}).get("evidenceIds", [])}
    seen = set()
    for item in effects:
        if not isinstance(item, dict) or set(item) != set(FIELDS) or item["verdict"] not in VERDICTS:
            raise ValueError("Invalid effect decision")
        if any(not isinstance(item[k], str) or not item[k].strip() for k in TEXT_FIELDS):
            raise ValueError("Missing reasoning field")
        refs = item["evidence_ids"]
        if not isinstance(refs, list) or any(not isinstance(x, str) for x in refs):
            raise ValueError("Invalid evidence reference")
        cited = set(refs)
        if cited - available or len(cited) != len(refs):
            raise ValueError("Unknown or duplicate evidence reference")
        if item["verdict"] != "unresolved" and not cited:
            raise ValueError("Decision needs source evidence")
        if item["verdict"] == "confirmed" and (not cited & entry or not cited & sites):
            raise ValueError("Confirmation needs both receiver and production-call evidence")
        key = item["effect"].strip()
        if key in seen:
            raise ValueError("Duplicate effect")
        seen.add(key)
    return answer



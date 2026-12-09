"""Diagnostic only: accept a delimited list of exact packet evidence IDs in a string."""
from copy import deepcopy
import re
from obligations import api, decide, validate


def read_with_lists(packet, body, directory):
    result = decide(packet, body, directory, False)
    if result["status"] != "invalid_answer" or result["error"] != "Invalid upstream duty or source":
        return result
    answer = api.read(directory/"receipts"/(api.sha(body)+"-taint.json"))["answer"]
    checked = deepcopy(answer)
    sources = {e["id"] for e in packet["evidence"]}
    expanded = []
    for row in checked["upstream_obligations"]:
        raw = row.get("evidence_id")
        if not isinstance(raw, str):
            return result
        ids = [x.strip() for x in re.split(r"[,，、;；+]", raw)]
        if any(x not in sources for x in ids) or len(set(ids)) != len(ids):
            return result
        expanded.append(ids)
        row["evidence_id"] = ids[0]
    try:
        validate(packet, checked)
    except (ValueError, KeyError, TypeError):
        return result
    return dict(status="completed", request_sha256=api.sha(body), answer=answer,
                exact_source_lists=expanded)

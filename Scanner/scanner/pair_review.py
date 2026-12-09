"""Request and receipt rules for the two authorization-comparison detectors."""

import json
import math


def taint_body(config, task):
    format_spec = config["text"]["format"]
    return {
        "model": config["model"],
        "instructions": config["instructions"],
        "input": json.dumps(task, ensure_ascii=False),
        "reasoning": config["reasoning"],
        "tools": config["tools"],
        "store": config["store"],
        "max_output_tokens": config["max_output_tokens"],
        "text": {"format": {key: format_spec[key] for key in ("type", "name", "strict", "schema")}},
    }


def receiver_evidence_gap(item):
    """Explain a Task Builder gap before either model sees this candidate."""
    task = item.get("task") or {}
    coverage = task.get("coverage")
    if not isinstance(coverage, dict):
        return "缺少证据包覆盖记录，请重新组包"
    gaps = []
    for field, label in (("edges", "生产调用边"), ("ancestors", "上游调用"), ("dependencies", "依赖")):
        counts = coverage.get(field)
        if not isinstance(counts, dict) or any(type(counts.get(k)) is not int or counts[k] < 0 for k in ("included", "total")):
            gaps.append(f"缺少有效的{label}计数")
        elif counts["total"] != counts["included"]:
            gaps.append(f"{label}收录 {counts.get('included')}/{counts.get('total')}")
    locations = coverage.get("locations")
    if not isinstance(locations, dict):
        return "缺少源码位置覆盖记录，请重新组包"
    for field, label in (("partial", "片段截断"), ("omitted", "片段遗漏"), ("unavailable", "源码位置不可用")):
        count = locations.get(field)
        if type(count) is not int or count < 0:
            gaps.append(f"缺少有效的{label}计数")
        elif count:
            gaps.append(f"{label} {count} 处")
    if coverage.get("truncated") is not False or coverage.get("incomplete") is not False:
        if not gaps:
            gaps.append("证据包缺少完整、未截断的标记")
    if not task.get("entry") or not task.get("edges") or any(not e.get("site") for e in task["edges"]):
        gaps.append("缺少接收入口或生产调用位置")
    if not gaps:
        decision = item.get("decision") or {}
        evidence = task.get("evidence") or []
        spans = [{k: part.get(k) for k in ("path", "startLine", "endLine", "source")} for part in evidence]
        if not spans or decision.get("source_fragments") != spans or any(not p["source"] for p in spans):
            gaps.append("分流输入缺少证据包中的源码片段，请重新组包")
        calls = decision.get("production_calls") or []
        if len(calls) != len(task["edges"]) or any(not c.get("site") for c in calls):
            gaps.append("分流输入缺少生产调用位置")
    if locations.get("partial") or locations.get("omitted"):
        # Each source reference in the packet also carries its own coverage.
        refs = [task.get("entry"), task.get("receiverDeclaration"), *task.get("edges", []), *task.get("dependencies", [])]
        while refs:
            ref = refs.pop()
            if isinstance(ref, list):
                refs.extend(ref)
            elif isinstance(ref, dict):
                if ref.get("coverage") in ("partial", "omitted") and ref.get("path"):
                    path = item.get("source_aliases", {}).get(ref["path"], ref["path"])
                    gaps.append(f"例如 {path} L{ref.get('startLine')}–{ref.get('endLine')}")
                    break
                refs.extend(ref.values())
    return "，".join(gaps)


def defers_receiver(choice, task, response):
    """Apply the original post-Decider gate for frozen runs only."""
    usage = response["usage"]
    if any(type(usage[key]) not in (int, float) or not math.isfinite(usage[key]) or usage[key] < 0
           for key in ("input_tokens", "output_tokens", "cost")):
        raise ValueError("分流用量记录无效")
    coverage = task["coverage"]
    return (choice in {"compliant", "out_of_scope"} and coverage.get("incomplete") is False
            and coverage.get("truncated") is False)


def pair_verdict(task, answer):
    positions = {(doc["unit"], int(line.split(" ", 1)[0]))
                 for doc in task["documents"] for line in doc["lines"]}
    for axis, unresolved in (("implementation", "unknown"), ("reportability", "insufficient")):
        judgment = answer[axis]
        decided = judgment["status"] != unresolved
        if not judgment["reason"].strip() or (not decided and not judgment["missing"].strip()):
            raise ValueError("终审缺少判断理由或证据缺口")
        citations = judgment["evidence"]
        if any((ref["unit"], ref["line"]) not in positions for ref in citations):
            raise ValueError("函数对证据引用无效")
        if decided and not citations:
            raise ValueError("缺少源码引用")
        if axis == "implementation" and decided and not {"A", "B"} <= {ref["side"] for ref in citations}:
            raise ValueError("缺少一侧函数的引用")
    if not answer["severity"]["reason"].strip():
        raise ValueError("终审缺少影响判断理由")
    return answer["reportability"]["status"]

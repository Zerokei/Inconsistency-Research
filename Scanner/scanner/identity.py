def group_parameters(rows):
    groups = {}
    for row in rows.values():
        key = (row["file"], row["address"])
        effects = groups.setdefault(key, {})
        site = effects.setdefault(row["effect_line"], {})
        kind = row["use"]["kind"]
        detail = site.setdefault(kind, {"lines": set(), "operands": set()})
        use = row["use"]
        if "argument_index_zero_based" in use:
            detail["operands"].add((use["operation"], use["argument_index_zero_based"]))
        for witness in row["evidence"]:
            if "trace" in witness:
                detail["lines"].update(step[1] for step in witness["trace"])
            else:
                detail["lines"].add(witness["query_line"])
    parameters = []
    for (file, address), effects in sorted(groups.items()):
        sites, sequence = [], []
        for line, kinds in sorted(effects.items()):
            observations = []
            for kind, detail in sorted(kinds.items()):
                lines = sorted(detail["lines"])
                if kind == "sequence":
                    sequence.append({"earlier_lines": lines, "later_line": line})
                    continue
                observation = {"kind": kind, "evidence_lines": lines}
                if detail["operands"]:
                    observation["operands"] = [
                        {"operation": op, "explicit_argument_index": index}
                        for op, index in sorted(detail["operands"])]
                observations.append(observation)
            if observations:
                sites.append({"line": line, "observations": observations})
        parameters.append({"id": f"p{len(parameters)+1}", "file": file, "address": address,
                           "sites": sites, "sequence_context": sequence})
    if not parameters:
        raise ValueError("Empty entry")
    return parameters



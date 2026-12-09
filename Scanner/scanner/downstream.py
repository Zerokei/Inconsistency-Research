"""Attach site-specific source evidence before either review request is hashed."""
from collections import defaultdict


def attach_downstream(item, sources):
    evidence = item.get("downstream")
    if not evidence:
        return
    task = item["task"]
    additions = item.pop("downstream_documents")
    by_hash = defaultdict(list)
    for path, source in sources.items():
        by_hash[source["sha256"][:10]].append(path)
    documents = {}
    for doc in task["documents"]:
        paths = by_hash[doc["file"]]
        if len(paths) != 1:
            raise ValueError("入口证据包的源码指纹无法唯一定位")
        documents[paths[0]] = {int(s.split(" ", 1)[0]): s.split(" ", 1)[1] for s in doc["lines"]}
    for doc in additions:
        path = doc["path"]
        if sources[path]["sha256"] != doc["sha256"]:
            raise ValueError("下游源码与输入指纹不一致")
        lines = documents.setdefault(path, {})
        for value in doc["lines"]:
            number, text = value.split(" ", 1)
            number = int(number)
            # Older context builders format whitespace differently. Keep the original
            # rendering on overlap; both excerpts are from this exact source hash.
            lines.setdefault(number, text)
    # A1/C1 verdict schemas cite bare integers. Give each displayed line a unique
    # number and keep the inverse map to the original source, including blank lines.
    document_map, offsets, rendered = [], {}, []
    offset = 0
    for path, lines in documents.items():
        source = sources[path]
        file = source["sha256"][:10]
        if file in offsets:
            raise ValueError("下游文档的显示指纹重复")
        offsets[file] = offset
        end = offset + source["text"].count("\n") + 1
        document_map.append(dict(path=path, file=file, first_line=offset+1, last_line=end))
        rendered.append(dict(file=file, lines=[f"{offset+n} {lines[n]}" for n in sorted(lines)]))
        offset = end
    obs = task["observations"]
    def shown(ref):
        file, number, *tail = ref
        return [file, number+offsets[file], *tail]
    task["observations"] = {**obs, "entry":shown(obs["entry"]), "related_lines":[shown(r) for r in obs["related_lines"]]}
    item["document_line_map"] = document_map
    task.update(documents=rendered, downstream=evidence, document_line_map=document_map)
    if "decision" in item:
        item["decision"].update(downstream=evidence, downstream_documents=[
            {"file":d["sha256"][:10], "path":d["path"], "lines":d["lines"]} for d in additions])


def missing_downstream(item):
    packet = item.get("downstream", {})
    if packet.get("complete", True):
        return []
    gaps = []
    for site in packet["sites"]:
        receiver = site.get("receiver", {})
        field = receiver.get("field", receiver)
        parts = [field.get("contract"), field.get("member")]
        if receiver.get("kind") == "getter":
            parts.append(receiver["member"])
        name = ".".join(p for p in parts if p)
        for result in site["outcomes"]:
            if result["status"] in {"resolved","conditional","caller_selected"}:
                continue
            detail = result.get("reason") or name
            gaps.append(f"{site['source']}:{site['line']} {site.get('member','')} {result['status']}"
                        + (f" ({detail})" if detail else ""))
    return list(dict.fromkeys(gaps))

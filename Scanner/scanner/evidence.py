"""Translate frozen response formats into references to the supplied local files."""
from collections import defaultdict
from . import identity_review


class SourceIndex:
    def __init__(self, sources):
        self.files = {}
        self.prefixes = defaultdict(list)
        for source in sources:
            path, sha = source["path"], source["sha256"]
            self.files[path] = (sha, source["text"].count("\n") + 1)
            for length in (10, 12, len(sha)):
                self.prefixes[sha[:length]].append(path)

    def locations(self, name, start, end, aliases):
        path = aliases.get(name, name)
        paths = [path] if path in self.files else self.prefixes.get(path, [])
        return [{"path": p, "sha256": self.files[p][0], "start_line": start, "end_line": end}
                for p in sorted(paths) if type(start) is int and type(end) is int and 1 <= start <= end <= self.files[p][1]]


def citations(key, item, sources):
    answer = item.get("answer")
    if not answer or item["status"] == "review_failed":
        return []
    task = item["task"]
    aliases = item.get("source_aliases", {})
    results = []

    def add(subject, ref, spans):
        found = {}
        unmapped = False
        for name, start, end in spans:
            locations = sources.locations(name, start, end, aliases)
            unmapped |= not locations
            for loc in locations:
                found[(loc["path"], loc["start_line"], loc["end_line"])] = loc
        resolution = ("unmapped" if not found else "partial" if unmapped else
                      "resolved" if len(found) == 1 else "ambiguous")
        results.append({"subject": subject, "reference": ref, "resolution": resolution,
                        "locations": [found[k] for k in sorted(found)]})

    if "source_lines" in answer:
        numbered = defaultdict(set)
        for doc in task["documents"]:
            for line in doc["lines"]:
                numbered[int(line.split(" ", 1)[0])].add(doc["file"])
        for number in dict.fromkeys(answer["source_lines"]):
            if item.get("document_line_map"):
                spans = [(r["path"], number-r["first_line"]+1, number-r["first_line"]+1)
                         for r in item["document_line_map"] if r["first_line"] <= number <= r["last_line"]]
            else:
                spans = [(name, number, number) for name in numbered[number]]
            add("entry", number, spans)
    elif key == "A3":
        for axis in ("implementation", "reportability"):
            for ref in answer[axis]["evidence"]:
                add(axis, ref, [(ref["unit"], ref["line"], ref["line"])])
    elif key == "C2":
        valid = identity_review.summarize(task, answer["decisions"])["parameters"]
        for decision in valid.values():
            for ref in decision["source_refs"]:
                add(decision["id"], ref, [(ref["file"], ref["line"], ref["line"])])
    elif key in {"A2", "D1"}:
        if key == "A2":
            index = {p["id"]: [(p["path"], p["startLine"], p["endLine"])] for p in task["evidence"]}
            claims = [(e["effect"], e["evidence_ids"]) for e in answer["effects"]]
        else:
            index = {p["id"]: [(p["file"], *p["lines"])] for p in task["source"]}
            claims = [("entry", answer["evidence_ids"])]
        for subject, refs in claims:
            for ref in dict.fromkeys(refs):
                add(subject, ref, index.get(ref, ()))
    return results

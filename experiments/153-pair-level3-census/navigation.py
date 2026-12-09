"""Index function names for retrospective review of registered A sites only."""
import bisect
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / "experiments/144-paired-function-authorization-scope"
REG = ROOT / "experiments/148-receiver-origin-authority/registry-236.json.gz"
EXTRA = "vader-h14/AC-BURNSYNTH-OUTPUT-ASSET-01"


def read(path):
    return json.loads(path.read_text())


def previous():
    return {r["id"]: r for p in sorted(OLD.glob("batch-*.json")) for r in read(p)}


@dataclass
class Function:
    name: str
    path: str
    start: int
    end: int
    words: set


MASK = re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""", re.S)
HEAD = re.compile(r"\b(?:function|modifier)\s+([\w$]+)\s*\([^;{}]*?\)[^;{}]*?\{")
WORD = re.compile(r"[a-zA-Z_$][\w$]*")
STOP = set("function modifier external public payable pure view internal private memory calldata storage returns return override virtual if else require revert emit for while address uint uint256 bool bytes uint8 bytes32 msg sender this true false new length amount addressFrom value calldata modifier onlyOwner SafeMath".split())


@lru_cache(maxsize=None)
def functions(path, sha, omit):
    buf = (ROOT / path).read_bytes()
    assert hashlib.sha256(buf).hexdigest() == sha, path
    src = MASK.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), buf.decode())
    breaks = [m.start() for m in re.finditer("\n", src)]
    stack, ends = [], {}
    for m in re.finditer(r"[{}]", src):
        if m[0] == "{":
            stack.append(m.start())
        elif stack:
            ends[stack.pop()] = m.end()
    result = []
    for m in HEAD.finditer(src):
        end = ends.get(m.end() - 1)
        start = bisect.bisect_left(breaks, m.start()) + 1
        if (end is None or any(i <= start <= j for i, j in omit)
                or re.match(r"^(?:test|mock|prove)(?:[A-Z_]|$)", m[1])):
            continue
        words = set(WORD.findall(src[m.end():end])) - STOP
        result.append(Function(m[1], path, start, bisect.bisect_left(breaks, end) + 1, words))
    return result


def suggestions():
    reg = json.loads(gzip.decompress(REG.read_bytes()))
    casefiles = {c["case_id"]: c["source_files"] for c in reg["cases"] if c["status"] == "classified"}
    counts = read(ROOT / "misc/planning/detector-gt-coverage-r235.json")
    caseids = {r["mechanism_id"]: sorted({x.split("/")[0] for x in r["findings"]}) for r in counts["mechanisms"]}
    targets = previous()
    caseids[EXTRA] = ["vader-h14"]
    targets[EXTRA] = {"target": "Pools.burnSynth", "anchors": ["datasets/test_cases/vader-h14/buggy/Pools.sol:722"]}
    result = []
    for key, case_list in caseids.items():
        row = targets[key]
        group = []
        for case in case_list:
            funcs = []
            for file in casefiles[case]:
                if {"test", "tests", "mocks", "poc"} & set(Path(file["path"]).parts):
                    continue
                omit = tuple((s["start_line"], s["end_line"]) for s in (file.get("target_scope") or {}).get("dependency_only_sections", []))
                funcs.extend(functions(file["path"], file["sha256"], omit))
            anchors = [(p, int(l)) for p, l in (a.rsplit(":", 1) for a in row["anchors"])]
            names = set(WORD.findall(row["target"]))
            focus = [f for f in funcs if f.name in names and any(p == f.path and f.start <= l <= f.end for p,l in anchors)]
            if not focus:
                focus = [f for f in funcs if f.name in names]
            if not focus:
                focus = [f for f in funcs if any(f.path == p and f.start <= l <= f.end for p,l in anchors[:1])]
            freq = Counter(w for f in funcs for w in f.words)
            weights = {w: math.log1p(len(funcs)/n) for w,n in freq.items()}
            for a in focus:
                ranks = []
                for b in funcs:
                    if b is a:
                        continue
                    shared = a.words & b.words
                    if not shared:
                        continue
                    score = sum(sorted(weights[w] for w in shared)) / math.sqrt(max(1,len(a.words))*max(1,len(b.words)))
                    ranks.append((-score, b.path, b.start, b.name))
                group.append({"a": f"{a.path}:{a.start}", "name": a.name,
                              "lookups": [[name, f"{p}:{n}"] for _,p,n,name in sorted(ranks)[:8]]})
        result.append({"id": key, "queries": group})
    return result


if __name__ == "__main__":
    data = suggestions()
    if len(sys.argv) == 2:
        with Path(sys.argv[1]).open("x") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
    else:
        print("indexed", len(data), "mechanisms;", sum(bool(r["queries"]) for r in data), "with automatic target locations")

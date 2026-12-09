"""Prepare the closed 220 queue for the frozen experiment 86 reviewer."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREVIOUS = HERE.parent / "86-full-detector-e2e"
QUEUE = HERE.parent / "220-direct-debit"
TRANSPORT = HERE.parent / "82-external-identity-taint/run.py"
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from source_target_scope import require_scope_coverage


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def read(file):
    return json.loads(file.read_bytes())


def bind(flag, reason):
    if not flag:
        raise ValueError(reason)


# Same comment masker, byte-derived file identity and two reference expansions as 86.
LEX = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""")


def document(raw, source_hash, functions, anchors):
    lines = LEX.sub(lambda m: re.sub(r"[^\n]", " ", m[0]) if m[0].startswith("/") else m[0],
                    raw.decode()).splitlines()
    selected = {f["id"] for n in anchors for f in functions if f["line"] <= n <= f["end"]}
    frontier = set(selected)
    for _ in range(2):
        frontier = {i for f in functions if f["id"] in frontier for i in f["refs"]} - selected
        selected.update(frontier)
    keep = set(anchors)
    keep.update(i for i, line in enumerate(lines, 1) if re.match(r"\s*pragma\s+solidity", line))
    for f in functions:
        if f["id"] in selected:
            keep.update(range(f["line"], f["end"] + 1))
            keep.add(f["header"])
    return dict(file=source_hash[:10], lines=[f"{i} {lines[i-1].strip()}" for i in sorted(keep) if lines[i-1].strip()])


def files():
    m = read(QUEUE / "manifest.json")
    reg = gzip.decompress((QUEUE / m["registry"]).read_bytes())
    bind(digest(reg) == m["registry_sha256"], "registry bytes")
    cases = {c["case_id"]: c for c in json.loads(reg)["cases"]}
    catalog = read(PREVIOUS / "static.json")["catalog"]
    question_file = HERE.parent / "84-family-taint-replay/questions.json"
    question = read(question_file)["debit"]
    prompt = (PREVIOUS / "prompt.txt").read_bytes()
    model = read(PREVIOUS / "manifest.json")
    bind(digest(prompt) == model["prompt_sha256"], "original prompt")
    queues = read(QUEUE / "candidates.json")
    bind(len(queues) == len(m["samples"]), "sample count")
    tasks, inventory = {}, []
    for s, q in zip(m["samples"], queues, strict=True):
        h = s["sha256"]
        raw = (ROOT / s["source"]).read_bytes()
        entry = q["entry"]
        bind(h == digest(raw) == entry["source"]["source_sha256"] and entry["host"] == s["host"] and
             entry["signature"] == s["signature"], "entry identity")
        registered, = (r for r in cases[s["case_id"]]["source_files"] if r["path"] == s["source"])
        bind(registered["sha256"] == h and registered.get("target_scope") == s["target_scope"], "registered scope")
        scope = require_scope_coverage(raw, s["target_scope"]) or {}
        for section in scope.get("dependency_only_sections", []):
            bind(s["host"] not in section["contracts"] and (section["end_line"] < entry["source"]["start_line"]
                 or section["start_line"] > entry["source"]["end_line"]), "dependency-only target")
        ident = dict(case_id=s["case_id"], source=s["source"], sha256=h, host=s["host"], signature=s["signature"])
        row = dict(**ident, candidate_count=len(q["candidates"]), self_debit_count=len(q["self_debits"]), task=None)
        inventory.append(row)
        if not q["candidates"]:
            continue
        line = entry["source"]["start_line"]
        related = sorted({c["source"]["start_line"] for c in q["candidates"]})
        bind(all(c["kind"] == "direct_debit" and c["source"]["source_sha256"] == h for c in q["candidates"]),
             "candidate scope")
        packet = dict(question=question, observations=dict(entry=[h[:10], line, s["signature"]],
                      related_lines=[[h[:10], n] for n in related], candidates=q["candidates"]),
                      documents=[document(raw, h, catalog[h]["functions"], [line, *related])])
        key = digest(encode(packet))[:20]
        bind(key not in tasks, "duplicate task")
        tasks[key] = packet
        row["task"] = key
    bind(len(tasks) == 15 and sum(r["candidate_count"] for r in inventory) == 40, "frozen queue counts")
    tasks = encode(dict(sorted(tasks.items())))
    inputs = [QUEUE / "candidates.json", QUEUE / "manifest.json", PREVIOUS / "static.json", PREVIOUS / "build.py",
              PREVIOUS / "prompt.txt", question_file, TRANSPORT, Path(__file__), HERE / "run.py"]
    manifest = dict(experiment=221, registry_version=m["registry_version"], registry_sha256=m["registry_sha256"],
                    inputs_sha256={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
                    question="实验 220 的冻结扣款候选经 86 的原版 Taint，命中多少既有 GT、误报多少合法动作？",
                    selection="220 全部 40 项候选按入口合并，零候选跳过；只传原题、静态候选及带行号的源码。",
                    evaluation="6 个参考机制按任一对应入口命中同一主体与根因计一次；另列 7 个入口及 10 个指定合法动作。待核与失败单列。相邻业务边界额外列出。",
                    budget="每个非空入口一个新请求，零工具，无语义重试；允许确定未进入模型的传输失败按原版恢复一次。",
                    max_turns=len(inventory) - sum(r["task"] is None for r in inventory),
                    **{k: model[k] for k in ("model", "effort", "max_output_tokens", "prompt_sha256")},
                    tasks_sha256=digest(tasks), inventory_sha256=digest(encode(inventory)))
    return {"manifest.json": encode(manifest), "inventory.json": encode(inventory), "inputs.json": tasks, "prompt.txt": prompt}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--freeze", action="store_true")
    args = cli.parse_args()
    for name, raw in files().items():
        path = HERE / name
        if args.freeze and not path.exists():
            with path.open("xb") as out:
                out.write(raw)
        bind(path.read_bytes() == raw, name)
    print("Verified 40 effects, 15 new requests, 3 empty entries.")

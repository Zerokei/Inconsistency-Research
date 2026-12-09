"""Freeze and replay only the predeclared, historical paired judgments."""
import argparse
import importlib.util
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from design import CASES, ORACLE, PAIRS

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
HISTORY = EXP / "94-taint-prompt-calibration"
sys.path.insert(0, str(EXP / "90-entry-parameter-taint"))
from entry_review import request, send_once, summarize
from builder import digest, freeze


def read(path):
    return json.loads(path.read_bytes())


def uncomment(src):
    # Preserve quoted Solidity strings and original line coordinates.
    return re.sub(r'''(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|//[^\n]*|/\*[\s\S]*?\*/''',
                  lambda m: "\n" * m[0].count("\n") if m[0].startswith("/") else m[0], src)


def body_at(lines, start):
    text = "\n".join(lines[start-1:])
    begin = text.index("{")
    depth = 0
    for i, c in enumerate(text[begin:], begin):
        depth += (c == "{") - (c == "}")
        if not depth:
            return re.sub(r"\s+", "", text[begin:i+1])
    raise ValueError("incomplete function")


def load_renderer(arm):
    spec = importlib.util.spec_from_file_location(arm, HISTORY / arm / "render.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.render


def prepare():
    for path, sha in read(HERE / "arms.json")["versions"].items():
        assert digest((HERE / path).read_bytes()) == sha, path
    src = read(HERE / "sources.json")
    for project, info in src.items():
        for path, ref in info["files"].items():
            assert digest((HERE / "sources" / project / Path(path).name).read_bytes()) == ref["sha256"]
    old = read(HISTORY / "v28/full-scores.json")
    old_packets = read(EXP / "86-full-detector-e2e/inputs.json")
    projects = sorted({r["project"] for r in old.values()})
    assert all(k not in " ".join(projects).lower() for k in
               ["aave","ethernaut","hybra","balancer","vulnerable defi"])
    file_ids = {d["file"] for key in old for d in old_packets[key]["documents"]}
    old_files = read(EXP / "86-full-detector-e2e/manifest.json")["source_hashes"]
    old_code = []
    for sha, rel in old_files.items():
        if sha[:10] in file_ids:
            code = (EXP.parent / rel).read_bytes()
            assert digest(code) == sha
            old_code.append(re.sub(r"\s+", "", uncomment(code.decode())))
    assert len(old_code) == len(file_ids)
    settings = read(HISTORY / "v26/manifest.json")
    question, = {old_packets[k]["question"] for k in old}
    tasks, requests, schedule = {}, {}, {}
    for key, c in CASES.items():
        file = HERE / "sources" / c["project"] / (c["filename"] + ".sol")
        fid = digest(file.read_bytes())[:10]
        lines = uncomment(file.read_text()).splitlines()
        assert fid not in file_ids and not any(body_at(lines,c["line"]) in s for s in old_code), key
        visible = {n for lo, hi in c["spans"] for n in range(lo,hi+1) if lines[n-1].strip()}
        seq = [{"earlier_lines":[66],"later_line":81}] if key == "B1" else []
        group = dict(id="p1", file=fid, address=c["address"], sites=c["sites"], sequence_context=seq)
        mentioned = {n for s in group["sites"] for o in s["observations"] for n in [s["line"],*o["evidence_lines"]]}
        assert mentioned <= visible and c["line"] in visible
        task = dict(question=question,entry=[fid,c["line"],c["function"]],parameters=[group],
                    documents=[dict(file=fid,lines=[f"{n} {lines[n-1].strip()}" for n in sorted(visible)])])
        tasks[key] = task
        raw = {}
        for arm in ("v26","v28"):
            template = (HISTORY / arm / "prompt.txt").read_text()
            payload = request(settings,load_renderer(arm)(template,task),task)
            raw[arm] = json.dumps(payload,ensure_ascii=False).encode()
        assert json.loads(raw["v26"])["input"] == json.loads(raw["v28"])["input"]
        schedule[key] = {}
        for arm in ("v26","v28","repeat26"):
            if arm=="repeat26" and raw["v26"] == raw["v28"]:
                continue
            body = raw["v26" if arm=="repeat26" else arm]
            job = digest(body + (b"repeat" if arm=="repeat26" else b""))[:20]
            requests[job] = body
            schedule[key][arm] = job
    truth = freeze(HERE/"oracle.json",dict(cases=ORACLE,pairs=PAIRS))
    packets = freeze(HERE/"tasks.json",tasks)
    pins = {p:digest((HERE/p).read_bytes()) for p in
            ("arms.json","sources.json","protocol.md","design.py","paired.py")}
    freeze(HERE/"manifest.json",dict(experiment=95,reference_registry=207,protocol_hashes=pins,
           source_registry="external pinned Git commits in sources.json",oracle_sha256=truth,
           tasks_sha256=packets,model=settings["model"],effort=settings["effort"],max_output_tokens=settings["max_output_tokens"],
           calibration_projects=projects,calibration_entries=len(old),calibration_source_files=len(file_ids),
           overlap_test="project identity, file SHA, exact normalized executable entry body",
           schedule=schedule,request_hashes={j:digest(b) for j,b in sorted(requests.items())},budget=len(requests)))
    return requests,schedule,tasks


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["freeze","run","read"])
    args=parser.parse_args()
    requests,schedule,tasks=prepare()
    print("entries",len(tasks),"distinct jobs",len(requests),flush=True)
    files = HERE/"receipts"
    if args.action=="run":
        files.mkdir(exist_ok=True)
        def run(job):
            path = files/(job+".json")
            if not path.exists():
                send_once(path,requests[job])
            rec=read(path)
            assert rec["request_sha256"] == digest(requests[job])
            print(job,rec["status"],flush=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(run,sorted(requests)))
    if args.action=="read":
        rows={}
        for key,arms in schedule.items():
            rows[key]={}
            for arm,j in arms.items():
                rec=read(files/(j+".json"))
                assert rec["request_sha256"]==digest(requests[j])
                response=rec.get("response",{})
                parts=[p["text"] for m in response.get("output",[]) for p in m.get("content",[]) if p["type"]=="output_text"]
                decisions=json.loads(parts[0])["decisions"] if rec["status"]=="completed" and len(parts)==1 else []
                rows[key][arm]=dict(service=rec["status"],**summarize(tasks[key],decisions))
        freeze(HERE/"answers.json",rows)

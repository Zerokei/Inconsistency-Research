"""Build or replay the three grouped holder-policy packets; only 'send' uses the network."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ROOT = EXP.parent
DETECTOR = EXP / "237-holder-policy-pairs"
BASE = EXP / "228-pair-reportability"
sys.path.insert(0,str(EXP / "_shared"))
from src.detection.taint_budget import MAX_OUTPUT_TOKENS, check_request, prepare_request

old = runpy.run_path(str(BASE / "review.py"))
engine = old["previous"].baseline_evaluator
engine.HERE = HERE
transport = old["transport"]
read = transport.read


def digest(data):
    return sha256(data).hexdigest()


def frozen(path, data, create):
    if create and not path.exists():
        with path.open("xb") as stream:
            stream.write(data)
    if path.read_bytes() != data:
        raise ValueError(f"Frozen bytes differ: {path}")


def formatted(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2)+"\n").encode()


def dependency_sha():
    files = [HERE/"task_builder.cjs", HERE/"run.py", HERE/"protocol.md", BASE/"review.py",
             BASE/"manifest.json", DETECTOR/"manifest.json", DETECTOR/"results/candidates.json",
             EXP/"_shared/src/detection/taint_budget.py", EXP/"214-pair-split-evaluation/evaluate.py",
             EXP/"199-taint-retry/retry.py", Path(transport.__file__),
             EXP/"116-cross-contract-source-authorization/source-ast.cjs",
             EXP/"146-chiral-path-retrieval/graph.cjs", EXP/"73-smt-path-feasibility/ast.cjs"]
    return {str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in files}


def build(create=False):
    parent = read(DETECTOR / "manifest.json")
    baseline = read(BASE / "manifest.json")
    prompt = (BASE / "prompt.txt").read_bytes()
    schema = old["SCHEMA"]
    assert digest(prompt) == baseline["prompt_sha256"]
    assert digest(transport.encode(schema)) == baseline["schema_sha256"]
    regfile = EXP/"236-holder-policy-a/registry.json.gz"
    registry = gzip.decompress(regfile.read_bytes())
    assert digest(registry) == parent["registry_sha256"]
    cases = {c["case_id"]: c for c in json.loads(registry)["cases"]}
    candidates = read(DETECTOR / "results/candidates.json")
    reqdir = HERE / "requests"
    if create:
        reqdir.mkdir(exist_ok=True)
    jobs, ids = [], []
    for sample in parent["samples"]:
        case = sample["case"]
        units = []
        known = {u["path"]:u for u in cases[case]["source_files"]}
        for spec in sample["units"]:
            assert known[spec["origin"]]["sha256"] == spec["sha256"]
            assert known[spec["origin"]].get("target_scope") == spec["target_scope"]
            raw = (ROOT/spec["origin"]).read_bytes()
            assert digest(raw) == spec["sha256"]
            units.append({**{k:spec[k] for k in ("path","unit","target_scope")}, "text":raw.decode()})
        roots = candidates[case]["holder_policy"]
        packets = json.loads(subprocess.check_output(["node",str(HERE/"task_builder.cjs")],
                             input=json.dumps(dict(units=units,groups=roots)).encode()))
        tasks = [task for group in roots for task in group["tasks"]]
        texts = {u["path"]:u["text"].splitlines() for u in units}
        for task, packet in zip(tasks,packets,strict=True):
            assert packet["entry"]["method"] == task["a"]
            assert {r["entry"]["method"] for r in packet["traces"]["B"]} == {r["signature"] for r in task["references"]}
            for doc in packet["documents"]:
                numbers = []
                for line in doc["lines"]:
                    num, text = line.split(" ",1)
                    assert texts[doc["unit"]][int(num)-1] == text
                    numbers.append(int(num))
                assert numbers == sorted(set(numbers))
            body = prepare_request(transport.encode(transport.payload(packet,prompt.decode(),baseline,schema)))
            index = len(jobs)+1
            frozen(reqdir/f"{index:02}.json",body,create)
            jobs.append((index,packet,body))
            ids.append(dict(id=index,case=case,entry=task["a"],primary=packet["reference"]["method"],
                            reference_count=len(task["references"]),lines=sum(len(d["lines"]) for d in packet["documents"]),
                            request_sha256=digest(body)))
    assert len(jobs) == len({r["request_sha256"] for r in ids}) == 3
    manifest = dict(experiment=239, question="按持有人策略合并后，228 的提示是否报告两案的登记根因？",
        registry_version=parent["registry_version"], registry_sha256=digest(registry),
        registry_snapshot=str(regfile.relative_to(ROOT)), samples=parent["samples"],prompt="../228-pair-reportability/prompt.txt",
        prompt_sha256=digest(prompt), schema_sha256=baseline["schema_sha256"], model=baseline["model"],effort=baseline["effort"],
        max_output_tokens=MAX_OUTPUT_TOKENS, selection="All holder-policy obligations in the two frozen 237 development inputs.",
        budget="Three distinct requests, one POST per entry, no semantic retries; store=false, tools disabled.",
        scoring="228 reportability=report; inspect reasons for the specified holder-policy mechanism. Score entries and unique roots separately.",
        dependencies=dependency_sha(),jobs=ids)
    frozen(HERE/"manifest.json",formatted(manifest),create)
    return manifest,jobs


def send(job):
    index,_,raw = job
    expect = read(HERE/"manifest.json")["jobs"][index-1]["request_sha256"]
    check_request(raw,expect)
    engine.send(job)


def results(jobs):
    rows = []
    for i,packet,body in jobs:
        path = HERE/"receipts"/f"{i:02}.json"
        row = dict(id=i,entry=packet["entry"]["method"],status="pending")
        if path.is_file():
            receipt = read(path)
            assert receipt["pair"] == i and receipt["request_sha256"] == digest(body) and len(receipt["attempts"]) == 1
            attempt, = receipt["attempts"]
            row["status"] = attempt["state"]
            if attempt["state"] == "received":
                raw = json.loads(attempt["raw_response"])
                row.update(status=raw["status"], response_id=raw["id"],model=raw["model"],usage=raw.get("usage"))
                if raw["status"] == "incomplete":
                    row["incomplete_reason"] = (raw.get("incomplete_details") or {}).get("reason")
                elif raw["status"] == "completed":
                    try:
                        row.update(old["classify"](packet,transport.unpack(raw)))
                    except (KeyError,ValueError,TypeError) as exc:
                        row.update(status="invalid_answer",error=str(exc))
        rows.append(row)
    response_ids = [r["response_id"] for r in rows if r.get("response_id")]
    assert len(response_ids) == len(set(response_ids))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["freeze","verify-inputs","send","status","capture","verify"])
    action = parser.parse_args().action
    manifest,jobs = build(action=="freeze")
    if action in {"freeze","verify-inputs"}:
        print(json.dumps(manifest["jobs"],ensure_ascii=False))
    else:
        if action == "send":
            with ThreadPoolExecutor(max_workers=3) as pool:
                for future in as_completed([pool.submit(send,job) for job in jobs]):
                    future.result()
        rows = results(jobs)
        print([(r["id"],r["status"],r.get("reportability"),r.get("severity")) for r in rows])
        if action in {"capture","verify"}:
            assert all(r["status"] not in {"pending","dispatching"} for r in rows)
            frozen(HERE/"results.json",formatted(rows),action=="capture")

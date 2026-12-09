"""Replay only the budget-truncated archived reviews, preserving the wire input."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BASE = EXP / "234-economic-taint-regression"
sys.path[:0] = [str(BASE), str(EXP / "_shared")]
import regression
from src.detection import taint_budget
sys.path.insert(0, str(EXP / "211-substep-decider-e2e"))
from taint import body as original_body

read, digest, encode, bind, freeze = regression.read, regression.digest, regression.encode, regression.bind, regression.freeze


def prepare(create=False):
    parent, packets, _ = regression.prepare()
    cap = taint_budget.MAX_OUTPUT_TOKENS if create else read(HERE/"manifest.json")["max_output_tokens"]
    scores = read(BASE / "results.json")
    prompt = (BASE / "prompt.txt").read_text()
    inventory = {r["task"]: r for r in read(BASE / "inventory.json")}
    selected, wires = {}, {}
    for task, packet in packets.items():
        path = BASE / "receipts" / (task + ".json")
        old = read(path)
        response = old["response"]
        if old["status"] != "incomplete" or (response.get("incomplete_details") or {}).get("reason") != "max_output_tokens":
            continue
        wire = original_body(packet, prompt, parent, parent["max_output_tokens"])
        bind(old["request_sha256"] == digest(wire), "original request")
        bind(response["status"] == "incomplete" and response["max_output_tokens"] == parent["max_output_tokens"], "original budget")
        new = taint_budget.prepare_request(wire) if create else original_body(packet, prompt, parent, cap)
        bind(json.loads(new) == dict(json.loads(wire), max_output_tokens=cap), "budget-only change")
        detail = inventory[task]
        selected[task] = dict(host=detail["host"], entry=detail["entry"], source=detail["source"],
                              source_sha256=detail["sha256"], old_request_sha256=digest(wire),
                              old_receipt_sha256=digest(path.read_bytes()), request_sha256=digest(new))
        wires[task] = new
    bind(len(wires) == 3 and set(wires) == {r["task"] for r in scores["primary"] if r["state"] == "incomplete"}, "selection")
    manifest = dict(experiment=238, parent=BASE.name, parent_manifest_sha256=digest((BASE/"manifest.json").read_bytes()),
                    parent_results_sha256=digest((BASE/"results.json").read_bytes()),
                    question="Can the common output budget recover the three truncated economic Taint reviews?",
                    selection="All 234 receipts with incomplete_details.reason=max_output_tokens.",
                    evaluation="Valid in-packet citations and registration-specific root alignment for the target; check both legal controls for false alarms. Report the 234+238 projection separately.",
                    budget="One new tool-free model turn per selected wire request; no semantic retries.",
                    max_turns=len(wires), max_output_tokens=cap, previous_cap=parent["max_output_tokens"],
                    **{k:parent[k] for k in ("registry","registry_version","registry_sha256","model","effort","store","tools","prompt_sha256")},
                    requests=selected)
    if create:
        freeze(HERE / "manifest.json", encode(manifest))
    bind(read(HERE / "manifest.json") == manifest, "frozen manifest")
    return manifest, wires, packets


def run(job):
    task, wire = job
    command = [sys.executable, str(Path(taint_budget.__file__)), "submit", "--sha256", digest(wire),
               "--journal", str(HERE / "receipts")]
    completed = subprocess.run(command, input=wire, check=False)
    return task, completed.returncode


def inspect(wires, packets):
    results = {}
    for task, wire in wires.items():
        sha = digest(wire)
        path = HERE / "receipts" / (sha + "-taint.json")
        journal = read(path)
        bind(journal["request_sha256"] == sha, "receipt identity")
        turn, = [a for a in journal["attempts"] if a["state"] == "received"]
        response = json.loads(turn["raw_response"])
        request = json.loads(wire)
        for k in ("model", "max_output_tokens", "tools", "store", "instructions"):
            bind(response[k] == request[k], "response settings " + k)
        bind(response["reasoning"]["effort"] == request["reasoning"]["effort"], "reasoning effort")
        status = response["status"]
        answer = None
        if status == "completed":
            finals = [c["text"] for x in response["output"] for c in x.get("content", []) if c["type"] == "output_text"]
            answer = json.loads(finals[0]) if len(finals) == 1 else {}
            lines = {int(s.split()[0]) for d in packets[task]["documents"] for s in d["lines"]}
            cited = answer.get("source_lines",[])
            expected = json.loads(wire)["text"]["format"]["schema"]["properties"]
            valid = (set(expected) == set(answer) and answer.get("verdict") in expected["verdict"]["enum"]
                     and all(isinstance(answer.get(k),str) for k in expected if k != "source_lines")
                     and isinstance(cited,list) and all(type(n) is int for n in cited)
                     and 2 <= len(set(cited)) <= 5 and set(cited) <= lines)
            status = "valid" if valid else "invalid_answer"
        results[task] = dict(status=status, receipt_sha256=digest(path.read_bytes()), request_sha256=sha,
                             reason=response.get("incomplete_details"), usage=response["usage"], answer=answer)
    return results


def score(receipts):
    from collections import Counter, defaultdict

    parent = read(BASE / "results.json")
    notes = read(HERE / "adjudications.json")
    bind(set(notes) == set(receipts), "adjudication coverage")
    controls = Counter()
    roots = defaultdict(lambda: defaultdict(list))
    alarms = Counter()
    for row in parent["primary"]:
        task = row["task"]
        outcome = row["verdict"] or row["state"]
        classification = row["classification"]
        if task in notes:
            note = notes[task]
            answer = receipts[task]["answer"]
            bind(receipts[task]["status"] == "valid" and answer["verdict"] == note["verdict"], "adjudicated verdict")
            bind(note["gt"] == row["gt"] and note["rationale"], "judgment scope")
            bind(digest((EXP.parent / note["reference"]).read_bytes()) == note["reference_sha256"], "evaluation source")
            outcome = answer["verdict"]
            classification = note["classification"]
            bind((outcome == "confirmed") == (classification in {"TP","FP","Other_TP","pending"}), "alarm classification")
        if row["kind"] == "gt":
            roots[row["family"]][row["gt"]].append(classification == "TP")
        if row["kind"] == "control":
            controls[outcome] += 1
        if classification:
            alarms[classification] += 1
    projection = {family: {"hits": sorted(gt for gt, entries in group.items() if all(entries)), "targets": len(group)}
                  for family, group in roots.items()}
    return dict(receipts=receipts, judgments=notes, projection=projection,
                projected_primary_alarm_entries=dict(alarms), projected_control_outcomes=dict(controls))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["freeze", "check", "run", "inspect", "score", "verify"])
    mode = cli.parse_args().mode
    manifest, wires, packets = prepare(mode == "freeze")
    if mode == "run":
        for task, wire in wires.items():
            taint_budget.check_request(wire, manifest["requests"][task]["request_sha256"])
        with ThreadPoolExecutor(max_workers=3) as pool:
            statuses = dict(pool.map(run, wires.items()))
        print(statuses)
        sys.exit(int(any(statuses.values())))
    if mode in ("inspect","score","verify"):
        receipts = inspect(wires,packets)
        if mode == "inspect":
            print(encode(receipts).decode())
        else:
            results = score(receipts)
            if mode == "score":
                freeze(HERE/"results.json",encode(results))
            bind(read(HERE/"results.json") == results, "saved outcomes")
            print(encode(results["projection"]).decode())

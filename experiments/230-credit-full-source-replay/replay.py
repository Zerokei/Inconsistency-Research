"""Replay one archived entry, changing only its numbered source documents."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
PARENT = EXP / "227-credit-obligation-taint"
sys.path.insert(0, str(PARENT))
from batch import ROOT, bind, digest, encode, freeze, load, read

BASE_TASK = "ddbe5a5b9d7392b70295"
MODEL_FIELDS = ("model", "effort", "max_output_tokens")


def artifacts():
    parent = read(PARENT / "manifest.json")
    for name, field in (("inputs.json","tasks_sha256"), ("prompt.txt","prompt_sha256"),
                        ("question.txt","question_sha256"), ("inventory.json","inventory_sha256")):
        bind(digest((PARENT / name).read_bytes()) == parent[field], name)
    old = read(PARENT / "inputs.json")[BASE_TASK]
    bind(digest(encode(old))[:20] == BASE_TASK, "parent task identity")
    row, = (r for r in read(PARENT / "inventory.json") if r["task"] == BASE_TASK)
    source = (ROOT / row["source"]).read_bytes()
    bind(digest(source) == row["sha256"] == parent["source_hashes"][row["source"]], "source identity")
    lines = source.decode().splitlines()
    unit = row["sha256"][:12]
    fragments = []
    for doc in old["documents"]:
        numbers = []
        bind(doc["file"] == unit, "mixed source files")
        for text in doc["lines"]:
            pos, code = text.split(" ", 1)
            numbers.append(int(pos))
            bind(code.strip() in lines[int(pos)-1], "original source excerpt missing")
        fragments.append({k:v for k,v in doc.items() if k not in ("file","lines")} |
                         {"start_line":min(numbers), "end_line":max(numbers)})
    new = {**old, "documents":[dict(file=unit, fragments=fragments,
                                    lines=[f"{i} {line}" for i,line in enumerate(lines, 1)])]}
    bind([k for k in old if old[k] != new[k]] == ["documents"], "unpaired inputs")
    bind([s.split(" ",1)[1] for s in new["documents"][0]["lines"]] == lines, "source coverage")
    key = digest(encode(new))[:20]
    inputs, inventory = encode({key:new}), encode([{**row, "task":key, "baseline_task":BASE_TASK}])
    manifest = dict(experiment=230, parent=227, baseline_task=BASE_TASK,
                    registry_version=parent["registry_version"],registry_sha256=parent["registry_sha256"],
                    selection="One archived development entry, #65, matched to 227 by source hash and declaration.",
                    question="Can full-file source turn the archived #65 abstention into a same-root confirmation?",
                    treatment="Replace documents by the complete registered file with original line numbers and original fragment locators.",
                    evaluation="Verify request identity, valid in-packet evidence and the registered root of unrestricted repeatable initial allocation. Record other roots, abstentions and failures separately.",
                    budget="One new tool-free turn without semantic retries. Baseline is the original 227 receipt.",
                    max_turns=1, tools=[], store=False, source=row["source"], source_sha256=row["sha256"],
                    baseline_visible_lines=len({int(s.split()[0]) for d in old["documents"] for s in d["lines"] if len(s.split())>1}),
                    full_lines=len(lines),full_nonempty_lines=sum(bool(s.strip()) for s in lines),
                    parent_receipt_sha256=digest((PARENT/"receipts"/f"{BASE_TASK}.json").read_bytes()),
                    **{k:parent[k] for k in (*MODEL_FIELDS,"prompt_sha256","question_sha256","rules_sha256")},
                    inventory_sha256=digest(inventory), tasks_sha256=digest(inputs))
    return {"manifest.json":encode(manifest), "inventory.json":inventory, "inputs.json":inputs,
            "prompt.txt":(PARENT/"prompt.txt").read_bytes()}


def verify_inputs(create=False):
    for name,data in artifacts().items():
        if create:
            freeze(HERE/name,data)
        else:
            bind((HERE/name).read_bytes()==data,name)


def inspect():
    parser = load(EXP/"221-debit-taint/score.py","verified_taint_receipt")
    pair = {}
    for label, directory in (("excerpt",PARENT),("full_source",HERE)):
        inputs = read(directory/"inputs.json")
        task = BASE_TASK if directory==PARENT else next(iter(inputs))
        parser.HERE = directory
        state, answer, outside = parser.receipt(task,inputs[task],read(directory/"manifest.json"))
        bind(not outside, "out-of-packet citations")
        pair[label] = dict(task=task, state=state, answer=answer)
    bind(pair["excerpt"]["state"]=="unresolved","baseline verdict differs")
    return pair


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("operation",choices=["freeze","run","inspect","verify"])
    mode=cli.parse_args().operation
    verify_inputs(mode=="freeze")
    if mode=="run":
        runner=load(EXP/"223-order-ir-shared-taint/run.py","frozen_transport")
        runner.HERE=HERE
        runner.run(HERE,1)
    if mode in ("inspect","verify"):
        pair=inspect()
        if mode=="verify":
            result=read(HERE/"result.json")
            bind(result["reviews"]==pair, "saved replies differ")
            treatment=pair["full_source"]
            receipt_path=HERE/"receipts"/(treatment["task"]+".json")
            bind(digest(receipt_path.read_bytes())==result["receipt_sha256"] and
                 read(receipt_path)["request_sha256"]==result["request_sha256"], "response changed")
            bind(digest((ROOT/result["reference"]).read_bytes())==result["reference_sha256"], "GT reference changed")
            before=read(PARENT/"inputs.json")[BASE_TASK]
            visible={int(s.split()[0]) for d in before["documents"] for s in d["lines"]}
            citations=set(treatment["answer"]["source_lines"])
            bind(2 <= len(citations) <= 5 and sorted(citations-visible)==result["previously_unseen_citations"],
                 "citation comparison")
            bind(result["current"]==treatment["state"]=="refuted" and not result["same_root_hit"] and
                 result["classification"]=="FN", "root adjudication")
        print(encode(pair).decode())

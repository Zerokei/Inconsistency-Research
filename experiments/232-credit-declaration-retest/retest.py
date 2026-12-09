"""Pair one frozen 231 request with the full-file review from 230."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BASE = EXP / "230-credit-full-source-replay"
PREPARED = EXP / "231-taint-function-declarations"
sys.path.insert(0, str(EXP / "227-credit-obligation-taint"))
from batch import ROOT, bind, digest, encode, freeze, load, read


def prepare(create=False):
    old = read(BASE / "manifest.json")
    source = read(PREPARED / "manifest.json")
    for folder, manifest in ((BASE, old), (PREPARED, source)):
        for name, field in (("inventory.json","inventory_sha256"),("inputs.json","tasks_sha256"),("prompt.txt","prompt_sha256")):
            bind(digest((folder/name).read_bytes()) == manifest[field], name)
    settings = ("registry_version","registry_sha256","prompt_sha256","question_sha256","model","effort","max_output_tokens")
    bind(all(old[k]==source[k] for k in settings), "unpaired review settings")
    entry, = read(BASE/"inventory.json")
    row, = (r for r in read(PREPARED/"inventory.json")
            if r["parent"] == BASE.name and r["parent_task"] == entry["task"])
    packet = read(PREPARED/"inputs.json")[row["task"]]
    baseline = read(BASE/"inputs.json")[entry["task"]]
    rest = dict(packet["observations"])
    declarations = rest.pop("compiler_declarations")
    bind({**packet,"observations":rest} == baseline, "difference outside declaration facts")
    file, = declarations["files"]
    fn, = (f for f in file["functions"] if f["start_byte"]==declarations["entry"]["start_byte"])
    bind(file["file"]==declarations["entry"]["file"] and file["source_sha256"]==row["sha256"] and
         fn["signature"]==row["entry"] and (fn["kind"],fn["isConstructor"],fn["visibility"])==("function",False,"public"),
         "entry declaration binding")
    raw = (ROOT / row["source"]).read_bytes()
    doc, = packet["documents"]
    bind(digest(raw)==row["sha256"] and [s.split(" ",1)[1] for s in doc["lines"]]==raw.decode().splitlines(),
         "full registered source")
    inv, inputs = encode([row]), encode({row["task"]:packet})
    manifest = dict(experiment=232, baseline=BASE.name, prepared=PREPARED.name,
        selection="Only the #65 full-source variant of 231, paired with the frozen 230 receipt.",
        question="Does the common reviewer recognize the registered root with compiled declarations?",
        evaluation="One confirmed verdict with valid source citations matching unrestricted repeatable initial allocation is a hit. Record entry-kind interpretation separately.",
        budget="One tool-free request to OpenAI. No semantic retries.", max_turns=1, tools=[], store=False,
        source=row["source"], source_sha256=row["sha256"], registry=old.get("registry","experiments/208-public-substep-scan/registry-247.json.gz"),
        baseline_task=entry["task"], task=row["task"], baseline_receipt_sha256=read(BASE/"result.json")["receipt_sha256"],
        **{k:old[k] for k in settings}, inventory_sha256=digest(inv),tasks_sha256=digest(inputs))
    bind(digest((BASE/"receipts"/(entry["task"]+".json")).read_bytes())==manifest["baseline_receipt_sha256"], "baseline receipt")
    for name,data in {"manifest.json":encode(manifest),"inventory.json":inv,"inputs.json":inputs,
                      "prompt.txt":(PREPARED/"prompt.txt").read_bytes()}.items():
        if create:
            freeze(HERE/name,data)
        else:
            bind((HERE/name).read_bytes()==data,name)
    return row,packet,manifest


def inspect(row,packet,manifest):
    reader=load(EXP/"221-debit-taint/score.py","receipt_reader")
    reader.HERE=HERE
    verdict,answer,outside=reader.receipt(row["task"],packet,manifest)
    bind(not outside,"citation outside source")
    if answer:
        bind(2<=len(set(answer["source_lines"]))<=5,"citation count")
    return verdict,answer


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["freeze","run","inspect","verify"])
    mode=parser.parse_args().mode
    row,packet,manifest=prepare(mode=="freeze")
    if mode=="run":
        runner=load(EXP/"223-order-ir-shared-taint/run.py","retained_transport")
        runner.HERE=HERE
        runner.run(HERE,1)
    if mode in ("inspect","verify"):
        verdict,answer=inspect(row,packet,manifest)
        if mode=="verify":
            result=read(HERE/"result.json")
            bind(result["verdict"]==verdict and result["answer"]==answer,"saved review")
            bind(result["receipt_sha256"]==digest((HERE/"receipts"/(row["task"]+".json")).read_bytes()),"saved receipt")
            bind(result["reference_sha256"]==digest((ROOT/result["reference"]).read_bytes()),"root reference")
        print(encode(dict(verdict=verdict,answer=answer)).decode())

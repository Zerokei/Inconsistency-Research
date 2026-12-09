"""One prompt-only paired run using the byte-identical experiment 232 input."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "232-credit-declaration-retest"
sys.path.insert(0, str(BASE))
import retest as baseline

RULE = (
    "判断当前入口的函数类型和可见性时，用 observations.compiler_declarations.entry 的 file 和 start_byte "
    "定位对应的编译器声明，以该声明的 kind、isConstructor 和 visibility 为准。"
    "函数名和注释可作为意图线索；二者与声明冲突时，按编译器声明解释入口的调用语义。"
    "业务权限仍沿实际执行路径核对。"
)


def prepare(create=False):
    row, packet, parent = baseline.prepare()
    key = row["task"]
    prompt = (BASE/"prompt.txt").read_bytes() + (RULE+"\n").encode()
    inventory = (BASE/"inventory.json").read_bytes()
    inputs = (BASE/"inputs.json").read_bytes()
    saved = baseline.read(BASE/"result.json")
    base_receipt = BASE/"receipts"/(key+".json")
    baseline.bind(baseline.digest(base_receipt.read_bytes()) == saved["receipt_sha256"], "baseline receipt")
    state, answer = baseline.inspect(row,packet,parent)
    baseline.bind(state == saved["verdict"] == "refuted" and answer == saved["answer"], "baseline outcome")
    inherited = ("model","effort","max_output_tokens","max_turns","tools","store","task",
                 "source","source_sha256","registry","registry_version","registry_sha256",
                 "inventory_sha256","tasks_sha256","question_sha256")
    manifest = dict(experiment=233, baseline=232, **{k:parent[k] for k in inherited},
                    question="Does a general rule making compiler declarations authoritative change the 232 verdict?",
                    selection="Only the full-source entry already reviewed in experiment 232.",
                    evaluation="Score current entry kind and visibility independently from a valid cited confirmation of the registered repeatable allocation root.",
                    budget="One new tool-free OpenAI turn, without semantic retry.",
                    treatment="Append a common declaration-precedence paragraph to instructions; all other request fields remain identical.",
                    prompt_sha256=baseline.digest(prompt), baseline_prompt_sha256=parent["prompt_sha256"],
                    baseline_request_sha256=saved["request_sha256"],baseline_receipt_sha256=saved["receipt_sha256"])
    for name, raw in {"prompt.txt":prompt, "inventory.json":inventory, "inputs.json":inputs,
                      "manifest.json":baseline.encode(manifest)}.items():
        if create:
            baseline.freeze(HERE/name,raw)
        else:
            baseline.bind((HERE/name).read_bytes()==raw,name)
    return key,packet,manifest


def inspect(key,packet,manifest):
    reader = baseline.load(HERE.parent/"221-debit-taint/score.py","paired_receipt")
    reader.HERE = HERE
    verdict, reply, outside = reader.receipt(key,packet,manifest)
    if reply:
        baseline.bind(not outside and 2<=len(set(reply["source_lines"]))<=5,"source citation validity")
    return verdict,reply


if __name__ == "__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("mode", choices=["freeze","run","inspect","verify"])
    mode=cli.parse_args().mode
    key,packet,manifest=prepare(mode=="freeze")
    if mode=="run":
        runner=baseline.load(HERE.parent/"223-order-ir-shared-taint/run.py","common_transport")
        runner.HERE=HERE
        runner.run(HERE,1)
    if mode in ("inspect","verify"):
        state,reply=inspect(key,packet,manifest)
        if mode=="verify":
            result=baseline.read(HERE/"result.json")
            baseline.bind(result["verdict"]==state and result["answer"]==reply,"saved outcome")
            baseline.bind(result["receipt_sha256"]==baseline.digest((HERE/"receipts"/(key+".json")).read_bytes()),"saved receipt")
            baseline.bind(result["reference_sha256"]==baseline.digest((baseline.ROOT/result["reference"]).read_bytes()),"root reference")
        print(baseline.encode(dict(state=state,answer=reply)).decode())

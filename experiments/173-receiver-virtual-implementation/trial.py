"""Run the paired pilot using the exact 142 request template and output-limit policy."""
import argparse
import fcntl
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
BASE = EX / "142-receiver-taint-output-budget"
sys.path.insert(0, str(BASE))
import budget

api = budget.api
PILOT = "xcc116-ace4cd23f5e2fa40acf8f025"


def request(packet, parent_body, cap):
    template = json.loads(parent_body)
    template["input"] = json.dumps(packet, ensure_ascii=False)
    template["max_output_tokens"] = cap
    return api.encode(template)


def config(packet, original, body):
    check = json.loads(body)
    assert packet["id"] == original["id"] == PILOT
    assert request(original, body, 10_000) == body
    parent = json.loads((EX / "148-receiver-origin-authority/manifest.json").read_bytes())
    registry = EX / "148-receiver-origin-authority" / parent["registry_snapshot"]
    if api.sha(gzip.decompress(registry.read_bytes())) != parent["registry_sha256"]:
        raise ValueError("Registry bytes differ")
    files = [HERE / name for name in ("build.cjs", "packet.cjs", "packet.json", "trial.py")]
    files += [BASE / "budget.py", BASE / "manifest.json", EX / "139-receiver-effect-verdict/prompt.txt",
              EX / "136-receiver-taint-evaluation/packets.json.gz", EX / "119-source-authorization-workload/inventory.json",
              EX / "116-cross-contract-source-authorization/source-ast.cjs", EX / "134-receiver-decider-apply/build.cjs"]
    return dict(experiment=173, registry_version=parent["registry_version"], registry_sha256=parent["registry_sha256"],
                registry_snapshot=str(registry.relative_to(EX.parent)),
                source_inventory="../119-source-authorization-workload/inventory.json",
                source_project="decent", evaluated_case="decent-bridge-m2/M-02", task=PILOT,
                question="仅补充已有源码中抽象内部调用的候选具体实现，142 的单项 Taint 能否确认已登记的收费根因？",
                selection="已知开发集 FN 的定向试验。使用 142 的原项目、同一静态候选和默认 Decider 分流。",
                policy="只将已在包中出现、由编译器绑定到无函数体内部调用的表达式扩展为候选 override、声明和继承关系。遵守原证据预算。具体实现的来源是已登记源码，不表示实例已部署。",
                budget="gpt-6-luna/high，先 10,000，仅在响应因输出上限截断时补至 20,000。技术失败与语义待证单列，不做语义重试。",
                gate="必须有有效 confirmed 效果指向同一配置下绕开 UTB 协议收费并交付相应服务，不能以第三方余额、路由公开本身或 unresolved 替代。满足时再回测同一 32 项（本例复用），请求全文不变的复用 142 对应回执；其他任务沿用 10k/截断补 20k。阴性或待证停止批量推理。",
                baseline_request=api.sha(body), prompt_sha256=api.sha(check["instructions"].encode()),
                requests={str(n): api.sha(request(packet, body, n)) for n in (10_000, 20_000)},
                files={str(f.relative_to(EX.parent)): api.sha(f.read_bytes()) for f in files})


def run(packet, body, live, directory=HERE):
    checks = []
    for cap in (10_000, 20_000):
        prepared = request(packet, body, cap)
        result = budget.paired.taint.decide(packet, prepared, directory, live)
        checks.append(dict(cap=cap, **result))
        if result["status"] != "incomplete":
            break
        receipt = api.read(directory / "receipts" / (api.sha(prepared) + "-taint.json"))
        if (receipt["response"].get("incomplete_details") or {}).get("reason") != "max_output_tokens":
            break
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    action = parser.parse_args().action
    original, body, _ = next(row for row in budget.inputs() if row[0]["id"] == PILOT)
    packet = api.read(HERE / "packet.json")
    cfg = config(packet, original, body)
    if action == "freeze":
        api.write_once(HERE / "manifest.json", cfg)
    elif cfg != api.read(HERE / "manifest.json"):
        raise ValueError("Frozen inputs differ")
    elif action == "run":
        directory = HERE / "receipts"
        directory.mkdir(exist_ok=True)
        with (directory / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            print([(row["cap"], row["status"]) for row in run(packet, body, True)])
    else:
        print(json.dumps(run(packet, body, False), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

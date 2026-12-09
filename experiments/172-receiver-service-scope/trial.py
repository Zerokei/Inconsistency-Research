"""Review unresolved service obligations separately for independent and composed use."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
P168 = EX / "168-receiver-test-review-eligibility"
sys.path.insert(0, str(EX / "165-receiver-duty-scope"))
from trial165 import api, p164, rule

MODES = ("standalone", "composed")
AXES = ("duty", "delivery", "missing")
MODEL = dict(model="gpt-6-luna", effort="high", max_output_tokens=10000)


def jobs():
    extended = api.read(HERE / "sources.json")
    bindings = api.read(EX/"163-receiver-normal-tests/evidence.json")["bindings"]
    jobs = []
    for group, packet, _, _, tests, claims, _ in p164["prior"]["jobs"]():
        for key, claim in claims.items():
            if not key.startswith("d"):
                continue
            if not tests or "utb" not in bindings.get(packet["id"], {}).get("test_suites", []):
                raise ValueError("No exact release binding for this duty")
            extra = [{k:p[k] for k in ("id","kind","source")} for p in extended["passages"]]
            entries = [*packet["evidence"],*tests,*extra]
            ids = [e["id"] for e in entries]
            if len(ids) != len(set(ids)):
                raise ValueError("Duplicated evidence id")
            jobs.append((packet["id"]+"/"+key,dict(packet=packet, duty=claim, ordinary_tests=tests,
                                                   additional_evidence=extra),ids))
    fixtures = api.read(HERE/"controls.json")
    for item in fixtures:
        ids = [e["id"] for e in item["evidence"]]
        jobs.append((item["name"],dict(duty=item["duty"],evidence=item["evidence"]),ids))
    return jobs


def body(context, ids):
    text = {"type":"string"}
    ref = {"type":"string","enum":ids}
    axis = rule.taint.record(dict(value={"type":"string","enum":["yes","no","unknown"]}, ref=ref, reason=text))
    entry = rule.taint.record(dict(service=text, service_ref=ref, **{key:axis for key in AXES}))
    return api.encode(api.payload(context,(HERE/"prompt.txt").read_text(),MODEL,rule.taint.record({m:entry for m in MODES})))


def validate(answer, ids):
    if set(answer) != set(MODES):
        raise ValueError("Missing service modes")
    for item in answer.values():
        if set(item) != {"service","service_ref",*AXES} or not item["service"].strip() or item["service_ref"] not in ids:
            raise ValueError("Unbound service")
        for key in AXES:
            axis = item[key]
            if set(axis) != {"value","ref","reason"} or axis["value"] not in ("yes","no","unknown") or axis["ref"] not in ids or not axis["reason"].strip():
                raise ValueError("Invalid service axis")


def confirmed_modes(checks):
    if len(checks) != 2 or any(c["status"] != "completed" for c in checks):
        return []
    return [m for m in MODES if all(c["answer"][m][k]["value"] == "yes" for c in checks for k in AXES)]


def settings(items):
    parent = api.read(P168/"manifest.json")
    files = [HERE/n for n in ("trial.py","sources.py","sources.json","controls.json","prompt.txt")]
    files += [P168/"results.json",P168/"manifest.json",EX/"163-receiver-normal-tests/evidence.json",
              EX/"165-receiver-duty-scope/compare.py",EX/"165-receiver-duty-scope/trial165.py"]
    return dict(experiment=172,registry_version=parent["registry_version"],registry_sha256=parent["registry_sha256"],
                registry_snapshot=parent["registry_snapshot"],source_inventory=parent["source_inventory"],targets=parent["targets"],
                question="将通用操作与使用协议所经营服务的组合场景分开裁决，可否用独立范围证据确认此前待证的义务？",
                selection="使用 168 固定的 32 开发项与 7 对照。仅复核所有 d 类义务。对同版本绑定项目使用同一组选自正常业务的文档和源码。三项构造对照分别给出组合服务收费、仅前台收费和缺少收费范围规定。项目与研究问题已知。",
                policy="保留 168 所有既有裁决。新增确认要求同一使用模式下两次三问均肯定，再按根因核对答复所指业务是否相同及是否匹配。构造对照按预期对照表单列。无法区分业务时不能把普通收费升级成授权缺陷。",
                controls_expected={"control-A":["composed"],"control-B":[],"control-C":[]},
                budget="每项 gpt-6-luna/high/10k 固定新提交两次，最多四并发。无语义重试。",
                requests={name:api.sha(body(ctx,ids)) for name,ctx,ids in items},
                hashes={str(p.relative_to(EX.parent)):api.sha(p.read_bytes()) for p in files})


def run(job, live):
    name,ctx,ids = job
    raw = body(ctx,ids)
    digest = api.sha(raw)
    checks = []
    for slot in ("first","repeat"):
        api.HERE = HERE
        receipt = api.request(digest,slot,raw,not live)
        check = dict(slot=slot,status=receipt["status"],request_sha256=digest)
        if receipt["status"] == "completed":
            try:
                validate(receipt["answer"],ids)
                check["answer"] = receipt["answer"]
            except (TypeError,KeyError,ValueError,AttributeError) as err:
                check.update(status="invalid_answer",reason=str(err))
        checks.append(check)
    return dict(subject=name,checks=checks,confirmed_modes=confirmed_modes(checks))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("freeze","run","verify"))
    action = parser.parse_args().action
    items = jobs()
    cfg = settings(items)
    if action == "freeze":
        api.write_once(HERE/"manifest.json",cfg)
    elif cfg != api.read(HERE/"manifest.json"):
        raise ValueError("Frozen inputs differ")
    elif action == "run":
        directory = HERE/"receipts"
        directory.mkdir(exist_ok=True)
        with (directory/".lock").open("a") as lock,ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock,fcntl.LOCK_EX)
            outputs = list(pool.map(lambda x: run(x,True),items))
        print(Counter(c["status"] for row in outputs for c in row["checks"]))
    else:
        print(json.dumps([run(job,False) for job in items],ensure_ascii=False,indent=2))

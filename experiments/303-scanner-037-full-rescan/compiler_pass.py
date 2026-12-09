"""Re-run full project scopes whose dependency manifest pinned a compiler omitted from the original pass."""
import argparse
import fcntl
import os
from pathlib import Path
import shutil
import subprocess

import review_run
import scan
from common import EX, HERE, ROOT, file_hash, manifest, read, rel, save

PASS = HERE / "compiler-retest"


def compiler_inputs():
    fp = EX / "292-preaudit-miss-triage/manifest.json"
    pinned = read(fp)
    jobs = {}
    for key, project in read(HERE / "projects.json").items():
        spec = pinned["projects"].get(key.removeprefix("formal-c4-"))
        if not spec or project["kind"] != "contest":
            continue
        version = spec["compiler"]
        profile = read(HERE / "runs" / key / "index.json")["profiles"]
        if all(p["compiler"] and p["compiler"].split("+")[0] == version for p in profile):
            continue
        module = EX / "17-generic-expansion-validation/environment/solcjs/node_modules" / ("solc-" + version.replace(".", "-"))
        compiler = dict(version=version,path=rel(module),sha256=pinned["compilers_sha256"][version])
        assert file_hash(module/"soljson.js") == compiler["sha256"]
        jobs[key] = dict(**project, compiler_archive=compiler)
    correction = dict(basis=rel(fp),sha256=file_hash(fp),projects=jobs,
                      rule="对已有依赖补录指定了编译版本、而首轮实际版本不同的审计范围，沿用原始源码、范围、模型和评估口径，全部 Detector 重新运行。")
    return jobs, correction


def runtime_inputs():
    fp = HERE / "frontend-diagnostics.json"
    all_jobs = read(HERE / "projects.json")
    jobs = {key: all_jobs[key] for key, row in read(fp).items()
            if "RangeError: Maximum call stack size exceeded" in row["reason"]}
    node = Path(shutil.which("node")).resolve()
    version = subprocess.check_output([node,"--version"], text=True).strip()
    if version != "v18.20.4":
        raise ValueError("本次复核使用 Scanner 支持的 Node.js 18.20.4，请先选择相应运行时")
    correction = dict(basis=rel(fp), sha256=file_hash(fp), projects=jobs, runtime=version,
                      runtime_binary_sha256=file_hash(node),
                      rule="首轮分析进程在旧 Solidity 编译器内出现调用栈溢出时，用 Node.js 18 默认栈和相同编译器对完整项目及全部 Detector 重新运行。")
    return jobs, correction


def prepare(runtime):
    jobs, correction = runtime_inputs() if runtime else compiler_inputs()
    assert jobs
    for filename, obj in (("projects.json",jobs),("manifest.json",correction)):
        path=PASS/filename
        if path.exists():
            assert read(path)==obj
        else:
            save(path,obj)
    scan.HERE=PASS
    for key, job in jobs.items():
        scan.audit(key,job,manifest())
        old = read(HERE/"runs"/key/"index.json")["profiles"]
        new = read(PASS/"runs"/key/"index.json")["profiles"]
        assert len(old) == len(new)
        for a,b in zip(old,new,strict=True):
            assert read(ROOT/a["path"])["sources"] == read(ROOT/b["path"])["sources"]
            assert a["scope_sha256"] == b["scope_sha256"] and a["config_sha256"] == b["config_sha256"]
            if runtime:
                assert b["compiler"] is not None
            else:
                assert b["compiler"].split("+")[0]==job["compiler_archive"]["version"]
    review_run.HERE=PASS
    review_run.freeze_budget()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["prepare","live","probe","verify"])
    parser.add_argument("--runtime", action="store_true",help="旧版 Solidity 编译进程的 Node 18 兼容运行")
    args=parser.parse_args()
    if args.runtime:
        PASS = HERE/"runtime-retest"
    if args.mode=="prepare":
        prepare(args.runtime)
    else:
        review_run.HERE=PASS
        review_run.CACHE=PASS/"receipts"
        review_run.PRIOR=[HERE/"receipts",*review_run.PRIOR]
        with (PASS/"manifest.json").open("rb") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            opts=argparse.Namespace(live=args.mode=="live",verify=args.mode=="verify",job=None,workers=12)
            raise SystemExit(int(review_run.execute(opts)))

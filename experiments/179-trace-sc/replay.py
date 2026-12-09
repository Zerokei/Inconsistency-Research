"""Replay a frozen benchmark. Extraction sees complete sources; scoring selects existing jobs."""
import concurrent.futures
import hashlib
import inspect
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARENT = ROOT / "experiments/178-dualsvd-ac-rule/manifest.json"


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def worker():
    # Passive observations on names and the CFG actually bound by the unmodified code.
    from function import Function
    from static_analysis import StaticAnalysis
    import static_analysis
    import vul_detect

    bindings = {}
    decision = {}
    set_cfg = Function.set_cfg

    def observe_binding(self, cfg):
        if self.get_sensitive():
            caller = inspect.currentframe().f_back
            statement = inspect.getframeinfo(caller, context=1).code_context[0]
            element = caller.f_locals["elem_" if "elem_[" in statement else "elem"]
            bindings[self.get_name()] = element["name"]["filename"]
        return set_cfg(self, cfg)

    Function.set_cfg = observe_binding
    chain = vul_detect.build_chain_from_edges

    def bounded_chain(edges, start):
        # The upstream loop appends forever on a reachable cycle. Stop that job
        # before memory exhaustion, without fabricating a detector conclusion.
        successor = dict(edges)
        visited = set()
        node = start
        while node in successor:
            if node in visited:
                raise RuntimeError("reachable cycle in TRACE build_chain_from_edges")
            visited.add(node)
            node = successor[node]
        return chain(edges, start)

    vul_detect.build_chain_from_edges = bounded_chain
    detector = vul_detect.detect

    def observe_decision(contract, mode):
        # Read locals as the upstream decision returns, without replacing any predicate.
        fields = ("access_checked", "state_var_modified", "state_var_modified_in_calls",
                  "transfer_flag", "low_level_call_flag", "selfdestruct_flag")

        def record(frame, event, value):
            if event == "return" and frame.f_code is detector.__code__:
                decision.update({k: frame.f_locals[k] for k in fields if k in frame.f_locals})
                decision.update(return_line=frame.f_lineno, detector_return=value)

        sys.setprofile(record)
        try:
            return detector(contract, mode)
        finally:
            sys.setprofile(None)

    static_analysis.detect = observe_decision
    try:
        StaticAnalysis("sol_code", "sc")
    finally:
        save(Path("bindings.json"), bindings)
        save(Path("decision.json"), decision)


def execute(task):
    job, version, venv = task
    env = dict(os.environ)
    binary = venv / ".solc-select/artifacts" / ("solc-" + version) / ("solc-" + version)
    assert binary.is_file(), binary
    (job / "bin").mkdir()
    (job / "bin/solc").symlink_to(binary)
    env.update(PATH=os.pathsep.join(map(str, [job / "bin", venv / "bin", env["PATH"]])),
               VIRTUAL_ENV=str(venv), SOLC_VERSION=version, PYTHONHASHSEED="0")
    with (job / "run.log").open("w") as log:
        try:
            result = subprocess.run([sys.executable, __file__, "--worker"], env=env,
                                    cwd=job, stdout=log, stderr=subprocess.STDOUT, timeout=300)
            return result.returncode
        except subprocess.TimeoutExpired:
            return "timeout"


def replay(work, output, venv):
    from sens_func_extract4sc import SensFuncExtract
    from static_analysis import get_version
    samples = json.loads(PARENT.read_text())["samples"]
    work.mkdir(parents=True, exist_ok=False)
    os.chdir(work)
    rows, tasks, inventory = [], [], {}
    for index, sample in enumerate(samples):
        neutral = f"p{index:02}"
        src = ROOT / sample["source"]
        assert hashlib.sha256(src.read_bytes()).hexdigest() == sample["sha256"]
        target = Path("target") / neutral
        target.mkdir(parents=True)
        shutil.copyfile(src, target / "Unit.sol")
        SensFuncExtract(str(target))
        candidates = Path("sol_code") / neutral / "Unit"
        names = sorted(p.stem for p in candidates.glob("*.sol"))
        inventory[neutral] = names
        for pos, name in enumerate(sample["entries"]):
            row = dict(id=sample["id"], function=name, contract=sample["contract"],
                       neutral=neutral, version=get_version(src), candidate=name in names)
            rows.append(row)
            if name in names:
                job = work / f"j{index:02}{pos}"
                (job / "sol_code").mkdir(parents=True)
                generated = candidates / (name + ".sol")
                assert generated.read_bytes() == src.read_bytes()
                shutil.copyfile(generated, job / "sol_code" / generated.name)
                row["job"] = job.name
                tasks.append((job, row["version"], venv))
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        status = {task[0].name: code for task, code in zip(tasks, pool.map(execute, tasks))}
    for row in rows:
        if "job" in row:
            job = work / row["job"]
            row["exit"] = status[job.name]
            raw = job / "result" / (row["function"] + ".res")
            row["result"] = raw.read_text().strip() if raw.exists() else None
            bindings = job / "bindings.json"
            row["cfg"] = json.loads(bindings.read_text()).get(row["function"]) if bindings.exists() else None
            decision = job / "decision.json"
            row["decision"] = json.loads(decision.read_text()) if decision.exists() else None
            row["log"] = (job / "run.log").read_text()
    save(output, dict(rows=rows, candidates=inventory))


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        worker()
    else:
        replay(*(Path(arg).resolve() for arg in sys.argv[1:]))

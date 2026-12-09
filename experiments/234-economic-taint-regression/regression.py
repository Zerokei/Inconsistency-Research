"""Freeze or verify the archived three-family regression and run its fixed requests."""
import argparse
import gzip
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ROOT = EXP.parent
FACTS = EXP / "231-taint-function-declarations"
PROMPT = EXP / "233-compiler-authoritative-taint"
COMMON = EXP / "225-bound-authorization-taint"
CREDIT = EXP / "227-credit-obligation-taint"
TRANSPORT = EXP / "223-order-ir-shared-taint"
sys.path.insert(0, str(TRANSPORT))
from cohort import bind, digest, encode, freeze, read


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare(create=False):
    facts, model = [read(p / "manifest.json") for p in (FACTS, PROMPT)]
    raw = (FACTS / "inputs.json").read_bytes()
    inventory = (FACTS / "inventory.json").read_bytes()
    prompt = (PROMPT / "prompt.txt").read_bytes()
    for data, expected in [(raw, facts["tasks_sha256"]), (inventory, facts["inventory_sha256"]),
                           (prompt, model["prompt_sha256"])]:
        bind(digest(data) == expected, "parent artifact fingerprint")
    bind(digest(gzip.decompress((ROOT / model["registry"]).read_bytes())) == model["registry_sha256"], "registry")
    for source in facts["sources"].values():
        bind(digest((ROOT / source["source"]).read_bytes()) == source["sha256"], source["source"])
    packets = read(FACTS / "inputs.json")
    rows = read(FACTS / "inventory.json")
    bind(len(rows) == len(packets) == 46 and {r["task"] for r in rows} == set(packets), "frozen batch")
    index = {(r["parent"], r["parent_task"]): r for r in rows}
    panel = []
    for directory, key in [(COMMON, "entries"), (CREDIT, "rows")]:
        for r in read(directory / "results.json")[key]:
            k = r["task"]
            s = index[(directory.name, k)] if k else {}
            credit = directory == CREDIT
            panel.append(dict(family="credit" if credit else r["family"],
                              name=s["host"]+"."+s["entry"] if s else r["name"], gt=r["gt"],
                              kind=("control" if r["control"] else "gt") if credit else r["kind"],
                              state="queued" if k else r["state"], task=s.get("task"), parent_task=k,
                              source=s.get("source") if credit else r["source"], prior_verdict=r["verdict"]))
    primary = {p["task"] for p in panel if p["task"]}
    bind(len(panel) == 58 and len(primary) == 45, "primary panel")
    extra, = set(packets) - primary
    bind(extra == model["task"] and packets[extra] == read(PROMPT/"inputs.json")[extra], "full-file comparator")
    pins = {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in
            [COMMON/"results.json", CREDIT/"results.json", FACTS/"manifest.json", PROMPT/"manifest.json"]}
    manifest = {k:model[k] for k in ("model","effort","max_output_tokens","store","tools","registry",
                                       "registry_version","registry_sha256","question_sha256","prompt_sha256")}
    manifest.update(experiment=234, question="Does the compiler-authoritative shared reviewer retain every predefined target root?",
                    selection="Complete archived 225 and 227 entry cohorts including static exclusions, plus the 230 full-file sensitivity packet.",
                    evaluation="Primary: require a new valid confirmation matching the registered root for every target entry. Count roots by family. Full-file sensitivity never overrides the standard-source verdict. Report all controls, other alarms and abstentions separately.",
                    release_gate={"debit":6,"order":7,"credit":6}, full_file_sensitivity=extra,
                    max_turns=46, budget="One fresh tool-free OpenAI request per distinct packet, no semantic retries.",
                    inventory_sha256=digest(inventory),tasks_sha256=digest(raw),panel_sha256=digest(encode(panel)),parents=pins)
    for name,data in {"inventory.json":inventory,"inputs.json":raw,"prompt.txt":prompt,
                      "panel.json":encode(panel),"manifest.json":encode(manifest)}.items():
        if create:
            freeze(HERE/name, data)
        bind((HERE/name).read_bytes() == data, name)
    return manifest, packets, panel


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["freeze", "check", "run"])
    mode = cli.parse_args().mode
    manifest, packets, panel = prepare(mode == "freeze")
    if mode == "run":
        runner = load(TRANSPORT / "run.py", "archived_regression_transport")
        runner.HERE = HERE
        runner.run(HERE, 5)
    print(f"{len(panel)} primary entries, {len(packets)} frozen requests")

"""Bind static facts to one review template for the archived 222/223/224 comparison."""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "223-order-ir-shared-taint"
sys.path.insert(0, str(BASE))
from cohort import DEBIT, ROOT, bind, digest, encode, freeze, read

PATCH = HERE.parent / "224-encoded-payment-ir"
SPECIAL = BASE / "order-specialist"
# A rule declares one action and the IR paths that bind its arguments.
RULES = {
    "direct_debit": {
        "action":"在当前分支从持有人账本扣减既有余额或份额",
        "actor":"caller.text", "principal":"holder.text", "executor":"asset.executor.text",
        "asset":"asset.host", "amount":"amount.text", "unit":"amount.units", "account":"ledger.slot",
    },
    "delegated_payment": {
        "action":"指示已获代扣能力的执行者，用付款人的资产执行本笔业务指令",
        "actor":"roles.caller.text", "principal":"roles.payer.text", "executor":"roles.operator.text",
        "asset":"roles.asset.text", "amount":"roles.amount.text", "recipient":"roles.receiver.text",
    },
}


def obligation(c):
    spec = RULES[c["kind"]]
    values = {"effect":c["effect"], "action":spec["action"]}
    for key, path in spec.items():
        if key == "action":
            continue
        value = c
        for part in path.split("."):
            value = value[part]
        if not isinstance(value,str) or not value:
            raise ValueError(f"Invalid binding for {key} from {path}")
        values[key] = value
    return values


def entries():
    catalog = read(BASE / "inventory.json")
    overrides = {(r["sha256"],r["line"]):r for r in read(PATCH / "inventory.json")}
    for row in catalog:
        if row["family"] == "debit":
            yield row, DEBIT, row["prior_task"]
        else:
            patch = overrides.pop((row["sha256"],row["line"]),None)
            if patch is None:
                yield row, SPECIAL, row["specialist_task"]
            else:
                bind(not row["task"] and patch["host"] == row["host"] and patch["function"] == row["function"],"224 overlap")
                yield {**row, "candidate_count":patch["candidate_count"],
                       "state":"queued" if patch["task"] else "no_candidate"}, PATCH, patch["task"]
    bind(not overrides,"orphan 224 entry")


def artifacts():
    base_m = read(BASE/"manifest.json")
    source_tasks = {}
    input_pins = {}
    for folder in (DEBIT,SPECIAL,PATCH,BASE):
        m = read(folder/"manifest.json")
        for k in ("registry_version","registry_sha256","model","effort","max_output_tokens"):
            bind(m[k] == base_m[k], "incompatible specialist settings")
        for path,field in [(folder/"inputs.json","tasks_sha256"),(folder/"prompt.txt","prompt_sha256")]:
            actual = digest(path.read_bytes())
            bind(actual==m[field], "changed specialist source")
            input_pins[str(path.relative_to(ROOT))] = actual
        source_tasks[folder] = read(folder/"inputs.json")
    for folder in (BASE,PATCH):
        pin = digest((folder/"inventory.json").read_bytes())
        bind(pin == read(folder/"manifest.json")["inventory_sha256"],"entry source identity")
        input_pins[str((folder/"inventory.json").relative_to(ROOT))] = pin
    rows, tasks, used = [], {}, {folder:set() for folder in (DEBIT,SPECIAL,PATCH)}
    question = (HERE/"question.txt").read_text().strip()
    for row, folder, specialist in entries():
        task = None
        bind(digest((ROOT/row["source"]).read_bytes()) == row["sha256"],"changed registered source")
        if specialist:
            packet = source_tasks[folder][specialist]
            used[folder].add(specialist)
            obs = packet["observations"]
            candidates = obs["candidates"]
            bind(len(candidates)==row["candidate_count"] and
                 len({c["effect"] for c in candidates})==len(candidates),"unbound effect")
            original = source_tasks[BASE].get(row.get("task"))
            if original:
                bind(obs == original["observations"] and packet["documents"]==original["documents"],"paired evidence")
            instance = dict(question=question,obligations=[obligation(c) for c in candidates],
                            observations=obs,documents=packet["documents"])
            task = digest(encode(instance))[:20]
            bind(task not in tasks,"duplicate task")
            tasks[task] = instance
        else:
            bind(row["candidate_count"]==0,"candidate lost")
        ident = {k:row[k] for k in ("family","case_id","sha256","source","host","candidate_count","state")}
        ident["entry"] = row.get("signature") or row["function"]
        ident["line"] = row.get("line")
        rows.append(dict(**ident, task=task, specialist_task=specialist, specialist_source=folder.name))
    for folder, keys in used.items():
        bind(keys == set(source_tasks[folder]), "incomplete specialist cohort")
    bind(len(rows)==48 and len(tasks)==35,"closed batch changed")
    encoded_inv, encoded_inputs = encode(rows), encode(dict(sorted(tasks.items())))
    m = dict(experiment=225, registry_version=base_m["registry_version"],registry_sha256=base_m["registry_sha256"],
             sources=input_pins, model=base_m["model"],effort=base_m["effort"],max_output_tokens=base_m["max_output_tokens"],
             question="Can one common reviewer preserve each specialist's recall with deterministic source-bound authorization obligations?",
             selection="All 18 debit and 30 order archived entries, replacing only 224's two restored candidates and one empty control.",
             evaluation="Require 7/7 debit target entries (6/6 mechanisms) and 8/8 order target entries (7/7 mechanisms). Score actual root, valid evidence citations and all legal controls; unresolved and truncated are not hits. Unreviewed alerts remain pending.",
             budget="Single tool-free model turn per nonempty entry; no semantic retries. Specialist baseline uses corresponding archived receipt.",
             max_turns=len(tasks),prompt_sha256=digest((HERE/"prompt.txt").read_bytes()),
             question_sha256=digest((HERE/"question.txt").read_bytes()),rules_sha256=digest(encode(RULES)),
             inventory_sha256=digest(encoded_inv),tasks_sha256=digest(encoded_inputs))
    return {"inventory.json":encoded_inv,"inputs.json":encoded_inputs,"manifest.json":encode(m)}


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--freeze",action="store_true")
    create = cli.parse_args().freeze
    for name, raw in artifacts().items():
        if create:
            freeze(HERE/name,raw)
        else:
            bind((HERE/name).read_bytes()==raw,name)
    print("Verified all 48 entry rows, 35 matched-evidence tasks and one common template.")

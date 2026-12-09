"""Bind the ten prespecified archived entries to the frozen common review question."""
import argparse
import gzip
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ROOT = EXP.parent
CREDIT = EXP / "215-entitlement-credit"
COMMON = EXP / "225-bound-authorization-taint"
sys.path.insert(0, str(EXP / "223-order-ir-shared-taint"))
from cohort import bind, digest, encode, freeze, read


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prior = load(COMMON / "batch.py", "common_authorization")
CREDIT_RULE = {
    "action": "决定在给定账本上将所列权益授予受益人，并决定本次授予的范围",
    "actor": "caller", "principal": "authority", "executor": "executor",
    "asset": "account", "amount": "amount", "recipient": "beneficiary", "unit": "measure",
}
RULES = {**prior.RULES, "entitlement_credit": CREDIT_RULE}


def obligation(candidate):
    spec = RULES[candidate["kind"]]
    values = {"effect": candidate["effect"], "action": spec["action"]}
    for key, path in spec.items():
        if key == "action":
            continue
        value = candidate
        for field in path.split("."):
            value = value[field]
        bind(isinstance(value, str) and value.strip(), "empty binding: " + path)
        values[key] = value
    return values


def project(effect, host):
    """Static operands retain their original frame and measurement semantics."""
    kind = effect["kind"]
    executor = effect.get("receiver", host)
    authority = f"{executor} 对该权益的分配政策（具体授权主体待源码绑定）"
    if kind in {"allowance", "external_allowance"}:
        if kind == "allowance":
            holder, recipient = effect["keys"]
            account = effect["ledger"]
        else:
            holder, recipient = host, effect["beneficiary"]
            account = f"{executor}.allowance"
        return dict(beneficiary=recipient, executor=executor, account=account, authority=holder,
                    amount=effect["value"], measure="额度写入值，实际增加量取决于原额度")
    if kind == "balance":
        recipient, = effect["keys"]
        return dict(beneficiary=recipient, executor=executor, account=effect["ledger"], authority=authority,
                    amount=effect["value"], measure={"=":"余额写入值，净增量依赖原余额",
                                                    "+=":"余额加项，单位由账本定义"}[effect["operation"]])
    if kind == "share_deposit":
        return dict(beneficiary=effect["beneficiary"], executor=executor, account=f"{executor}.shares",
                    authority=f"归属本次出资的主体及 {executor} 的份额分配政策（出资归属待绑定）",
                    amount=f"return {effect['receiver']}.deposit({effect['value']}, {effect['beneficiary']})",
                    measure=f"返回值为候选份额数量，投入资产数量表达式为 {effect['value']}")
    if kind in {"external_issuance", "issuance_event_with_storage_write"}:
        return dict(beneficiary=effect["beneficiary"], executor=executor, account=f"{executor}.issuance",
                    authority=authority, amount=effect.get("value") or effect["token_or_amount"],
                    measure="发行参数，须从实现辨别数量或 token ID")
    raise ValueError(f"Unrecognized credit operand: {kind}")


def candidates(packet):
    effects = packet["effects"]
    result = []
    for effect in effects:
        # Corroboration inside one function and for the same recipient. An event does
        # not certify another positive delta. All original observations remain visible.
        if effect["kind"] == "issuance_event_with_storage_write" and any(
            e["kind"] == "balance" and e["document"] == effect["document"] and
            e["keys"] == [effect["beneficiary"]] for e in effects
        ):
            continue
        result.append(dict(effect="effect:" + str(len(result) + 1), kind="entitlement_credit",
                           caller="msg.sender（外层入口）", source=effect,
                           **project(effect, packet["host"])))
    return result


def documents(packet, sources):
    out = []
    for key, frag in packet["documents"].items():
        start = frag["line"]
        code = frag["code"].splitlines()
        raw = sources[frag["unit"]]
        # AST fragments start/end at token boundaries within a source line.
        block = "\n".join(raw[start - 1:start - 1 + len(code)])
        bind("\n".join(code) in block, "archived source excerpt changed: " + key)
        out.append(dict(file=frag["unit"], fragment=key, contract=frag["contract"],
                        signature=frag["signature"], lines=[f"{start+i} {s}" for i,s in enumerate(code)]))
    return out


def artifacts():
    original = read(CREDIT / "manifest.json")
    common = read(COMMON / "manifest.json")
    registry = gzip.decompress((ROOT / original["registry"]).read_bytes())
    bind(digest(registry) == original["registry_sha256"] == common["registry_sha256"], "registry")
    for name in ("dev-sources.json", "inputs.json.gz", "cohort.json", "evaluation.json"):
        bind(digest((CREDIT / name).read_bytes()) == original["files"][name], name)
    prompt = (COMMON / "prompt.txt").read_bytes()
    question = (COMMON / "question.txt").read_bytes()
    bind(digest(prompt) == common["prompt_sha256"] and digest(question) == common["question_sha256"], "template")
    archive = json.loads(gzip.decompress((CREDIT / "inputs.json.gz").read_bytes()))
    catalog = read(CREDIT / "cohort.json")
    evaluation = read(CREDIT / "evaluation.json")
    keys = sorted(e["key"] for e in [*evaluation["targets"].values(), *evaluation["controls"]])
    bind(len(set(keys)) == len(keys) == 10, "frozen selection")
    units = {u["sha"][:12]: u for u in read(CREDIT / "dev-sources.json")}
    used = {frag["unit"] for k in keys for frag in archive[k]["documents"].values()}
    sources = {}
    for unit in sorted(used):
        u = units[unit]
        raw = (ROOT / u["path"]).read_bytes()
        bind(digest(raw) == u["sha"], "source hash")
        sources[unit] = raw.decode().splitlines()
    inventory, tasks = [], {}
    for k in keys:
        row, p = catalog[k], archive[k]
        entry = p["documents"][p["entry_document"]]
        bind(row["source"] == units[entry["unit"]]["sha"] and row["line"] == entry["line"] and
             row["signature"] == p["entry"] and row["host"] == p["host"], "entry identity")
        cs = candidates(p)
        packet = dict(question=question.decode().strip(), obligations=[obligation(c) for c in cs],
                      observations=dict(entry=[entry["unit"], entry["line"], p["entry"]], host=p["host"],
                        candidates=cs, typed_effects=p["effects"], calls=p["calls"],
                        compatible_implementations=p["compatible_implementations"], omitted=p["omitted_documents"],
                        analysis_limits="局部表达式按各自函数的调用帧解释。外部同签名实现仅是可能绑定；赋值和调用意图均须核对实际净效果。"),
                      documents=documents(p, sources))
        bind(cs and len({c["effect"] for c in cs}) == len(cs), "candidate identity")
        task = digest(encode(packet))[:20]
        bind(task not in tasks, "duplicate request")
        tasks[task] = packet
        inventory.append(dict(source=row["path"], sha256=row["source"], host=row["host"], entry=p["entry"],
                              line=entry["line"], archive_key=k, candidate_count=len(cs), task=task))
    inv, inputs = encode(inventory), encode(dict(sorted(tasks.items())))
    manifest = dict(experiment=227, registry_version=original["registry_version"], registry=original["registry"],
                    registry_sha256=original["registry_sha256"], family_record="misc/planning/detector-families.md",
                    question="Can a third static obligation use the byte-identical 225 reviewer?",
                    selection="Six development targets and four controls prespecified by 215, one review per entry.",
                    evaluation="Source-only development cohort. An in-packet cited confirmed verdict matching the designated effect and GT root is a TP. FN includes abstention and invalid replies. Adjudicate other alerts separately. Compare six GT and four controls to archived specialist; no corpus precision estimate.",
                    budget="One tool-free turn per frozen entry. No semantic retries.", max_turns=len(tasks),
                    model=common["model"], effort=common["effort"], max_output_tokens=common["max_output_tokens"],
                    archive_manifest_sha256=digest((CREDIT/"manifest.json").read_bytes()),
                    common_manifest_sha256=digest((COMMON/"manifest.json").read_bytes()),
                    source_hashes={units[u]["path"]:units[u]["sha"] for u in sorted(used)},
                    prompt_sha256=digest(prompt), question_sha256=digest(question), rules_sha256=digest(encode(RULES)),
                    inventory_sha256=digest(inv), tasks_sha256=digest(inputs))
    return {"prompt.txt":prompt, "question.txt":question, "rules.json":encode(RULES),
            "inventory.json":inv, "inputs.json":inputs, "manifest.json":encode(manifest)}


def verify(create=False):
    for name, raw in artifacts().items():
        if create:
            freeze(HERE / name, raw)
        else:
            bind((HERE / name).read_bytes() == raw, name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    verify(parser.parse_args().freeze)

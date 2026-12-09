"""Direct debit on the registered development cohort. Only Taint produces a final verdict."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "221-debit-taint"
sys.path.insert(0, str(BASE))
import prepare_batch as archived

sys.path.insert(0, str(archived.QUEUE))
from direct_debit import digest as queue_digest

ASSESSMENT = {"alert": "potential_unauthorized_debit", "supported": "authorization_evidence", "review": "needs_review"}
GUIDANCE = ("\nobservations.candidates 中每项 static_hint 是静态规则的初判。逐项对照持有人、调用者、金额、"
            "单位与路径，在源码中验证初判和最强合法解释。所有候选均须核对。"
            "由你给出本入口独立的最终裁决，证据不足时返回 unresolved。\n")


def attach_hints(packet, queue, review, raw, functions):
    """Bind every hint to a candidate on the same IR and include the cited Solidity."""
    if (review["schema"] != "direct-debit-review/v1" or review["ir_sha256"] != queue["ir_sha256"]
            or review["queue_sha256"] != queue_digest(queue)):
        raise ValueError("Static review does not match this queue")
    candidates = queue["candidates"]
    by_effect = {j["effect"]: j for j in review["judgments"]}
    ids = {c["effect"] for c in candidates}
    if ids != by_effect.keys() or len(ids) != len(candidates) or len(ids) != len(review["judgments"]):
        raise ValueError("Each candidate needs exactly one preliminary assessment")
    if not candidates:
        if packet is not None:
            raise ValueError("Unexpected task for empty entry")
        return None
    obs = packet["observations"]
    if obs["candidates"] != candidates:
        raise ValueError("Source packet contains different candidates")
    source_hash = queue["entry"]["source"]["source_sha256"]
    if archived.digest(raw) != source_hash:
        raise ValueError("Evidence source differs from queue")
    related = set(line for _, line in obs["related_lines"])
    enriched = []
    for candidate in candidates:
        judgment = by_effect[candidate["effect"]]
        evidence = judgment["evidence"]
        for anchor in [candidate["ledger"]["source"], *evidence]:
            if anchor["source_sha256"] != source_hash:
                raise ValueError("Evidence belongs to a different source")
            related.update(range(anchor["start_line"], anchor["end_line"] + 1))
        hint = dict(assessment=ASSESSMENT[judgment["status"]], reason=judgment["reason"], evidence=evidence)
        enriched.append({**candidate, "static_hint": hint})
    updated = {**obs, "related_lines": [[source_hash[:10], line] for line in sorted(related)],
               "candidates": enriched,
               "analysis_limits": {"truncated": queue["truncated"], "unresolved": queue["unresolved"]}}
    doc = archived.document(raw, source_hash, functions, [obs["entry"][1], *related])
    return dict(question=packet["question"], observations=updated, documents=[doc])


def artifacts():
    baseline = archived.files()  # Recheck registry, scope, source hashes and identities before taking any snippet.
    for name in baseline:
        archived.bind((BASE / name).read_bytes() == baseline[name], "221 input differs: " + name)
    prior = json.loads(baseline["manifest.json"])
    catalog = archived.read(archived.PREVIOUS / "static.json")["catalog"]
    queues = archived.read(archived.QUEUE / "candidates.json")
    reviews_file = archived.QUEUE / "reviews.json"
    reviews = {r["ir_sha256"]: r for r in archived.read(reviews_file)}
    archived.bind(len(reviews) == len(queues), "static review inventory mismatch")
    inventory = json.loads(baseline["inventory.json"])
    old_packets = json.loads(baseline["inputs.json"])
    tasks = {}
    for row, q in zip(inventory, queues, strict=True):
        h = row["sha256"]
        packet = attach_hints(old_packets.get(row["task"]), q, reviews.pop(q["ir_sha256"]),
                              (archived.ROOT / row["source"]).read_bytes(), catalog[h]["functions"])
        if packet is None:
            continue
        key = archived.digest(archived.encode(packet))[:20]
        archived.bind(key not in tasks, "Duplicate task")
        tasks[key] = packet
        row["task"] = key
    archived.bind(not reviews and len(tasks) == prior["max_turns"], "Nonempty entries must all reach Taint")
    prompt = baseline["prompt.txt"] + GUIDANCE.encode()
    inputs, inventory_bytes = archived.encode(dict(sorted(tasks.items()))), archived.encode(inventory)
    manifest = dict(experiment=222, registry_version=prior["registry_version"], registry_sha256=prior["registry_sha256"],
                    sources="沿用实验 221 所核验的 220 冻结样本与源码 SHA-256，稳定入口身份见 inventory.json。",
                    question="直接扣款的静态取证和初判能否完整交给 Taint，最终裁决是否仅来自对应模型回执？",
                    budget="离线接线验证零模型回合；实际终审沿用每非空入口一个独立回合。",
                    evaluation="检查全部候选覆盖、证据行与回执绑定。当前验证不测新语义准确率。",
                    baseline_manifest_sha256=archived.digest(baseline["manifest.json"]),
                    reviews_sha256=archived.digest(reviews_file.read_bytes()),
                    model=prior["model"], effort=prior["effort"], max_output_tokens=prior["max_output_tokens"],
                    max_turns=len(tasks), prompt_sha256=archived.digest(prompt), tasks_sha256=archived.digest(inputs),
                    inventory_sha256=archived.digest(inventory_bytes))
    return {"inputs.json": inputs, "inventory.json": inventory_bytes, "manifest.json": archived.encode(manifest),
            "prompt.txt": prompt}


def prepare(*, create=False):
    for name, data in artifacts().items():
        path = HERE / name
        if create and not path.exists():
            with NamedTemporaryFile(dir=HERE) as temp:
                temp.write(data)
                temp.flush()
                try:
                    os.link(temp.name, path)
                except FileExistsError:
                    pass
        if path.read_bytes() != data:
            raise ValueError("Frozen input differs: " + name)


def local_module(path):
    # The original reviewer and receipt reader use a module-local experiment directory.
    spec = spec_from_file_location("debit_222_" + path.stem, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    module.HERE = HERE
    return module


def entry_results():
    manifest = archived.read(HERE / "manifest.json")
    inputs = archived.read(HERE / "inputs.json")
    reader = local_module(BASE / "score.py")
    results = []
    for row in archived.read(HERE / "inventory.json"):
        task = row["task"]
        state, verdict, explanation = "no_candidate", None, None
        if task is not None:
            state = "awaiting_taint"
            if (HERE / "receipts" / (task + ".json")).is_file():
                try:
                    state, reply, outside = reader.receipt(task, inputs[task], manifest)
                    if outside:
                        raise ValueError(f"Taint cited lines outside the packet: {outside}")
                    if reply:
                        state, verdict, explanation = "completed", reply["verdict"], reply
                except (KeyError, TypeError, ValueError) as exc:
                    state, explanation = "invalid_receipt", {"error": str(exc)}
        results.append(dict(**row, state=state, final_verdict=verdict, taint_response=explanation))
    return results


def dispatch(workers):
    sys.path.insert(0, str(archived.TRANSPORT.parent))
    transport = local_module(archived.TRANSPORT)
    saved = sys.argv
    try:
        sys.argv = [str(archived.TRANSPORT), "--workers", str(workers)]
        transport.main()
    finally:
        sys.argv = saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "verify", "results", "run"))
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=1)
    args = parser.parse_args()
    prepare(create=args.command in ("prepare", "run"))
    if args.command == "run":
        try:
            dispatch(args.workers)
        finally:
            print(json.dumps(entry_results(), ensure_ascii=False, indent=2))
    elif args.command == "results":
        print(json.dumps(entry_results(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

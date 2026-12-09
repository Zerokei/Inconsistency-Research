"""Build both prompt arms from archived candidates. Evaluation references never enter a packet."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
from tempfile import TemporaryDirectory

from cohort import HERE, ROOT, DEBIT, PREVIOUS, order_cohort, read, encode, digest, bind, freeze
from prepare_batch import document

sys.path.insert(0, str(HERE.parent / "219-ir-authorization"))
from detect import Detector, ORDER, anchor, describe, parameter, same, zero

SPECIAL = HERE / "order-specialist"
PARENT = HERE.parent / "89-delegated-payer-trust"
SCORE_QUESTION = HERE.parent / "84-family-taint-replay/questions.json"


def order_packet(row, analysis, functions):
    if analysis["state"] != "compiled":
        return dict(state=analysis["state"], compiler=analysis["version"], candidates=[]), None
    ir = analysis["ir"]
    det = Detector(ir)
    bind(ir["entry"]["evidence"]["start_line"] == row["line"], "entry at a different source position")
    related, candidates, self_pulls = set(), [], 0
    for e in ir["effects"]:
        if (e["kind"] != "asset_transfer_intent" or not det.is_delegated_pull(e) or
                not same(e["operator"], det.host) or zero(e.get("amount"))):
            continue
        payer = e["from"]
        if same(payer, det.caller) or same(payer, det.host):
            self_pulls += 1
            continue
        if not parameter(payer):
            continue
        det.debit(e, payer, ORDER)
        hint = det.facts[-1]
        guards = det.guards(e["conditions"])
        signatures = []
        for signer, (guard, fid) in det.signature_checks(guards):
            recovery = det.frames[fid]
            signatures.append(dict(expected_signer=describe(signer), digest=describe(recovery["arguments"][0]),
                                   signature_arguments=[describe(a) for a in recovery["arguments"][1:]],
                                   recovery=anchor(recovery), check=anchor(det.conditions[guard])))
        path = [dict(call=f["declaration"]["signature"] if f["declaration"] else f["kind"],
                     line=anchor(f)["start_line"]) for f in (det.frames[fid] for fid in e["path"])]
        conditions = sorted({(det.conditions[c]["kind"], anchor(det.conditions[c])["start_line"]) for c in guards})
        roles = {k: describe(v) for k, v in dict(caller=det.caller, payer=payer, operator=e["operator"],
                  asset=e["asset"], receiver=e["to"], amount=e["amount"]).items()}
        evidence = sorted({p["line"] for p in path} | {anchor(e)["start_line"]} |
                          {line for _, line in conditions} | {ref["start_line"] for ref in hint["evidence"]})
        related.update(evidence)
        candidates.append(dict(kind=ORDER, effect=e["id"], source=anchor(e), roles=roles, path=path,
                               payer_parameter_indices=[p["index"] for p in ir["parameters"] if p["id"] in payer["origins"]],
                               conditions=conditions, signer_checks=signatures,
                               static_hint=dict(assessment=hint["status"], reason=hint["reason"], evidence=hint["evidence"])))
    limits = dict(truncated=det.truncated, unresolved=dict(sorted(Counter(r["reason"] for r in ir["unresolved"]).items())))
    static = dict(state="queued" if candidates else "no_candidate", compiler=analysis["compiler"], candidates=candidates,
                  self_pulls=self_pulls, analysis_limits=limits)
    if not candidates:
        return static, None
    h = row["sha256"]
    raw = (ROOT / row["source"]).read_bytes()
    obs = dict(entry=[h[:10], row["line"], ir["entry"]["signature"]], related_lines=[[h[:10], n] for n in sorted(related)],
               candidates=candidates, analysis_limits=limits)
    return static, dict(observations=obs, documents=[document(raw, h, functions, [row["line"], *related])])


def artifacts(directory):
    order = order_cohort()
    bind(encode(order) == (HERE / "order-cohort.json").read_bytes(), "order scope changed")
    catalog = read(PREVIOUS / "static.json")["catalog"]
    questions = read(SCORE_QUESTION)
    generic_q = (HERE / "question.txt").read_text().strip()
    generic, dedicated, inventory, summaries = {}, {}, [], []
    def insert(tasks, question, packet):
        task = dict(question=question, observations=packet["observations"], documents=packet["documents"])
        key = digest(encode(task))[:20]
        bind(key not in tasks, "duplicate request")
        tasks[key] = task
        return key
    base = read(DEBIT / "manifest.json")
    packets = read(DEBIT / "inputs.json")
    for file, key in [("inputs.json", "tasks_sha256"), ("inventory.json", "inventory_sha256")]:
        bind(digest((DEBIT / file).read_bytes()) == base[key], "changed 222 " + file)
    for entry in read(DEBIT / "inventory.json"):
        bind(digest((ROOT / entry["source"]).read_bytes()) == entry["sha256"], "changed debit source")
        old = entry["task"]
        key = insert(generic, generic_q, packets[old]) if old else None
        inventory.append({**entry, "family":"debit", "state":"queued" if key else "no_candidate",
                          "task":key, "prior_task":old})
    for entry in order:
        h, line = entry["sha256"], entry["line"]
        analysis = read(directory / f"{h}-{line}.json")
        static, packet = order_packet(entry, analysis, catalog[h]["functions"])
        summaries.append({**entry, **static})
        key = insert(generic, generic_q, packet) if packet else None
        alt = insert(dedicated, questions["order"], packet) if packet else None
        inventory.append({**entry, "family":"order", "task":key, "specialist_task":alt, "state":static["state"],
                          "candidate_count":len(static["candidates"])})
    common = dict(experiment=223, registry_version=base["registry_version"], registry_sha256=base["registry_sha256"],
                  scope="All 18 exp220 entries and all 26 exp89 order entries plus the five exp70 controls, deduplicated by source and line.",
                  evaluation="Frozen GT root, payer and entry. Report static misses, uncompiled sources, valid Taint receipts, controls, unresolved and unknown alerts separately. No holdout.",
                  budget="At most one tool-free call per queued entry per prompt. Reuse 222 only for the dedicated debit arm.",
                  model=base["model"], effort=base["effort"], max_output_tokens=base["max_output_tokens"])
    files = {HERE / "order-static.json":encode(summaries), HERE / "inventory.json":encode(inventory),
             SPECIAL / "prompt.txt":(PARENT / "prompt.txt").read_bytes()}
    for folder, tasks in [(HERE, generic), (SPECIAL, dedicated)]:
        inp = encode(dict(sorted(tasks.items())))
        prompt = files.get(folder / "prompt.txt") or (folder / "prompt.txt").read_bytes()
        files[folder / "inputs.json"] = inp
        files[folder / "manifest.json"] = encode(dict(**common, max_turns=len(tasks), prompt_sha256=digest(prompt),
            tasks_sha256=digest(inp), inventory_sha256=digest(encode(inventory)), order_cohort_sha256=digest(encode(order)),
            order_static_sha256=digest(encode(summaries)), debit_manifest_sha256=digest((DEBIT / "manifest.json").read_bytes()),
            arm="generic" if folder == HERE else "order-specialist"))
    return files


def replay(directory):
    hashes = sorted({r["sha256"] for r in order_cohort()})
    def run(h):
        subprocess.run(["node", str(HERE / "extract.cjs"), h, str(directory)], check=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(run, hashes))


if __name__ == "__main__":
    from pathlib import Path
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--freeze", action="store_true")
    cli.add_argument("--ir-dir", type=Path, help="use a previously generated IR directory for development")
    args = cli.parse_args()
    with TemporaryDirectory() as temp:
        directory = args.ir_dir or Path(temp)
        if not args.ir_dir:
            replay(directory)
        for path, raw in artifacts(directory).items():
            if args.freeze:
                path.parent.mkdir(exist_ok=True)
                freeze(path, raw)
            else:
                bind(path.read_bytes() == raw, str(path))
    print("Verified frozen cohort, static results, and both prompt arms.")

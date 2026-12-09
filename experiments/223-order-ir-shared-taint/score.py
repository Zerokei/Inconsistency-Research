"""Read-only paired evaluation. Deliberately separate target matching from packet construction."""
import argparse
from collections import Counter, defaultdict

from cohort import HERE, OLD, DEBIT, PREVIOUS, read, encode, digest, bind, freeze
from run import module

SPECIAL = HERE / "order-specialist"
READER = HERE.parent / "221-debit-taint/score.py"


def static_matches(row, reference):
    def matches(c, effect):
        index, _, field = effect["payer_path"].lstrip("#").partition(".")
        if not index.isdecimal() or c["payer_parameter_indices"] != [int(index)]:
            return False
        payer = c["roles"]["payer"]
        if payer.get("origin_precision") == "conservative":
            return False
        if field:
            if payer["kind"] != "member" or payer["text"].partition(".")[2] != field:
                return False
        elif payer["kind"] != "entry_parameter":
            return False
        return effect["site_line"] in [c["source"]["start_line"], *(p["line"] for p in c["path"])]
    return [any(matches(c, e) for c in row["candidates"]) for e in reference["effects"]]


def responses(folder, rows, field):
    inputs = read(folder / "inputs.json")
    manifest = read(folder / "manifest.json")
    bind(digest((folder / "inputs.json").read_bytes()) == manifest["tasks_sha256"], "inputs hash")
    bind(digest((folder / "prompt.txt").read_bytes()) == manifest["prompt_sha256"], "prompt hash")
    bind(set(inputs) == {r[field] for r in rows if r.get(field)}, "request population")
    reader = module(READER, "archived_order_score")
    reader.HERE = folder
    result = {}
    for key, packet in inputs.items():
        if not (folder / "receipts" / (key + ".json")).exists():
            result[key] = dict(state="awaiting", verdict=None)
            continue
        state, reply, outside = reader.receipt(key, packet, manifest)
        if reply and (outside or not reply["source_lines"]):
            result[key] = dict(state="citation_failure", verdict=None, reply=reply, outside=outside)
        else:
            result[key] = dict(state="completed" if reply else state, verdict=reply.get("verdict"), reply=reply)
    return result


def rows_for_review():
    inv = read(HERE / "inventory.json")
    static = {(r["sha256"], r["line"]): r for r in read(HERE / "order-static.json")}
    oracle = read(OLD / "oracle.json")
    references = {(r["source"]["sha256"], r["entry"]["definition_line"]): r for r in oracle["cases"] + oracle["controls"]}
    generic = responses(HERE, inv, "task")
    specialist = responses(SPECIAL, [r for r in inv if r["family"] == "order"], "specialist_task")
    notes = read(HERE / "adjudications.json") if (HERE / "adjudications.json").exists() else {}
    output = []
    for entry, d in zip(inv[:18], read(DEBIT / "results.json")["rows"], strict=True):
        bind(entry["prior_task"] == d["task"] and entry["host"] == d["host"] and
             entry["signature"].split("(")[0] == d["entry"], "222 reference mismatch")
        output.append(dict(family="debit", name=d["host"]+"."+d["entry"], kind="gt" if d["role"]=="gt" else
                           "boundary" if d["role"]=="upstream" else "control", gt=d["id"] if d["role"]=="gt" else None,
                           static_match=bool(entry["task"]), checks=None, static_state=entry["state"],
                           generic_task=entry["task"], specialist_task=d["task"], generic=generic.get(entry["task"]),
                           specialist=dict(state="completed", verdict=d["verdict"], judgment=d.get("adjudication"))
                           if d["task"] else None))
    for entry in inv[18:]:
        k = (entry["sha256"], entry["line"])
        ref = references.get(k)
        kind = "other"
        if ref:
            kind = "gt" if ref["id"].startswith("gt-") else "boundary" if ref["id"].startswith("scope-") else "control"
        checks = static_matches(static[k], ref) if ref and kind in ("gt","control") else None
        output.append(dict(family="order", name=entry["host"]+"."+entry["function"], kind=kind,
                           gt=ref.get("mechanism_id") if kind=="gt" else None, source=entry["source"], line=entry["line"],
                           static_match=all(checks) if checks else None, checks=checks, static_state=entry["state"],
                           generic_task=entry["task"], specialist_task=entry["specialist_task"], generic=generic.get(entry["task"]),
                           specialist=specialist.get(entry["specialist_task"])))
    for r in output:
        for arm in ("generic", "specialist"):
            record = r[arm]
            if not record or record.get("verdict") != "confirmed" or (arm=="specialist" and r["family"]=="debit"):
                continue
            key = r[arm+"_task"]
            record["judgment"] = notes.get(key, {}).get("judgment", "pending")
            if key in notes:
                bind(notes[key].get("rationale") and record["judgment"] in
                     ("target","false_positive","other_tp","pending"), "alert classification")
                bind(record["judgment"] != "target" or (r["kind"]=="gt" and r["static_match"]), "root not in cohort")
    seen = {r[a+"_task"] for r in output for a in ("generic","specialist") if r[a] and r[a]["verdict"]=="confirmed"}
    bind(set(notes) <= seen, "unexpected adjudication")
    return output


def summarize(rows, arm):
    counts, controls, mechanisms = Counter(), Counter(), defaultdict(list)
    for r in rows:
        record = r[arm] or {}
        result = record.get("verdict") or record.get("state") or r["static_state"]
        judgment = record.get("judgment")
        if r["kind"] == "gt":
            hit = judgment == "target"
            mechanisms[r["gt"]].append(hit)
            counts["TP" if hit else "FN"] += 1
        if r["kind"] == "control":
            controls[result] += 1
        if record.get("verdict") == "confirmed":
            counts[judgment] += 1
    return dict(entries=dict(counts), control_states=dict(controls),
                mechanism_hits=sorted(k for k, v in mechanisms.items() if all(v)),
                mechanisms=len(mechanisms), valid_receipts=sum((r[arm] or {}).get("state")=="completed" for r in rows))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--freeze", action="store_true")
    cli.add_argument("--inspect",action="store_true",help="also print all replies for root-level adjudication")
    args = cli.parse_args()
    rows = rows_for_review()
    summary = {f:{a:summarize([r for r in rows if r["family"]==f], a) for a in ("generic","specialist")}
               for f in ("debit","order")}
    if args.inspect:
        for r in rows:
            print(r["family"], r["kind"], r["gt"], r["name"], r["static_match"])
            for arm in ("generic","specialist"):
                if r[arm]:
                    print(arm, r[arm+"_task"], r[arm].get("verdict"), r[arm].get("reply"))
    if args.freeze or (HERE / "results.json").exists():
        bind(not any(r[a] and r[a]["state"] in ("awaiting","started") for r in rows for a in ("generic","specialist")), "unfinished run")
        required = {r[a+"_task"] for r in rows for a in ("generic","specialist") if (r[a] or {}).get("verdict")=="confirmed"
                    and (r["family"],a)!=("debit","specialist")}
        bind(required == set(read(HERE / "adjudications.json")), "missing post-run review")
        payload = encode(dict(summary=summary, entries=rows))
        if args.freeze:
            freeze(HERE / "results.json", payload)
        else:
            bind((HERE / "results.json").read_bytes() == payload, "scores changed")
    print(summary)

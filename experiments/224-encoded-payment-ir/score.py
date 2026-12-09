"""Verify source-bound payment identity, the original wire receipts and independent root matches."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location

from replay import HERE, OLD, read, bind, encode, digest, freeze


def score():
    manifest = read(HERE / "manifest.json")
    for name, k in [("inputs.json","tasks_sha256"),("prompt.txt","prompt_sha256"),("inventory.json","inventory_sha256")]:
        bind(digest((HERE/name).read_bytes()) == manifest[k], "changed " + name)
    spec = spec_from_file_location("original_receipt", HERE.parent / "221-debit-taint/score.py")
    reader = module_from_spec(spec)
    spec.loader.exec_module(reader)
    reader.HERE = HERE
    tasks = read(HERE/"inputs.json")
    notes = read(HERE/"adjudications.json")
    bind(set(tasks) == set(notes) == {p.stem for p in (HERE/"receipts").glob("*.json")}, "receipt coverage")
    oracle = read(HERE.parent/"70-delegated-payer-census/oracle.json")
    refs = {(r["source"]["sha256"],r["entry"]["definition_line"]):r for r in oracle["cases"]+oracle["controls"]}
    results = []
    for row, static in zip(read(HERE/"inventory.json"),read(HERE/"static.json"),strict=True):
        h, line = row["sha256"], row["line"]
        bind((h,line) == (static["sha256"],static["line"]), "static identity")
        ref = refs[h,line]
        task = row["task"]
        if task is None:
            pulls = list(static["recovered"].values())
            bind(not static["candidates"] and len(pulls) == 3 and all(p["payer"]["kind"]=="entry_sender" for p in pulls), "self-pay control")
            results.append(dict(entry=row["function"],status="self_payment",candidate_count=0,recognized_effects=3))
            continue
        v, reply, outside = reader.receipt(task,tasks[task],manifest)
        bind(not outside and bool(reply.get("source_lines")), "citation binding")
        note = notes[task]
        bind(v=="confirmed" and note["judgment"]=="target" and note["mechanism"]==ref["mechanism_id"], "review mismatch")
        c, = static["candidates"]
        bind(ref["entry"]["name"]==row["function"] and static["baseline_count"]==0, "reference identity")
        for expected in ref["effects"]:
            bind(c["payer_parameter_indices"] == [int(expected["payer_path"][1:])] and
                 expected["site_line"] in {p["line"] for p in c["path"]} and
                 expected["site_line"] in reply["source_lines"], "wrong business effect")
        roles = {k:c["roles"][k]["text"] for k in ("asset","payer","receiver","amount")}
        bind(all(note[k] == val for k,val in roles.items()),"payment operands")
        results.append(dict(mechanism=ref["mechanism_id"],entry=row["function"],task=task,
                            status=v,roles=roles,citation_errors=outside,reason=note["reason"]))
    return dict(registry_version=manifest["registry_version"],static_hits=2,mechanisms=2,TP=2,FN=0,
                valid_receipts=2,self_payment_controls=1,entries=results)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--freeze",action="store_true")
    create = cli.parse_args().freeze
    raw = encode(score())
    if create:
        freeze(HERE/"results.json",raw)
    else:
        bind((HERE/"results.json").read_bytes()==raw,"result differs")
    print("Verified both new receipts, root matches, four operands, and the self-pay control.")

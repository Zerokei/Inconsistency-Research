"""Freeze, verify, or send anonymous local conditions from the fixed post-SMT sample."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
BENCHMARK = HERE.parent / "72-decision-local-properties"
TRANSPORT = BENCHMARK / "evidence-options-v4"
CONFIG = json.loads((HERE / "question.json").read_bytes())
ORDERS = ("forward", "reverse")
VOCABULARY = set(
    "caller self state arg const key not and or eq ne lt gt le ge opaque read cast_address "
    "address address_bool_map bool number other zero one true false".split()
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def check_term(term):
    for part in term:
        if isinstance(part, list):
            check_term(part)
        elif type(part) is int and 0 < part <= 100:
            continue
        elif not isinstance(part, str) or part not in VOCABULARY:
            raise ValueError("Unexpected token in outbound typed expression")


def build():
    data = json.loads((HERE / "inputs.json").read_bytes())
    reference = json.loads((HERE / "reference.json").read_bytes())
    real = {check["packet"] for row in data["routes"] for check in row["checks"]}
    if {key[:12] for key in real} != set(reference["real"]) or set(data["controls"]) != set(reference["controls"]):
        raise ValueError("Local reference does not cover all property items")
    packets = {packet["id"]: packet for packet in data["packets"]}
    if set(packets) != real | set(data["controls"].values()) or len(packets) > CONFIG["max_packets"]:
        raise ValueError("Unexpected packet population")
    source_inputs = {
        "source_snapshot": data["static_registry"], "compilation_snapshot": data["compilation_registry"],
        "smt_result_sha256": data["parent_sha256"],
        "paths": len(data["routes"]), "projects_scanned": 94,
        "projects_with_paths": len({r["project"] for r in data["routes"]}),
    }
    bodies = {}
    for order in ORDERS:
        choices = CONFIG["choices"] if order == "forward" else CONFIG["choices"][::-1]
        for key, packet in packets.items():
            term = packet["term"]
            check_term(term)
            expression = json.dumps(term, ensure_ascii=True, separators=(",", ":"))
            if key != digest(expression.encode()):
                raise ValueError("Expression hash differs")
            name = f"{key[:16]}-{order}"
            bodies[name] = {
                "model": CONFIG["model"], "input": expression,
                "questions": [{"type": "choice", "name": "caller_gate", "instructions": CONFIG["instructions"],
                               "choices": [{"value": value} for value in choices]}],
            }
    if len(bodies) != 2 * len(packets) or len(bodies) > CONFIG["max_requests"]:
        raise ValueError("Request identity or budget mismatch")
    files = [HERE / s for s in ("PROTOCOL.md", "conditions.cjs", "prepare.cjs", "question.json",
                                 "controls.json", "reference.json", "inputs.json", "trial.py", "score.py")]
    files += [TRANSPORT / "retest.py", BENCHMARK / "run.py"]
    manifest = {
        "experiment": 76, "question": "Can a bounded model recognize a required immediate caller relation and reduce post-SMT review?",
        "model": CONFIG["model"], "endpoint": CONFIG["endpoint"], **source_inputs,
        "budget": {"real_unique": len(real), "control_items": len(data["controls"]),
                   "distinct_total": len(packets), "requests": len(bodies), "questions_per_request": 1,
                   "concurrency": 1, "semantic_retries": 0, "promotion_probability_each_order": CONFIG["threshold"]},
        "files": {p.relative_to(HERE.parent).as_posix(): digest(p.read_bytes()) for p in files},
        "requests": {name: digest(encoded(body)) for name, body in bodies.items()},
    }
    return manifest, bodies


def frozen(name, data, create):
    path = HERE / name
    if create and not path.exists():
        with path.open("xb") as output:
            output.write(data)
    if path.read_bytes() != data:
        raise ValueError(f"Frozen file differs: {name}")


def run(mode):
    manifest, bodies = build()
    frozen("requests.json", encoded(bodies), mode == "freeze")
    frozen("manifest.json", encoded(manifest), mode == "freeze")
    if mode != "run":
        print(json.dumps(manifest["budget"]))
        return
    sys.path.insert(0, str(TRANSPORT))
    from retest import submit
    start = time.monotonic()
    requests = {name: encoded(body) for name, body in bodies.items()}
    submit(requests, response_dir=HERE / "responses", expected_answers=1)
    print(f"Verified {len(requests)} response receipts in {time.monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "check", "run"))
    run(parser.parse_args().mode)

"""Change only the rendering of each frozen, anonymous Boolean expression."""
import argparse
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import trial


TYPES = {"address": "address", "address_bool_map": "mapping(address => bool)",
         "bool": "bool", "number": "uint256", "other": "value"}
OPS = {"and": "&&", "or": "||", "eq": "==", "ne": "!=", "le": "<=", "ge": ">=", "lt": "<", "gt": ">"}


def infix(term):
    declarations = {"address caller = msg.sender;": None}

    def expression(t):
        tag, *args = t
        if tag in OPS:
            return "(" + f" {OPS[tag]} ".join(expression(a) for a in args) + ")"
        if tag == "not":
            return "!(" + expression(args[0]) + ")"
        if tag == "key":
            return expression(args[0]) + "[" + expression(args[1]) + "]"
        if tag == "caller":
            return "caller"
        if tag == "self":
            return "address(this)"
        if tag in ("state", "arg"):
            tname, index = args
            name = f"{tag}_{tname}_{index}"
            declarations[f"{'storage' if tag == 'state' else 'parameter'} {TYPES[tname]} {name};"] = None
            return name
        if tag == "read":
            tname, index, *operands = args
            name = f"read_{tname}_{index}"
            declarations[f"read {name}(...) returns ({TYPES[tname]}); // implementation not shown"] = None
            return f"{name}(" + ", ".join(expression(a) for a in operands) + ")"
        raise ValueError(f"Unsupported frozen expression operator: {tag}")

    condition = expression(term)
    return "\n".join([*declarations, f"require({condition});"])


def build():
    parent, original = trial.build()
    trial.frozen("manifest.json", trial.encoded(parent), False)
    trial.frozen("requests.json", trial.encoded(original), False)
    bodies = {k: {**v, "input": infix(json.loads(v["input"]))} for k, v in original.items()}
    assert all({k: v for k, v in body.items() if k != "input"} ==
               {k: v for k, v in original[name].items() if k != "input"} for name, body in bodies.items())
    manifest = {
        "experiment": 76, "arm": "infix", "parent_manifest_sha256": trial.digest(trial.encoded(parent)),
        "observed_before_design": trial.digest((HERE.parent / "results.json").read_bytes()),
        "files": {name: trial.digest((HERE / name).read_bytes()) for name in ("PROTOCOL.md", "run_infix.py", "compare.py")},
        "model": parent["model"], "endpoint": parent["endpoint"], "budget": parent["budget"],
        "requests": {k: trial.digest(trial.encoded(v)) for k, v in bodies.items()},
    }
    return manifest, bodies


def freeze_or_check(name, content, create):
    path = HERE / name
    data = trial.encoded(content)
    if create and not path.exists():
        with path.open("xb") as output:
            output.write(data)
    if path.read_bytes() != data:
        raise ValueError(f"Frozen representation differs: {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "check", "run"))
    mode = parser.parse_args().mode
    plan, requests = build()
    freeze_or_check("manifest.json", plan, mode == "freeze")
    freeze_or_check("requests.json", requests, mode == "freeze")
    if mode == "run":
        sys.path.insert(0, str(trial.TRANSPORT))
        from retest import submit
        start = time.monotonic()
        submit({k: trial.encoded(v) for k, v in requests.items()}, response_dir=HERE / "responses", expected_answers=1)
        print(f"Verified {len(requests)} response receipts in {time.monotonic() - start:.2f}s")
    else:
        print(f"Verified {len(requests)} requests with identical questions and choice order.")

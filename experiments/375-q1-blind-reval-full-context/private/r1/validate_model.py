"""Check model structure and evidence locations without importing a solver."""

import argparse
import json
import re
from pathlib import Path


def need(condition, message):
    if not condition:
        raise ValueError(message)


def input_file(root, name):
    relative = Path(name)
    need(not relative.is_absolute() and ".." not in relative.parts, f"invalid input path: {name}")
    path = (root / relative).resolve()
    need(path.is_relative_to(root) and path.is_file(), f"missing input: {name}")
    return path


def source(root, reference, lengths):
    name, _, span = reference.rpartition(":")
    match = re.fullmatch(r"L?(\d+)(?:[-–]L?(\d+))?", span)
    need(name.endswith(".sol") and match, f"invalid source reference: {reference}")
    if name not in lengths:
        lengths[name] = len(input_file(root, name).read_bytes().splitlines())
    start, end = int(match[1]), int(match[2] or match[1])
    need(1 <= start <= end <= lengths[name], f"invalid span: {reference}")


def state_source(root, reference):
    name, sep, pointer = reference.partition("#")
    path = input_file(root, name)
    if sep and pointer:
        need(pointer.startswith("/"), f"invalid JSON pointer: {reference}")
        value = json.loads(path.read_text())
        for part in pointer[1:].split("/"):
            key = part.replace("~1", "/").replace("~0", "~")
            if isinstance(value, list):
                need(re.fullmatch(r"0|[1-9]\d*", key), f"invalid array index: {reference}")
                value = value[int(key)]
            else:
                need(isinstance(value, dict), f"invalid state location: {reference}")
                value = value[key]


def check_fact_links(item, origins):
    facts = {}
    for index, (value, origin) in enumerate(zip(item["facts"], origins)):
        is_terms = value["kind"] in {"onchain_commitment", "signature"}
        local_id = value.get("evidence_id" if is_terms else "edge_id", f"fact{index}")
        key = f"{origin['frame']}.{local_id}"
        need(key not in facts, f"duplicate fact ID: {key}")
        facts[key] = (value["kind"], origin["source_ref"])
    for origin in origins:
        if "target" in origin:
            need(origin["target"] in facts, "unknown target fact")
        for path in origin.get("counter_edge_paths", []):
            need(isinstance(path, list) and 1 <= len(path) <= 2, "invalid payment path")
            need(all(key in facts for key in path), "unknown payment fact")
    roles = {"public_trigger": "onchain_commitment", "erc721_custody_debit": "custody_deduct",
             "erc721_delivery": "nft_transfer_from"}
    for key, receipt in item.get("custody_receipts", {}).items():
        need(receipt["role"] in roles, "unknown custody role")
        need(facts.get(key) == (roles[receipt["role"]], receipt["source_ref"]), "unbound custody evidence")
        need(isinstance(receipt["occurrence"], str) and receipt["occurrence"].strip(), "missing occurrence")


def check_path(root, item, lengths):
    status = item["extraction_status"]
    need(status in {"completed", "incomplete"}, "unknown extraction status")
    if status == "incomplete":
        need(isinstance(item.get("notes"), str) and item["notes"].strip(), "describe missing evidence")
        if "execution_context" not in item:
            need(not item.get("facts") and not item.get("path_constraints"), "unlocated facts or guards")
            return
    ctx = item["execution_context"]
    stack, seen = [], set()
    for frame in ctx["frames"]:
        key, kind, parent = frame["id"], frame["kind"], frame.get("parent")
        need(isinstance(key, str) and key and key not in seen, "missing or duplicate frame ID")
        if not seen:
            need(kind == "ENTRY" and parent is None, "invalid entry frame")
        else:
            need(kind in {"CALL", "DELEGATECALL"} and parent in stack, "invalid call or inactive parent")
            del stack[stack.index(parent) + 1:]
        stack.append(key)
        seen.add(key)
        source(root, frame["source_ref"], lengths)
    need(seen, "missing frames")
    for group in ctx["deployment"].values():
        for read in group.values():
            state_source(root, read["source_ref"])
    for field, group in (("facts", "facts"), ("path_constraints", "constraints")):
        values, origins = item[field], ctx["origins"][group]
        need(isinstance(values, list) and isinstance(origins, list), f"expected arrays for {field}")
        need(len(values) == len(origins), f"missing origin for {field}")
        for value, origin in zip(values, origins):
            need(origin["frame"] in seen, "unknown origin frame")
            ref = origin["source_ref"]
            source(root, ref, lengths)
            need(value.get("source_ref", ref) == ref, "conflicting source locations")
    check_fact_links(item, ctx["origins"]["facts"])


def check(root, model):
    paths = json.loads(model.read_text())["cases"]
    need(isinstance(paths, list) and paths, "empty path list")
    seen, lengths = set(), {}
    for item in paths:
        key = item["case_id"]
        need(isinstance(key, str) and key and key not in seen, "missing or duplicate path ID")
        seen.add(key)
        check_path(root.resolve(), item, lengths)
    return len(paths)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    try:
        print(f"Checked {check(args.root, args.model)} paths")
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        parser.exit(1, f"Invalid model: {error}\n")

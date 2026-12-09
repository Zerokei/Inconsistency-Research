"""Describe one ordinary, typed call under a supplied instance-at-call assumption.

This experiment emits identities and evidence references. It never classifies a
function or transfers an authority predicate between execution frames.
"""
from collections import defaultdict


def entry_role(value, parameters):
    if not value or value.get("imprecise"):
        return None
    if value["k"] == "entry_sender":
        return "caller"
    if value["k"] == "entry_contract":
        return "self"
    origins = value.get("o", [])
    if value["k"] == "entry_parameter" and len(origins) == 1:
        return parameters.get(origins[0])
    return None


def local_parent(frames, index):
    while index and frames[index]["k"] in ("internal", "modifier"):
        index = frames[index]["p"]
    return index == 1 and frames[index]["k"] == "entry"


def frame_links(entries, bind, hashes):
    """entries contains (compiled entry, state declaration table, compact IR)."""
    implementations = defaultdict(list)
    for meta, _, _ in entries:
        if meta["codegen"]:
            implementations[meta["host_file"], meta["host"], meta["signature"]].append(meta)
    links = []
    for entry, fields, ir in entries:
        if not entry["codegen"] or not ir or ir["limits"]["truncated"]:
            continue
        hosts = [h for h in bind["hosts"] if h["source"] == entry["host_file"]
                 and h["contract"] == entry["host"] and h["instance"] == h["code_instance"]
                 and h["sha256"] == hashes.get(h["source"])]
        if not hosts:
            continue
        parameters = {f"parameter:{decl}": f"argument[{i}]" for decl, i, _, _ in ir["params"]}
        values, frames = ir["values"], ir["frames"]
        for effect in ir["effects"]:
            if effect["k"] != "external_call" or effect.get("caught") or effect.get("conditional"):
                continue
            index = effect["f"]
            frame = frames[index]
            if frame["k"] != "external" or not local_parent(frames, frame["p"]) or not frame["n"]:
                continue
            receiver = values[effect["target"]]
            if not receiver or receiver["k"] != "state_read" or receiver.get("imprecise"):
                continue
            declaration = receiver.get("d")
            field = fields.get(str(declaration))
            if not field or field["owner"] != entry["host"] or receiver.get("o") != [f"state:{declaration}"]:
                continue
            sender = entry_role(values[frame["sender"]], parameters)
            if sender != "self":
                continue
            for host in hosts:
                for fact in bind["reads"]:
                    if (fact.get("instance") != host["instance"] or fact.get("status") != "known"
                            or fact.get("kind") not in ("storage", "immutable") or fact["member"] != field["name"]
                            or fact["declaration"] != dict(source=host["source"], contract=field["owner"])):
                        continue
                    code = fact.get("target_code")
                    if not code or fact["target"] != code["instance"] or hashes.get(code["source"]) != code["sha256"]:
                        continue
                    targets = implementations[code["source"], code["contract"], frame["n"]]
                    if len(targets) != 1:
                        continue
                    target, = targets
                    links.append(dict(entry_ir=entry["ir"], entry=entry["signature"], host=host["instance"],
                                      site=effect["at"], frame=index, effect=effect["i"], guards=effect["c"],
                                      entry_exit=frames[1].get("end"), target=fact["target"], target_ir=target["ir"],
                                      method=frame["n"], caller=sender, evidence=fact["evidence"],
                                      member=field["name"], kind=fact["kind"],
                                      arguments=[entry_role(values[i], parameters) for i in frame["args"]]))
    return links

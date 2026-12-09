"""Canonical role-based attribution for a single archived C1 review."""
ROLES = ["forwarder", "asset_holder", "submitter", "downstream", "protocol", "other", "unknown"]


def enum(*choices):
    return {"type": "string", "enum": list(choices)}


def obj(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def array(item):
    return {"type": "array", "items": item}


TEXT = {"type": "string"}
REF = obj(file=TEXT, line={"type": "integer"})
ROLE = enum(*ROLES)
EFFECT = obj(path=TEXT, basis=enum("allowance", "custody", "role", "position_approval", "other"),
             grantor=ROLE, grantee=ROLE, resource_owner=ROLE,
             event=enum("exercise", "grant", "unknown"),
             location=enum("selected_call", "before_call", "other_branch", "other_entry", "unknown"),
             changes_with_function=enum("yes", "no", "unknown"),
             boundary=enum("exceeded", "authorized", "unknown"),
             decision=TEXT, authorization_basis=TEXT, conditions=TEXT,
             event_ref=REF, direction_refs=array(REF), effect_refs=array(REF))
SCHEMA = obj(choice=enum("free", "bound", "unknown"), choice_basis=TEXT, choice_refs=array(REF),
             effects=array(EFFECT), unresolved=TEXT)


def positions(refs):
    return {(r["file"], r["line"]) for r in refs}


def attribute(packet, answer):
    paths = packet["review_paths"]
    valid = {(d["file"], int(line.split()[0])) for d in packet["documents"] for line in d["lines"]}
    choice_refs = positions(answer["choice_refs"])
    scoped_choice = bool(choice_refs) and choice_refs <= valid and bool(answer["choice_basis"].strip())
    findings = []
    for effect in answer["effects"]:
        path = paths.get(effect["path"])
        direction, use = positions(effect["direction_refs"]), positions(effect["effect_refs"])
        basis = effect["basis"]
        grantor, grantee, owner = (effect[k] for k in ("grantor", "grantee", "resource_owner"))
        if basis == "allowance":
            if grantor == owner == "asset_holder" and grantee == "forwarder":
                category = "holder_to_forwarder_allowance"
            elif grantor == owner == "forwarder" and grantee == "downstream":
                category = "forwarder_to_downstream_allowance"
            else:
                category = "other_allowance"
        else:
            category = basis
        reason, disposition = "", "unresolved"
        event_site = positions([effect["event_ref"]])
        if not direction or not use or not (direction | use) <= valid or not event_site <= use:
            reason = "missing_or_unbound_reference"
        elif not effect["authorization_basis"].strip() or not effect["decision"].strip():
            reason = "missing_explanation"
        elif basis == "allowance" and (grantor != owner or "unknown" in (grantor, grantee, owner)):
            reason = "unbound_allowance_parties"
        elif basis == "allowance" and path and any(
            (fact["file"], fact["line"]) in direction and
            ((fact["self_is_owner"] and grantor != "forwarder") or
             (fact["self_is_spender"] and grantee != "forwarder"))
            for fact in path["directional_reads"]
        ):
            reason = "direction_conflicts_with_typed_read"
        elif effect["location"] in {"other_entry", "other_branch"}:
            disposition, reason = "outside", effect["location"]
        elif path and event_site <= positions(path["earlier_entry_calls"]):
            disposition, reason = "independent", "event_precedes_selected_call"
        elif effect["location"] == "before_call" or effect["changes_with_function"] == "no":
            disposition, reason = "independent", "separate_from_function_choice"
        elif path is None or not positions([path["frames"][-1]]) <= use:
            reason = "selected_call_not_cited"
        elif not scoped_choice or answer["choice"] != "free":
            reason = "choice_not_established"
        elif effect["location"] != "selected_call" or effect["changes_with_function"] != "yes":
            reason = "causal_link_unknown"
        elif effect["boundary"] == "authorized":
            disposition, reason = "authorized", "within_scope"
        elif effect["boundary"] == "exceeded" and effect["event"] in {"exercise", "grant"}:
            if basis in {"role", "position_approval"} and grantee == "unknown":
                reason = "unbound_grantee"
            else:
                disposition, reason = "c1", "supported_direction_and_call"
        else:
            reason = "authorization_or_event_unknown"
        findings.append({"category": category, "disposition": disposition, "reason": reason,
                         "grantor": grantor, "grantee": grantee, "resource_owner": owner, "path": effect["path"]})
    # An independent grant can coexist with an unresolved use of existing authority.
    if any(f["disposition"] == "c1" for f in findings):
        verdict = "confirmed"
    elif scoped_choice and answer["choice"] == "bound":
        verdict = "refuted"
    elif (scoped_choice and answer["choice"] == "free" and not answer["unresolved"].strip() and findings and
          all(f["disposition"] == "authorized" for f in findings)):
        verdict = "refuted"
    else:
        verdict = "unresolved"
    return {"verdict": verdict, "findings": findings}

from collections import Counter
from .detect import Detector, ORDER, anchor, describe, parameter, same, zero

def select(ir, compiler):

    det = Detector(ir)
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
    static = dict(state="queued" if candidates else "no_candidate", compiler=compiler, candidates=candidates,
                  self_pulls=self_pulls, analysis_limits=limits)
    return static

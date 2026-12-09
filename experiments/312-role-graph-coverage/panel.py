"""Offline projection of the pinned source paths. Evaluation references are read elsewhere."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREVIOUS = ROOT / "experiments/311-production-role-graphs"
sys.path.insert(0, str(PREVIOUS))
from lowering import Path as SourcePath, term
from solver import judge


def checked_bytes(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Input changed: {path}")
    return data


def exactly_one(items):
    found = list(items)
    if len(found) != 1:
        raise ValueError(f"Expected one matching source operation, found {len(found)}")
    return found[0]


def eq(left, right):
    return term("==", left, right)


class ObservedPath(SourcePath):
    """A later external balance read can observe changes made by an intervening call."""

    def __init__(self, compiler, raw, spec, entry):
        self.epoch = 0
        self.observations = spec.get("external_observations", {})
        super().__init__(compiler, raw, spec, entry)

    def call(self, node):
        value = super().call(node)
        if isinstance(value, tuple) and value[0] == "call":
            if value[1] == self.observations.get("may_change"):
                self.epoch += 1
            if value[1] == self.observations.get("read"):
                return ("observed-at", str(self.epoch), value)
        return value


def analyze_build(build):
    binary = ROOT / build["binary"]
    checked_bytes(binary, build["binary_sha256"])
    source = exactly_one(build["sources"])
    raw = {source["path"]: checked_bytes(ROOT / source["source_path"], source["sha256"]).decode()}
    spec = build["slices"]
    payload = dict(binary=str(binary), version=build["version"], settings=build["settings"],
                   sources={u: {"content": s} for u, s in raw.items()}, retain=spec["bodies"])
    proc = subprocess.run(["node", PREVIOUS / "compile.cjs"], input=json.dumps(payload), text=True,
                          capture_output=True, timeout=90)
    if proc.returncode:
        raise ValueError(proc.stderr[-2200:])
    ast = json.loads(proc.stdout)
    for entry in spec["entries"]:
        path = ObservedPath(ast, raw, spec, entry)
        yield entry, path, raw[source["path"]], source["source_path"]


def selected_calls(path, *symbols):
    return [e for e in path.events if e["kind"] == "call" and e["symbol"] in symbols]


def debit(path, policy, source):
    operation = exactly_one(selected_calls(path, *policy["calls"]))
    holder, actor = operation["args"][0], operation["sender"]
    amount = operation["args"][policy["value_index"]]
    allowed = eq(holder, actor)
    evidence = [operation]
    for check in selected_calls(path, policy.get("checked_sub")):
        # Verify the overload used by .sub(amount, message) in this pinned token.
        body = ("functionsub(uint256a,uint256b,stringmemoryerrorMessage)internalpure"
                "returns(uint256){require(b<=a,errorMessage);returna-b;}")
        if body not in re.sub(r"\s+", "", source) or len(check["args"]) != 2:
            raise ValueError("Unverified checked-subtraction semantics")
        key = ("index", ("index", policy["allowances"], holder), actor)
        consumed = ("call", check["symbol"], check["receiver"], *check["args"])
        writes = [e for e in path.events if e["kind"] == "write" and e["at"] == operation["at"]
                  and e["value"] == consumed]
        write = exactly_one(writes)
        same = term("&&", eq(key, check["receiver"]), eq(key, write["target"]))
        allowed = term("||", allowed, term("&&", same, eq(check["args"][0], amount)))
        evidence += [check, write]
    return allowed, {"holder": holder, "operator": actor}, evidence


def liquidity(path, policy):
    change = exactly_one(e for e in path.events if e["kind"] == "write" and
                         isinstance(e["target"], tuple) and e["target"][0] == "index" and
                         isinstance(e["target"][1], tuple) and e["target"][1][:2] == ("index", policy["ledger"]))
    key = change["target"]
    if change["value"][:2] != ("+", key):
        raise ValueError("Credit and funding operands differ")
    asset, credited, amount = key[2], key[1][2], change["value"][2]
    payments = selected_calls(path, policy["call"])
    if not payments:
        native = eq(asset, "ref[LibAsset.ETHER_ASSETID]")
        paid = eq(("field", "msg", "value"), amount)
        return term("&&", native, paid), {"payer": "caller", "credited": credited, "value": amount}, [change]
    pull = exactly_one(payments)
    token, payer, recipient, value = pull["args"]
    if [token, recipient, value] != [asset, change["at"], amount] or payer != credited:
        raise ValueError("Token pull and credited position do not match")
    return eq(payer, pull["sender"]), {"payer": payer, "credited": credited, "token": token}, [pull, change]


def substitute(term_, replacements):
    if isinstance(term_, tuple):
        return tuple(substitute(t, replacements) for t in term_)
    return replacements.get(term_, term_)


def dispatch(path, policy):
    site = exactly_one(selected_calls(path, policy["call"]))
    target, payload = site["receiver"], site["args"][0]
    if target == payload or not all(isinstance(x, str) and re.fullmatch(r"arg\[\d+\]", x) for x in (target, payload)):
        raise ValueError("Dispatch comparison requires two distinct argument operands")
    # Hold caller, cost and every other request input fixed. Model an ordinary caller
    # outside governance. A second feasible choice of BOTH operation operands is a gap.
    copies = {target: "alternate-target", payload: "alternate-payload"}
    guards = [*path.guards, term("!=", "caller", policy["owner"]), *(substitute(g, copies) for g in path.guards)]
    allowed = term("||", eq(target, copies[target]), eq(payload, copies[payload]))
    return allowed, {"target": target, "payload": payload, "operator": site["at"]}, [site], guards


def assess(path, policy, source):
    kind = policy["kind"]
    guards = path.guards
    if kind == "debit":
        allowed, operands, facts = debit(path, policy, source)
    elif kind == "liquidity":
        allowed, operands, facts = liquidity(path, policy)
    elif kind == "dispatch":
        allowed, operands, facts, guards = dispatch(path, policy)
    else:
        site = exactly_one(selected_calls(path, policy["call"]))
        facts = [site]
        if kind == "wrapper":
            minted_to = site["args"][0]
            operands = {"callback_sender": site["sender"], "asset": policy["asset"], "minted_to": minted_to}
            allowed = term("&&", eq(site["sender"], policy["asset"]), eq(minted_to, "arg[1]"))
        elif kind == "spender":
            designated = tuple(policy["designated"])
            spender = site["args"][0]
            operands = {"spender": spender, "designated": designated}
            allowed = eq(spender, designated)
        else:
            raise ValueError(kind)
    proof = judge(guards, allowed)
    if proof not in ("gap", "bound"):
        raise ValueError("Cannot evaluate this source projection")
    return {"verdict": {"gap": "risk", "bound": "no_risk"}[proof], "operands": operands,
            "guards": guards, "guard_lines": sorted({e["line"] for e in path.events if e["kind"] == "guard"}),
            "obligation": allowed, "evidence_lines": sorted({e["line"] for e in facts})}


def run():
    config = json.loads((HERE / "panel-inputs.json").read_text())
    result = {}
    for build in config["builds"].values():
        for entry, path, source, location in analyze_build(build):
            if entry["id"] in result:
                raise ValueError("Duplicate path")
            checked = assess(path, config["policies"][entry["policy"]], source)
            result[entry["id"]] = {"entry": entry["entry"], "source": location, **checked}
    return result


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))

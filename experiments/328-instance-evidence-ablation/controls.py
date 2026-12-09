"""Compile neutral event-only controls. Named landmarks are used only for evaluation."""
import json
import subprocess
from pathlib import Path

from frames import frame_links

HERE = Path(__file__).resolve().parent


def controls():
    source = (HERE / "Control.sol").read_text()
    results = {}
    for variant in ("original", "renamed"):
        code, field, callee, action, client = source, "primary", "Observer", "note", "Client"
        if variant == "renamed":
            field, callee, action, client = "chosen", "Journal", "record", "Adapter"
            for old, new in (("primary", field), ("Observer", callee), ("note", action),
                             ("Client", client), ("subject", "item"), ("recipient", "tmp")):
                code = code.replace(old, new)
        out = subprocess.run(["node", str(HERE / "control.cjs")], input=code, capture_output=True,
                             text=True, check=True)
        compiled = json.loads(out.stdout)
        entries = [(r["entry"], compiled["state"], r["ir"]) for r in compiled["rows"]]
        h = compiled["source_sha256"]
        src = "Input.sol"
        def host(alias, name):
            return dict(instance=alias, code_instance=alias, source=src, contract=name, sha256=h)
        ref = dict(status="known", instance="a", kind="immutable", member=field,
                   declaration=dict(source=src, contract=client), target="b",
                   target_code=host("b", callee), evidence="control")
        binding = dict(hosts=[host("a", client), host("b", callee)], reads=[ref])
        found = frame_links(entries, binding, {src:h})
        items = [(l["entry"], l["method"], l["caller"], l["arguments"]) for l in found]
        assert all(method == action + "(address)" and caller == "self" for _,method,caller,_ in items)
        roles = {sig:args for sig,_,_,args in items}
        assert len(items) == len(roles)
        assert roles == {"direct(address)":["argument[0]"], "viaLocal(address)":["argument[0]"],
                         "viaHelper(address)":["argument[0]"], "own()":["caller"]}, roles
        assert all(any(r["entry"]["signature"].startswith(name+"(") for r in compiled["rows"])
                   for name in ("alternateField","callerTarget","recover"))
        results[variant] = dict(compiler=compiled["compiler"], source_sha256=h, roles=roles)
    return results

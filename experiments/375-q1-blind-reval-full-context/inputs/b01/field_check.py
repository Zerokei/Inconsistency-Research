"""Check declared fact arguments and condition shapes, without evaluating paths."""
import json
import sys
from pathlib import Path

def require(value, message):
    if not value:
        raise ValueError(message)

def condition(c):
    ops = {"eq": {"lhs", "rhs"}, "neq": {"lhs", "rhs"}, "member": {"list", "key"},
           "and": {"clauses"}, "or": {"clauses"}, "not": {"clause"}, "flag": {"name"}}
    op = c["op"]
    optional = {"expected"} if op == "flag" else set()
    keys = set(c) - {"op"}
    require(ops[op] <= keys <= ops[op] | optional, "invalid condition fields")
    for key, val in c.items():
        if key == "clauses":
            require(isinstance(val, list), "condition list required")
            for item in val:
                condition(item)
        elif key == "clause":
            condition(val)
        elif key == "expected":
            require(type(val) is bool, "boolean required")
        else:
            require(isinstance(val, str) and val, "condition symbol required")

def check(root, model):
    spec = json.loads((root / "field_contract.json").read_text())["facts"]
    items = json.loads(model.read_text())["cases"]
    for item in items:
        ctx = item.get("execution_context")
        if ctx is None:
            continue
        for c in item["path_constraints"]:
            condition(c)
        for f, origin in zip(item["facts"], ctx["origins"]["facts"], strict=True):
            kind = f["kind"]
            fields = spec[kind]
            keys = set(f) - {"kind"}
            required = {k for k, d in fields.items() if d["required"]}
            require(required <= keys <= set(fields), f"invalid {kind} fields")
            for k in keys:
                v = f[k]
                if k == "guard":
                    require(isinstance(v, list), "guard array required")
                    for c in v:
                        condition(c)
                elif k in {"signed_assets", "committed_assets"}:
                    require(isinstance(v, list) and all(isinstance(a, str) for a in v), "assets array required")
                elif fields[k]["type"] == "boolean":
                    require(type(v) is bool, "boolean required")
                elif fields[k]["type"] == "integer":
                    require(type(v) is int, "integer required")
                else:
                    require(isinstance(v, str) or (v is None and fields[k].get("default", "") is None), "symbol required")
            if kind in {"signature", "onchain_commitment", "nft_approval", "allowance_spend"}:
                require("target" in origin, "missing target")
            if kind in {"signature", "onchain_commitment"}:
                require(origin.get("domain") in item["contracts"], "missing instance domain")
                if f.get("signed_price_asset") or f.get("committed_price_asset"):
                    require(origin.get("counter_edge_paths"), "missing counter edges")
    return len(items)

if __name__ == "__main__":
    print("Checked field declarations for", check(Path(sys.argv[1]), Path(sys.argv[2])), "paths")

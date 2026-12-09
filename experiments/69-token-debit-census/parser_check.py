"""Compare declaration identities and entry byte offsets with frozen compiler ASTs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from solidity import parse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREV = HERE.parent / "67-public-substep-frequency"


def check_unit(unit, cache):
    raw = (ROOT / unit["path"]).read_bytes()
    tree = (cache / (unit["sha"] + ".json")).read_bytes()
    assert sha256(raw).hexdigest() == unit["sha"]
    assert sha256(tree).hexdigest() == unit["ast_sha256"]
    contracts = [n for n in json.loads(tree)["nodes"] if n.get("nodeType") == "ContractDefinition"]
    entries = set()
    for c in contracts:
        for f in c["nodes"]:
            if (f.get("nodeType") != "FunctionDefinition" or not f.get("implemented")
                    or f.get("visibility") not in {"public", "external"}
                    or f.get("kind") == "constructor" or f.get("isConstructor")):
                continue
            entries.add((c["name"], int(f["src"].split(":")[0])))

    src = raw.decode()
    parsed = parse(src)["contracts"]
    lexical = {(c["name"], len(src[:f["start_offset"]].encode()))
               for c in parsed for f in c["functions"] if f["kind"] in {"function", "fallback", "receive"}
               and f["has_body"] and f["visibility"] in {"public", "external"}}
    return dict(path=unit["path"], contracts_ast=len(contracts), contracts_lexical=len(parsed),
                contracts_match=sorted(c["name"] for c in parsed) == sorted(c["name"] for c in contracts),
                entries_ast=len(entries), entries_lexical=len(lexical), entry_match=entries == lexical,
                missing=sorted(entries-lexical), extra=sorted(lexical-entries))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--ast-dir", type=Path, required=True, help="AST cache from experiments 66/67")
    cli.add_argument("--rebuild", action="store_true")
    args = cli.parse_args()
    units = json.loads((PREV / "manifest.json").read_bytes())["units"]
    rows = [check_unit(u, args.ast_dir) for u in units if u["active_scope"]]
    output = dict(registry_version=203, scope="experiment 67 frozen active units", unit_count=len(rows),
                  units=rows, entry_matching_units=sum(r["entry_match"] for r in rows),
                  entry_mismatch_units=[r["path"] for r in rows if not r["entry_match"]])
    for field in ("contracts_ast", "contracts_lexical", "entries_ast", "entries_lexical"):
        output[field] = sum(row[field] for row in rows)
    frozen = HERE / "parser_check.json"
    if args.rebuild:
        frozen.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    elif output != json.loads(frozen.read_bytes()):
        raise ValueError("Frozen parser comparison differs")
    print(output["entry_matching_units"], "/", len(rows), "files with identical entry offsets")


if __name__ == "__main__":
    main()

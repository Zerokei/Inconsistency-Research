"""Replay using pinned upstream rule bytes and an unpacked, pinned parser module."""
import argparse
import collections
import hashlib
import json
import platform
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def walk(node, owner=None):
    if isinstance(node, list):
        for child in node:
            yield from walk(child, owner)
    elif isinstance(node, dict):
        if node.get("type") == "ContractDefinition":
            owner = node["name"]
        if node.get("type") == "FunctionDefinition":
            yield owner, node
        for child in node.values():
            yield from walk(child, owner)


def load_rule(source, filename):
    namespace = {}
    exec(compile(source, filename, "exec"), namespace)
    return namespace["identify_access_control"]


def traversal_only(source):
    # Keep the upstream candidate and protection tests byte-for-byte unchanged.
    marker = "    def scan_function(node):\n"
    assert source.count(marker) == 1
    source = source.replace(marker, marker + """        if isinstance(node, list):
            for child in node:
                if isinstance(child, (dict, list)):
                    scan_function(child)
            return
""")
    old = 'node.get("body", {}).get("statements", [])'
    assert source.count(old) == 1
    return source.replace(old, '(node.get("body") or {}).get("statements", [])')


def direct_callee(statement):
    expr = statement.get("expression")
    if not isinstance(expr, dict) or expr.get("type") != "FunctionCall":
        return None
    callee = expr.get("expression") or {}
    return callee.get("memberName") or callee.get("name")


def run(args):
    m = json.loads((HERE / "manifest.json").read_text())
    upstream = args.rule.read_bytes()
    assert sha(upstream) == m["rule_sha256"]
    assert sha(args.parser.read_bytes()) == m["parser_module_sha256"]
    text = upstream.decode().replace("\r\n", "\n")
    original = load_rule(upstream, "upstream_ac.py")
    diagnostic = load_rule(traversal_only(text), "traversal_compatible_ac.py")
    # A synthetic, positive-shaped node checks the diagnostic preserves the name
    # filter, and that its guard predicate still rules out the same candidate.
    stmt = {"type": "ExpressionStatement", "name": "transfer"}
    positive = {"type": "FunctionDefinition", "name": "sentinel", "visibility": "public",
                "body": {"statements": [stmt]}}
    assert diagnostic({"nodes": [positive]}) == ["sentinel"]
    positive["body"]["statements"].append({"type": "IfStatement"})
    assert diagnostic({"nodes": [positive]}) == []

    rows = []
    for record in m["samples"]:
        source = (ROOT / record["source"]).read_bytes()
        assert sha(source) == record["sha256"]
        proc = subprocess.run(["node", HERE / "parse.cjs", args.parser.resolve()],
                              input=source, capture_output=True, check=True)
        tree = json.loads(proc.stdout)
        try:
            original_result = {"output": original(tree)}
        except (AttributeError, TypeError) as err:
            original_result = {"error": type(err).__name__, "message": str(err)}
        selected = diagnostic(tree)
        hits, targets = [], []
        for owner, f in walk(tree):
            if f.get("body") is None:
                continue
            # Same predicate in the same parser representation, one definition at
            # a time, to disambiguate any repeated names in the upstream output.
            chosen = diagnostic(f)
            start = f['loc']['start']['line']
            name = f.get('name')
            if chosen:
                hits.append({"contract": owner, "name": name, "line": start})
            if owner != record["contract"] or name not in record["entries"]:
                continue
            stmts = f['body']['statements']
            targets.append(dict(name=name, line=start, visibility=f['visibility'],
                                statement_types=[s['type'] for s in stmts],
                                statement_names=[s.get('name') for s in stmts],
                                matched=bool(chosen)))
        assert collections.Counter(t['name'] for t in targets) == collections.Counter(record['entries']), (record, targets)
        assert collections.Counter(selected) == collections.Counter(h['name'] for h in hits)
        # A separate representation sensitivity check. Only expose immediate
        # call names, without labelling statements or adding sensitive sinks.
        by_line = {t['line']: t for t in targets}
        adapted_hits = []
        for owner, f in walk(tree):
            if f.get("body") is None:
                continue
            calls = []
            for stmt in f['body']['statements']:
                callee = direct_callee(stmt)
                if callee:
                    stmt.setdefault('name', callee)
                    calls.append(callee)
            chosen = diagnostic(f)
            loc = f['loc']['start']['line']
            if chosen:
                adapted_hits.append(dict(contract=owner, name=f.get('name'), line=loc))
            if loc in by_line and owner == record['contract'] and f.get('name') == by_line[loc]['name']:
                by_line[loc].update(direct_calls=calls, adapted_matched=bool(chosen))
        assert collections.Counter(diagnostic(tree)) == collections.Counter(h['name'] for h in adapted_hits)
        rows.append(dict(id=record['id'], original=original_result, diagnostic_candidates=hits,
                         adapted_candidates=adapted_hits, targets=targets))
    result = dict(python=platform.python_version(),node=subprocess.check_output(['node','--version'],text=True).strip(),rows=rows)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument('rule', type=Path, help='author AC rule, exact bytes')
    cli.add_argument('parser', type=Path, help='package/dist/index.cjs.js from the pinned tarball')
    cli.add_argument('output', type=Path)
    run(cli.parse_args())

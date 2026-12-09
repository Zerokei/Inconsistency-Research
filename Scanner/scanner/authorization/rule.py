"""Binary risk for each decision on one abstract path. Accept only the graph on stdin."""
import json
import subprocess
import sys

if __package__:
    from .relations import SCHEMA, authorized_bounds, check_graph
else:  # Also support replaying an exported graph with this file on stdin.
    from relations import SCHEMA, authorized_bounds, check_graph


def syscall(op, args):
    return f"({op} {' '.join(args)})" if args else op


def conjunction(items):
    return syscall("and", items) if items else "true"


def disjunction(items):
    return syscall("or", items) if items else "false"


def classify(g):
    if set(g) != {"schema", "terms", "path", "nodes", "edges"} or g["schema"] != SCHEMA:
        raise ValueError("Unexpected graph fields")
    lines = ["(set-logic QF_UFLIA)", "(define-sort V () Int)", "(declare-fun truth (V) Bool)"]
    numbers, functions, sorts = [], {}, []
    def value(i):
        if type(i) is not int or not 0 <= i < len(sorts) or sorts[i] != "V":
            raise ValueError("Expected a value reference")
        return f"t{i}"
    def boolean(i):
        if type(i) is not int or not 0 <= i < len(sorts):
            raise ValueError("Expected a predicate reference")
        return f"(truth t{i})" if sorts[i] == "V" else f"t{i}"
    for i, (op, *args) in enumerate(g["terms"]):
        sort = "V"
        if op in ("atom", "constant"):
            assert not args
            lines.append(f"(declare-const t{i} V)")
            if op == "constant":
                numbers.append(f"t{i}")
            sorts.append(sort)
            continue
        if op == "integer":
            n, = args
            if type(n) is not int or n < 0:
                raise ValueError("Invalid integer literal")
            expr = str(n)
        elif op == "uf":
            symbol, *ids = args
            key = (symbol, len(ids))
            if key not in functions:
                fn = functions[key] = f"f{len(functions)}"
                lines.append(f"(declare-fun {fn} ({' '.join(['V'] * len(ids))}) V)")
            expr = syscall(functions[key], [value(a) for a in ids])
        elif op == "ite":
            cond, a, b = args
            expr = f"(ite {boolean(cond)} {value(a)} {value(b)})"
        elif op in ("eq", "ne","<","<=",">",">="):
            expr = syscall({"eq":"=","ne":"distinct"}.get(op,op), [value(a) for a in args])
            sort = "Bool"
        elif op in ("and", "or", "not"):
            expr = syscall(op, [boolean(a) for a in args])
            sort = "Bool"
        else:
            raise ValueError(op)
        lines.append(f"(define-fun t{i} () {sort} {expr})")
        sorts.append(sort)
    if len(numbers) > 1:
        lines.append(f"(assert {syscall('distinct', numbers)})")
    lines.extend(f"(assert {boolean(i)})" for i in g["path"])
    lines.append("(check-sat)")
    check_graph(g, value, boolean)
    edges, nodes = g["edges"], g["nodes"]
    decisions = [edge for edge in edges if edge["kind"] == "DECIDES"]
    bases = [edge for edge in edges if edge["kind"] == "ALLOWS"]
    for d in decisions:
        alternatives = []
        for b in bases:
            if any(d[k] != b[k] for k in ("dst","slot","field","resource")) or len(d["scope"]) != len(b["scope"]):
                continue
            facts = [edges[i] for i in b["support"]]
            chooser = nodes[d["src"]]["keys"][0]
            actual = chooser if b["axis"]=="chooser" else d["value"]
            shared = [*zip(d["scope"], b["scope"]), (chooser,nodes[b["src"]]["keys"][0]), (actual,b["bound"])]
            guards = list(dict.fromkeys(i for f in facts for i in f["when"]))
            for permitted, joins in authorized_bounds(nodes, facts, b):
                pairs = [*shared, (b["bound"],permitted), *joins]
                matches = [f"(= {value(a)} {value(z)})" for a,z in pairs if a!=z]
                alternatives.append(conjunction(matches + [boolean(i) for i in guards]))
        lines.extend(("(push)", f"(assert (not {disjunction(alternatives)}))", "(check-sat)", "(pop)"))
    proc = subprocess.run(["z3","-in"],input="\n".join(lines)+"\n",text=True,capture_output=True,check=True,timeout=20)
    answers = proc.stdout.splitlines()
    if len(answers) != len(decisions)+1 or any(a not in ("sat","unsat") for a in answers):
        raise ValueError(answers)
    return {"feasible":answers[0]=="sat", "risk":[a=="sat" for a in answers[1:]]}


if __name__ == "__main__":
    json.dump([classify(g) for g in json.load(sys.stdin)], sys.stdout)

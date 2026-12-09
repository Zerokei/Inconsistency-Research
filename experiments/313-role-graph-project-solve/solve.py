"""Decide source-projected authorization obligations using Z3. No models are requested."""
import gzip
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from corpus import canonical, read, sha
from semantics import ARG, Projection

CACHE = Path(tempfile.gettempdir()) / "inconsistency-rolegraph-313-ast" / "ir"
SOLVER = shutil.which("z3") or "/opt/homebrew/bin/z3"
TIMEOUT_MS = 1200
NUMBER = re.compile(r"-?(?:0x[\da-fA-F]+|\d+)$")


class Program:
    """Give input-dependent opaque terms identical interpretations in both executions."""
    def __init__(self, projection):
        self.model = projection
        self.symbols = {}
        self.defs = {}
        self.decls = []
        self.definitions = []
        self.checks = []
        self.terms = {}

    def symbol(self, key, sorts, output):
        key = (key, tuple(sorts), output)
        if key not in self.symbols:
            name = f"s{len(self.symbols)}"
            self.symbols[key] = name
            self.decls.append(f"(declare-fun {name} ({' '.join(sorts)}) {output})")
        return self.symbols[key]

    def term(self, raw, moving, boolean=False):
        key = (raw, moving, boolean)
        if key in self.terms:
            return self.terms[key]
        sort = "Bool" if boolean else "Int"
        if not boolean and NUMBER.fullmatch(raw):
            n = int(raw, 16 if raw.lstrip("-").lower().startswith("0x") else 10)
            return str(n) if n >= 0 else f"(- {-n})"
        if not boolean and ARG.fullmatch(raw):
            result = self.symbol(("argument", raw, raw in moving), (), "Int")
        else:
            ids = tuple(dict.fromkeys(ARG.findall(raw)))
            name = self.symbol(("expr", raw), ("Int",) * len(ids), sort)
            deps = [self.term(arg, moving) for arg in ids]
            result = f"({name} {' '.join(deps)})" if deps else name
        self.terms[key] = result
        return result

    def form(self, f, moving=frozenset()):
        op, *args = f
        if op == "bool":
            return "true" if args[0] else "false"
        if op == "pred":
            return self.term(args[0], moving, True)
        if op == "g":
            key = (args[0], moving)
            if key not in self.defs:
                name = self.symbol(("guard", args[0], tuple(sorted(moving))), (), "Bool")
                self.defs[key] = name
                body = self.form(self.model.guards[args[0]], moving)
                self.definitions.append(f"(assert (= {name} {body}))")
            return self.defs[key]
        if op in ("and", "or", "not"):
            return f"({op} {' '.join(self.form(a, moving) for a in args)})"
        if op not in ("=", "distinct", "<", ">", "<=", ">="):
            raise ValueError(f"Unknown relation {op}")
        return f"({op} {' '.join(self.term(a, moving) for a in args)})"

    def question(self, q):
        g = self.form(q["assume"])
        approved = self.form(q["allowed"])
        conditions = [g, f"(not {approved})"]
        if q["varied"]:
            moving = frozenset(a for v in q["varied"] for a in ARG.findall(v))
            conditions.append(self.form(q["assume"], moving))
            diffs = [f"(distinct {self.term(v, frozenset())} {self.term(v, moving)})" for v in q["varied"]]
            conditions.append(f"(or {' '.join(diffs)})")
        risk = f"(and {' '.join(conditions)})"
        self.checks.append((g, risk))

    def run(self):
        formulas = list(dict.fromkeys(f for pair in self.checks for f in pair))
        lines = ["(set-logic QF_UFLIA)", f"(set-option :timeout {TIMEOUT_MS})", *self.decls, *self.definitions]
        for f in formulas:
            lines.extend(("(push)", f"(assert {f})", "(check-sat)", "(pop)"))
        smt = ("\n".join(lines) + "\n").encode()
        proc = subprocess.run([SOLVER, "-in", "-smt2"], input=smt, capture_output=True,
                              timeout=max(35, 5 + len(formulas) * 2))
        answers = proc.stdout.decode().splitlines()
        if proc.returncode or len(answers) != len(formulas) or any(v not in ("sat", "unsat", "unknown") for v in answers):
            raise ValueError("Invalid SMT transcript: " + str(answers[:5]) + proc.stderr.decode()[:300])
        by_form = dict(zip(formulas, answers, strict=True))
        ix = {f:i for i,f in enumerate(formulas)}
        return smt, [([ix[a], ix[b]], by_form[a], by_form[b]) for a, b in self.checks], len(formulas)


def assessed(row, state, compiler, profile_key):
    raw = gzip.decompress((CACHE / (row["ir"] + ".json.gz")).read_bytes())
    if sha(raw) != row["ir"]:
        raise ValueError("IR fingerprint")
    source = json.loads(raw)
    projection = Projection(source, row, state)
    queries = projection.queries(compiler)
    result = dict(row, claims=[], limits=source["unknown"], checks=0)
    if not queries:
        return result
    p = Program(projection)
    for q in queries:
        p.question(q)
    transcript, answers, checks = p.run()
    result.update(smt_sha256=sha(transcript), smt2=transcript.decode(), checks=checks)
    roles = {v[0]:v[1] for v in projection.inputs.values()}
    roles.update({v[0]:v[1] for v in projection.rs.values()})
    used = set()
    for q, (indices, feasible, violation) in zip(queries, answers, strict=True):
        verdict = "risk" if violation == "sat" else ("infeasible" if feasible == "unsat" else
                  "no_risk" if feasible == "sat" and violation == "unsat" else "unknown")
        fid = sha(canonical([profile_key, row["host_file"], row["host"], row["signature"], row["ir"],
                             q["effect_index"], q["family"], q["kind"]]))[:24]
        rec = {k: q[k] for k in ("family", "kind", "at", "frames", "operands", "basis", "effect_index")}
        rec.update(id=fid, check_indices=indices, checks=[feasible, violation], verdict=verdict,
                   formula_sha256=sha(canonical([q["assume"], q["allowed"], q["varied"]])))
        result["claims"].append(rec)
        used.update(re.findall(r"(?<![\w$])[AR]\d+\b", str(q["operands"])))
    result["roles"] = {k:v for k,v in roles.items() if k in used}
    return result


def solve_build(graph, compiler, profile_key):
    out = {"groups": [], "uncompiled": graph["uncompiled"]}
    for g in graph["groups"]:
        batch = {"ast_sha256": g["ast_sha256"], "entries": []}
        out["groups"].append(batch)
        for row in g["entries"]:
            if not row.get("ir"):
                batch["entries"].append(dict(row, claims=[], checks=0))
                continue
            batch["entries"].append(assessed(row, g["state"], compiler, profile_key))
    return out

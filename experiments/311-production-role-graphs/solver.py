"""Check path feasibility and entailment in the projected equality/Boolean graph."""
import subprocess


class Formula:
    def __init__(self):
        self.names = {}
        self.lines = ["(set-logic QF_UF)", "(declare-sort V 0)"]
        self.numbers = set()

    def symbol(self, key, arity, sort):
        identity = (key, arity, sort)
        if identity not in self.names:
            name = f"k{len(self.names)}"
            self.names[identity] = name
            inputs = " ".join(["V"] * arity)
            self.lines.append(f"(declare-fun {name} ({inputs}) {sort})")
        return self.names[identity]

    def value(self, expr):
        if isinstance(expr, str):
            name = self.symbol(("atom", expr), 0, "V")
            if expr.isdecimal():
                self.numbers.add(name)
            return name
        op, *args = expr
        if op == "ite":
            cond, first, second = args
            return f"(ite {self.boolean(cond)} {self.value(first)} {self.value(second)})"
        if op == "call":
            op = ("call", args.pop(0))
        name = self.symbol(op, len(args), "V")
        terms = [self.value(x) for x in args]
        return f"({name} {' '.join(terms)})" if args else name

    def boolean(self, expr):
        if expr in ("true", "false"):
            return expr
        if isinstance(expr, tuple):
            op, *args = expr
            if op in ("!", "&&", "||"):
                name = {"!": "not", "&&": "and", "||": "or"}[op]
                return f"({name} {' '.join(self.boolean(x) for x in args)})"
            if op in ("==", "!="):
                name = "=" if op == "==" else "distinct"
                return f"({name} {self.value(args[0])} {self.value(args[1])})"
        truth = self.symbol("true-value", 1, "Bool")
        return f"({truth} {self.value(expr)})"


def judge(guards, allowed):
    enc = Formula()
    constraints = [enc.boolean(g) for g in guards]
    condition = enc.boolean(allowed) if allowed is not None else None
    lines = list(enc.lines)
    if len(enc.numbers) > 1:
        lines.append(f"(assert (distinct {' '.join(sorted(enc.numbers))}))")
    lines.extend(f"(assert {c})" for c in constraints)
    lines.append("(check-sat)")
    if condition is not None:
        lines.extend([f"(assert (not {condition}))", "(check-sat)"])
    process = subprocess.run(["z3", "-in"], input="\n".join(lines) + "\n", capture_output=True,
                             text=True, check=True, timeout=15)
    checks = process.stdout.splitlines()
    if checks[0] != "sat":
        raise ValueError(f"Infeasible or undecided selected path: {checks}")
    if condition is None:
        return "unknown"
    if checks[1] == "unsat":
        return "bound"
    if checks[1] == "sat":
        return "gap"
    return "unknown"

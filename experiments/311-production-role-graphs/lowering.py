"""Lower one explicitly selected successful path from the compiler's typed AST."""
from bisect import bisect_right
from dataclasses import dataclass, field


def term(op, *args):
    if op == "!" and args[0] in ("true", "false"):
        return "false" if args[0] == "true" else "true"
    if op == "!" and isinstance(args[0], tuple) and args[0][0] == "!":
        return args[0][1]
    if op in ("&&", "||"):
        identity, zero = ("true", "false") if op == "&&" else ("false", "true")
        if zero in args:
            return zero
        if identity in args:
            return args[1] if args[0] == identity else args[0]
    if op in ("==", "!=") and args[0] == args[1]:
        return "true" if op == "==" else "false"
    if op in ("+", "-") and all(isinstance(x, str) and x.isdecimal() for x in args):
        return str(int(args[0]) + (1 if op == "+" else -1) * int(args[1]))
    return (op, *args)


def index(value, position):
    if isinstance(value, tuple) and value[0] == "tuple":
        return value[int(position) + 1]
    return ("index", value, str(position) if isinstance(position, int) else position)


class Returned(Exception):
    def __init__(self, value):
        self.value = value


@dataclass
class Frame:
    name: str
    unit: str
    sender: str | tuple
    address: str | tuple
    local: dict = field(default_factory=dict)


class Path:
    def __init__(self, compiler, sources, spec, entry, binding=None):
        self.symbols = compiler["declarations"]
        self.bodies = compiler["bodies"]
        self.lines = {u: [i for i, c in enumerate(s.encode()) if c == 10] for u, s in sources.items()}
        self.expand = set(spec.get("expand", []))
        self.branches = spec.get("branches", {}) | entry.get("branches", {})
        self.loops = spec.get("iterations", {}) | entry.get("iterations", {})
        self.used = set()
        self.binding = binding
        self.guards = []
        self.events = []
        self.stack = []
        self.storage = {}
        root = entry["entry"]
        args = [f"arg[{i}]" for i, _ in enumerate(self.params(root))]
        self.run(root, args, "caller", "self")
        if self.used != set(self.branches) | set(self.loops):
            raise ValueError(f"Unused scenario choice in {root}: {self.used}")

    def params(self, name):
        return self.bodies[name]["decl"]["parameters"]["parameters"]

    def symbol(self, node):
        return self.symbols.get(str(node.get("referencedDeclaration")), [None, None])

    def line(self, node):
        return bisect_right(self.lines[self.stack[-1].unit], int(node["src"].split(":")[0])) + 1

    def record(self, kind, node, **data):
        frame = self.stack[-1]
        start, length, _ = node["src"].split(":")
        item = dict(kind=kind, unit=frame.unit, line=self.line(node), byte=int(start), length=int(length), frames=[f.name for f in self.stack],
                    at=frame.address, sender=frame.sender, **data)
        self.events.append(item)
        return item

    def guard(self, condition, node):
        self.guards.append(condition)
        self.record("guard", node, condition=condition)

    def run(self, name, args, sender, address):
        spec = self.bodies[name]
        decl = spec["decl"]
        local = {p["id"]: a for p, a in zip(self.params(name), args, strict=True)}
        for p in decl.get("returnParameters", {}).get("parameters", []):
            local[p["id"]] = "0"
        self.stack.append(Frame(name, spec["unit"], sender, address, local))
        result = None

        def body(i):
            nonlocal result
            if i == len(decl.get("modifiers", [])):
                try:
                    self.statement(decl["body"])
                except Returned as ret:
                    result = ret.value
                return
            mod = decl["modifiers"][i]
            symbol, _ = self.symbol(mod["modifierName"])
            if symbol not in self.bodies:
                raise ValueError(f"Missing modifier {symbol}")
            args = [self.expression(n) for n in (mod.get("arguments") or [])]
            mapped = {p["id"]: a for p, a in zip(self.params(symbol), args, strict=True)}
            mod_frame = Frame(symbol, self.bodies[symbol]["unit"], sender, address, mapped)
            self.stack.append(mod_frame)

            def inner():
                self.stack.pop()
                body(i + 1)
                self.stack.append(mod_frame)

            self.statement(self.bodies[symbol]["decl"]["body"], inner)
            self.stack.pop()

        body(0)
        self.stack.pop()
        returns = decl.get("returnParameters", {}).get("parameters", [])
        if result is None and returns:
            values = [local[p["id"]] for p in returns]
            result = values[0] if len(values) == 1 else ("tuple", *values)
        return result

    def assignment(self, lhs, value, op, node):
        frame = self.stack[-1]
        if lhs["nodeType"] == "TupleExpression":
            for i, child in enumerate(lhs["components"]):
                if child:
                    self.assignment(child, index(value, i), "=", node)
            return
        ident = lhs.get("referencedDeclaration")
        is_local = lhs["nodeType"] == "Identifier" and ident in frame.local
        key = ident if is_local else self.expression(lhs, lvalue=True)
        store = frame.local if is_local else self.storage
        if op != "=":
            value = term(op[:-1], store.get(key, key), value)
        store[key] = value
        if not is_local:
            self.record("write", node, target=key, value=value, operator=op)

    def call(self, node):
        head = node["expression"]
        options = {}
        if head["nodeType"] == "FunctionCallOptions":
            options = {k: self.expression(n) for k, n in zip(head["names"], head["options"], strict=True)}
            head = head["expression"]
        args = [self.expression(n) for n in node["arguments"]]
        if node.get("kind") == "typeConversion":
            return args[0]
        receiver = self.expression(head["expression"]) if head["nodeType"] == "MemberAccess" else ""
        symbol, _ = self.symbol(head)
        if not symbol:
            symbol = head.get("memberName") or head.get("name") or head["nodeType"]
        if symbol in ("require", "assert"):
            self.guard(args[0], node)
            return "void"
        self.record("call", node, symbol=symbol, receiver=receiver, args=args, options=options)
        frame = self.stack[-1]
        if symbol in self.expand:
            if receiver and not (isinstance(receiver, str) and receiver.startswith("type:")):
                raise ValueError(f"Unmodelled receiver for inlined call {symbol}")
            result = self.run(symbol, args, frame.sender, frame.address)
            return result if result is not None else "void"
        if self.binding and symbol == self.binding["interface"] and receiver == self.binding["receiver"]:
            return self.run(self.binding["implementation"], args, frame.address, receiver)
        return ("call", symbol, receiver, *args)

    def expression(self, node, lvalue=False):
        frame = self.stack[-1]
        kind = node["nodeType"]
        if kind == "Identifier":
            name = node["name"]
            if name == "this":
                return frame.address
            ident = node.get("referencedDeclaration")
            if ident in frame.local:
                return frame.local[ident]
            symbol, role = self.symbol(node)
            if role == "state":
                key = f"ref[{symbol}]"
                return key if lvalue else self.storage.get(key, key)
            if role == "contract":
                return "type:" + symbol
            if name not in ("msg", "tx", "block", "abi", "now", "super"):
                raise ValueError(f"Unresolved identifier {name} in {frame.name}")
            return name
        if kind == "MemberAccess":
            base = self.expression(node["expression"])
            name = node["memberName"]
            if base == "msg" and name == "sender":
                return frame.sender
            key = ("field", base, name)
            return key if lvalue else self.storage.get(key, key)
        if kind == "IndexAccess":
            key = index(self.expression(node["baseExpression"]), self.expression(node["indexExpression"]))
            return key if lvalue else self.storage.get(key, key)
        if kind == "Literal":
            return node.get("value") if node.get("value") is not None else node["hexValue"]
        if kind == "BinaryOperation":
            return term(node["operator"], self.expression(node["leftExpression"]), self.expression(node["rightExpression"]))
        if kind == "UnaryOperation":
            op, child = node["operator"], node["subExpression"]
            before = self.expression(child)
            if op in ("++", "--"):
                self.assignment(child, "1", "+=" if op == "++" else "-=", node)
                return self.expression(child) if node["prefix"] else before
            return term(op, before)
        if kind == "Assignment":
            value = self.expression(node["rightHandSide"])
            self.assignment(node["leftHandSide"], value, node["operator"], node)
            return value
        if kind == "FunctionCall":
            return self.call(node)
        if kind == "TupleExpression":
            items = [self.expression(n) if n else "_" for n in node["components"]]
            return items[0] if len(items) == 1 else ("tuple", *items)
        if kind == "ElementaryTypeNameExpression":
            return "type:" + node["typeDescriptions"]["typeString"]
        if kind == "Conditional":
            cond = self.expression(node["condition"])
            if cond in ("true", "false"):
                return self.expression(node["trueExpression"] if cond == "true" else node["falseExpression"])
            # Both arms in these selected slices are pure operand expressions.
            for key in ("trueExpression", "falseExpression"):
                if contains_call_or_write(node[key]):
                    raise ValueError("Effectful conditional expression requires an explicit split")
            return ("ite", cond, self.expression(node["trueExpression"]), self.expression(node["falseExpression"]))
        raise ValueError(f"Unsupported {kind} in {frame.name}")

    def abort_shape(self, node):
        if node["nodeType"] == "RevertStatement":
            return True
        if node["nodeType"] == "Block" and len(node["statements"]) == 1:
            return self.abort_shape(node["statements"][0])
        if node["nodeType"] == "IfStatement" and not node.get("falseBody"):
            return self.abort_shape(node["trueBody"])
        return False

    def rejection(self, node):
        if node["nodeType"] == "Block":
            return self.rejection(node["statements"][0])
        if node["nodeType"] == "IfStatement":
            return term("&&", self.expression(node["condition"]), self.rejection(node["trueBody"]))
        return "true"

    def statement(self, node, placeholder=None):
        kind = node["nodeType"]
        frame = self.stack[-1]
        if kind in ("Block", "UncheckedBlock"):
            for child in node["statements"]:
                self.statement(child, placeholder)
        elif kind == "PlaceholderStatement":
            placeholder()
        elif kind == "VariableDeclarationStatement":
            decls = node["declarations"]
            value = self.expression(node["initialValue"]) if node.get("initialValue") else None
            for i, decl in enumerate(decls):
                if decl:
                    frame.local[decl["id"]] = ("0" if value is None else value if len(decls) == 1 else index(value, i))
        elif kind == "ExpressionStatement":
            self.expression(node["expression"])
        elif kind == "Return":
            raise Returned(self.expression(node["expression"]) if node.get("expression") else None)
        elif kind == "EmitStatement":
            return
        elif kind == "IfStatement":
            cond = self.expression(node["condition"])
            if not node.get("falseBody") and self.abort_shape(node["trueBody"]):
                rejected = term("&&", cond, self.rejection(node["trueBody"]))
                self.guard(term("!", rejected), node)
                return
            key = f"{frame.name}:{self.line(node)}"
            choice = self.branches[key]
            self.used.add(key)
            self.guard(cond if choice else term("!", cond), node)
            selected = node["trueBody"] if choice else node.get("falseBody")
            if selected:
                self.statement(selected, placeholder)
        elif kind == "ForStatement":
            key = f"{frame.name}:{self.line(node)}"
            count = self.loops[key]
            self.used.add(key)
            if node.get("initializationExpression"):
                self.statement(node["initializationExpression"])
            for _ in range(count):
                self.guard(self.expression(node["condition"]), node)
                self.statement(node["body"])
                if node.get("loopExpression"):
                    self.statement(node["loopExpression"])
            self.guard(term("!", self.expression(node["condition"])), node)
        else:
            raise ValueError(f"Unsupported statement {kind} in {frame.name}")


def contains_call_or_write(node):
    if not isinstance(node, dict):
        return False
    if node.get("nodeType") in ("Assignment", "FunctionCall") and node.get("kind") != "typeConversion":
        return True
    if node.get("nodeType") == "UnaryOperation" and node["operator"] in ("++", "--", "delete"):
        return True
    for value in node.values():
        if isinstance(value, list):
            if any(contains_call_or_write(item) for item in value):
                return True
        elif isinstance(value, dict) and contains_call_or_write(value):
            return True
    return False

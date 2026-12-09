"""Partial address-valued state of named instances at one declared deployment phase."""
from collections import defaultdict
import json
from pathlib import Path
import re
import subprocess

from .source import auxiliary_source, canonical, digest


SCHEMA = "scanner-instance-state/v1"
ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
ZERO = "0x" + "0" * 40


def keys(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() <= set(required) | set(optional):
        raise ValueError(f"无效的实例配置对象，必需字段 {sorted(required)}，可选字段 {sorted(optional)}")


def label(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9.-]{0,95}", value):
        raise ValueError("实例、证据和场景标识需要简短的中性名称")
    return value


def unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("实例配置中存在重复的 JSON 键")
    return value


def source_index(files, settings, compiler, fallback, names):
    request = dict(sources=files, settings=settings, compiler=compiler, fallback=fallback, names=sorted(names))
    proc = subprocess.run(["node", str(Path(__file__).with_name("instance-index.cjs"))],
                          input=json.dumps(request), capture_output=True, text=True)
    if proc.returncode:
        raise ValueError("实例声明的类型编译失败 " + proc.stderr[-800:])
    return json.loads(proc.stdout)


def normalize_arg(typ, value, addresses):
    if typ == "address":
        if isinstance(value, str):
            if value in addresses:
                return addresses[value]
            if ADDRESS.fullmatch(value):
                return value.lower()
    elif typ == "bool" and type(value) is bool:
        return value
    elif typ == "string" and isinstance(value, str):
        return value
    elif re.fullmatch(r"bytes\d*", typ) and isinstance(value, str) and re.fullmatch(r"0x(?:[0-9a-fA-F]{2})*", value):
        if typ == "bytes" or len(value) == 2 + 2 * int(typ[5:]):
            return value.lower()
    elif match := re.fullmatch(r"(u?int)(\d+)", typ):
        if type(value) in (int, str) and re.fullmatch(r"(?:-?\d+|0x[\da-fA-F]+)", str(value)):
            n = int(str(value), 16 if str(value).startswith("0x") else 10)
            bits = int(match[2])
            lower = 0 if match[1] == "uint" else -(2 ** (bits - 1))
            if lower <= n < lower + 2 ** bits:
                return str(n)
    raise ValueError(f"只读查询参数与 ABI 类型 {typ} 不符")


def load_state(path, root, files, settings, compiler=None, fallback=()):
    spec = json.loads(Path(path).read_bytes(), object_pairs_hook=unique_object)
    keys(spec, ("schema", "scenario", "phase", "sources", "instances", "evidence", "facts"))
    if spec["schema"] != SCHEMA:
        raise ValueError("未知实例状态格式")
    label(spec["scenario"])
    label(spec["phase"])
    if not all(isinstance(spec[k], dict) for k in ("sources", "instances", "evidence")) or not isinstance(spec["facts"], list):
        raise ValueError("sources、instances、evidence 需要对象，facts 需要列表")
    hashes = {f["path"]: f["sha256"] for f in files}
    for unit, sha in spec["sources"].items():
        if unit not in hashes or hashes[unit] != sha or auxiliary_source(Path(unit)):
            raise ValueError("实例源码超出审计输入、属于辅助代码或指纹不符 " + unit)
    evidence, records = {}, {}
    points = set()
    for name, ref in spec["evidence"].items():
        label(name)
        historical = ref.get("kind") == "historical_state" if isinstance(ref, dict) else False
        point = ["chain_id", "block_hash", "position"] if historical else []
        if historical and ref.get("position") == "before_tx":
            point.append("transaction_hash")
        required = ["kind", "path", "sha256", *point]
        keys(ref, required)
        if ref["kind"] not in {"deployment_script", "deployment_record", "normal_test", "source_derivation",
                               "binding_graph", "lookup_fixture", "historical_state", "local_fixture"}:
            raise ValueError("未知的实例证据类型")
        if historical:
            if (type(ref["chain_id"]) is not int or ref["chain_id"] <= 0 or
                not re.fullmatch(r"0x[0-9a-fA-F]{64}", ref["block_hash"]) or
                not re.fullmatch(r"block_end|before_tx|pre_tx:[0-9]+", ref["position"]) or
                ("transaction_hash" in point and not re.fullmatch(r"0x[0-9a-fA-F]{64}", ref["transaction_hash"]))):
                raise ValueError("历史状态需要链、区块哈希和观察位置")
            points.add(tuple(str(ref[k]).lower() for k in point))
        source = Path(ref["path"])
        artifact = (root / source).resolve(strict=True)
        if source.is_absolute() or not artifact.is_relative_to(root) or not artifact.is_file():
            raise ValueError("实例证据路径越界 " + str(source))
        raw = artifact.read_bytes()
        if digest(raw) != ref["sha256"]:
            raise ValueError("实例证据路径或指纹不符 " + str(source))
        evidence[name] = {k: v for k, v in ref.items() if k != "path"}
        if ref["kind"] in {"binding_graph", "lookup_fixture", "historical_state"}:
            records[name] = json.loads(raw, object_pairs_hook=unique_object)
            if historical and any(str(records[name]["at"].get(k)).lower() != str(ref[k]).lower() for k in point):
                raise ValueError("物理快照与场景声明的历史时点不符")
    if len(points) > 1:
        raise ValueError("同一场景阶段含不同的历史状态时点")
    names = {item["contract"] for item in spec["instances"].values() if isinstance(item, dict) and "contract" in item}
    hosts = source_index(files, settings, compiler, fallback, names)
    return InstanceState(spec, evidence, hosts, records)


class InstanceState:
    def __init__(self, spec, evidence, hosts, records):
        self.scenario, self.phase = spec["scenario"], spec["phase"]
        self.sha256 = digest(canonical(spec))
        self.evidence = evidence
        self.sources = spec["sources"]
        self.instances = spec["instances"]
        self.addresses = {}
        self.hosts = {}
        self.code = {}
        self.entries = defaultdict(list)
        self.facts = {}
        declarations = {(h["source"], h["contract"]): h for h in hosts}
        for host in hosts:
            for entry in host["entries"]:
                self.entries[(entry["source"], host["contract"], entry["line"], entry["name"])].append((host, entry))
        for alias, instance in self.instances.items():
            label(alias)
            if not isinstance(instance, dict):
                raise ValueError("实例声明需要 JSON 对象 " + alias)
            if "code" in instance:
                keys(instance, ("code", "evidence"), ("address",))
                if instance["evidence"] not in evidence:
                    raise ValueError("委托执行上下文缺少依据")
            elif "account" in instance or "opaque" in instance:
                category = "account" if "account" in instance else "opaque"
                keys(instance, (category,), ("address",))
                if instance[category] is not True:
                    raise ValueError("外部账户或未知代码身份须显式标记")
            else:
                keys(instance, ("source", "contract"), ("address",))
                host = declarations.get((instance["source"], instance["contract"]))
                if host is None or instance["source"] not in self.sources:
                    raise ValueError(f"{alias} 缺少指纹固定的具体合约类型")
                self.hosts[alias] = host
            address = instance.get("address", "0x" + digest(canonical([SCHEMA, self.scenario, alias]))[-40:])
            if not isinstance(address, str) or not ADDRESS.fullmatch(address) or address.lower() == ZERO:
                raise ValueError("实例地址无效 " + alias)
            self.addresses[alias] = address.lower()
        if len(set(self.addresses.values())) != len(self.addresses):
            raise ValueError("同一场景的两个实例使用相同地址；同一身份请引用同一实例")
        for alias, instance in self.instances.items():
            if "account" in instance or "opaque" in instance:
                continue
            code = instance.get("code", alias)
            if code not in self.hosts:
                raise ValueError("委托代码须指向已核验源码的具体实例")
            self.code[alias] = code
        facts = list(spec["facts"])
        for origin, record in records.items():
            if evidence[origin]["kind"] == "binding_graph":
                facts.extend(self.graph_facts(record, origin))
            if evidence[origin]["kind"] == "lookup_fixture":
                facts.extend(self.lookup_facts(record, origin))
        for record in facts:
            keys(record, ("instance", "kind", "member", "target", "evidence"),
                 ("arguments",) if isinstance(record, dict) and record.get("kind") == "getter" else ())
            alias, kind, name = (record[k] for k in ("instance", "kind", "member"))
            if kind == "immutable" and alias != self.code.get(alias):
                raise ValueError("immutable 必须登记在提供代码的实例上")
            declaration = self.declaration(alias, kind, name)
            if not declaration or declaration["source"] not in self.sources:
                raise ValueError(f"找不到类型和来源均匹配的唯一声明 {alias}.{name} ({kind})")
            if record["evidence"] not in evidence:
                raise ValueError("实例事实缺少可追溯依据")
            target = record["target"]
            if target not in self.instances and target != ZERO:
                raise ValueError("指向未登记的实例 " + str(target))
            origin = record["evidence"]
            if evidence[origin]["kind"] in {"binding_graph", "lookup_fixture"} and record in spec["facts"]:
                raise ValueError("结构化归档的事实须直接从已固定的材料导入")
            physical = {}
            if evidence[origin]["kind"] == "historical_state":
                physical["storage_slot"] = self.check_snapshot(records[origin], alias, kind, declaration, name, target)
            arguments = self.arguments(declaration, record.get("arguments", []))
            key = (alias, kind, name, arguments)
            if key in self.facts:
                raise ValueError(f"同一阶段重复或冲突的实例事实 {alias}.{name}")
            self.facts[key] = dict(target=target, address=self.addresses.get(target, ZERO), evidence=record["evidence"],
                                   declaration={k: declaration[k] for k in ("source", "contract")}, **physical)

    def graph_facts(self, graph, origin):
        if graph.get("schema_version") != 1 or not isinstance(graph.get("bindings"), list):
            raise ValueError("未知登记实例图格式")
        for alias, node in graph["instances"].items():
            if alias not in self.instances:
                raise ValueError("图中身份未登记 " + alias)
            if alias in self.code:
                host = self.hosts[self.code[alias]]
                if (host["source"], host["contract"]) != (node.get("source_unit"), node.get("contract")):
                    raise ValueError("图中实例源码不符 " + alias)
            elif "role" in node and self.instances[alias].get("account") is not True:
                raise ValueError("图中账户身份不符 " + alias)
            elif "contract" in node and not self.instances[alias].get("opaque"):
                raise ValueError("图中合约身份不符 " + alias)
        for edge in graph["bindings"]:
            alias, target, f = edge["from_instance"], edge["to_instance"], edge["field"]
            if alias not in self.code or target not in graph["instances"] or alias not in graph["instances"]:
                raise ValueError("实例图端点未匹配")
            host = self.hosts[self.code[alias]]
            fields = [d for d in host["fields"] if (d["source"],d["contract"],d["member"]) ==
                      (f["source_unit"],f["declaring_contract"],f["name"])]
            if len(fields) != 1:
                raise ValueError(f"实例图与字段声明不符 {alias}.{f['name']}")
            yield dict(instance=alias, kind=fields[0]["kind"], member=f["name"], target=target, evidence=origin)

    def lookup_facts(self, fixture, origin):
        if fixture.get("kind") != "synthetic_audit_fixture" or self.sources.get(fixture["source_unit"]) != fixture["source_sha256"]:
            raise ValueError("模拟查询 fixture 与输入源码不符")
        aliases = {}
        for alias, node in fixture["instances"].items():
            host = self.hosts.get(alias)
            unit = node.get("source_unit", fixture["source_unit"])
            address = node["address"].lower()
            if (not host or host["source"] != unit or host["contract"] != node["contract"]
                    or self.addresses[alias] != address):
                raise ValueError("模拟查询 fixture 的代码或实例地址不符 " + alias)
            aliases[address] = alias
        for alias, node in fixture["instances"].items():
            for field, address in node.get("immutables", {}).items():
                yield dict(instance=alias, kind="immutable", member=field, target=aliases[address.lower()], evidence=origin)
        lookup = fixture["lookup"]
        if "create2" in fixture:
            parts = [lookup["receiver"], fixture["create2"]["salt"], fixture["create2"]["init_code_keccak256"]]
            if not ADDRESS.fullmatch(parts[0]) or not all(re.fullmatch(r"0x[0-9a-fA-F]{64}", x) for x in parts[1:]):
                raise ValueError("模拟部署地址的推导参数无效")
            encoded = "ff" + "".join(x[2:] for x in parts)
            js = "process.stdout.write(require('js-sha3').keccak256(Buffer.from(process.argv[1],'hex')).slice(-40))"
            proc = subprocess.run(["node", "-e", js, encoded], cwd=Path(__file__).parent, capture_output=True, text=True)
            if proc.returncode or "0x"+proc.stdout != lookup["returns"].lower():
                raise ValueError("模拟查询结果与已登记的 CREATE2 地址推导不一致")
        yield dict(instance=aliases[lookup["receiver"].lower()], kind="getter", member=lookup["signature"],
                   arguments=lookup["arguments"], target=aliases[lookup["returns"].lower()], evidence=origin)

    def check_snapshot(self, snapshot, alias, kind, declaration, name, target):
        host = self.hosts[self.code[alias]]
        observed = snapshot["instances"][alias]
        if kind != "storage" or (host["source"],host["contract"]) != (observed["source_unit"],observed["contract"]):
            raise ValueError("物理槽与读取种类或代码身份不符")
        if target in self.code:
            code = self.hosts[self.code[target]]
            dest = snapshot["instances"][target]
            if (dest.get("source_unit"), dest.get("contract")) != (code["source"], code["contract"]):
                raise ValueError("物理槽指向的目标代码与登记实例不符")
        address = ZERO if target == ZERO else snapshot["instances"][target]["address"].lower()
        if not ADDRESS.fullmatch(address):
            raise ValueError("快照目标地址无效")
        slots = []
        for row in snapshot["storage"]:
            if row["instance"] != alias:
                continue
            for field in row["fields"]:
                if (field["source_unit"],field["declaring_contract"],field["name"],field["type"]) != (
                        declaration["source"],declaration["contract"],name,"address"):
                    continue
                offset = field["offset_bytes"]
                if (type(offset) is not int or not 0 <= offset <= 12 or
                        not re.fullmatch(r"0x[0-9a-fA-F]{64}", row["word"]) or
                        not re.fullmatch(r"0x[0-9a-fA-F]{1,64}", row["slot"])):
                    raise ValueError("无效的物理槽字或地址偏移")
                word = int(row["word"],16) >> (8 * offset)
                slots.append(("0x"+format(word & ((1<<160)-1),"040x"), row["slot"], offset))
        if len(slots) != 1 or slots[0][0] != address:
            raise ValueError("历史字段指向与该时点的物理槽读数不符")
        return dict(slot=slots[0][1], offset_bytes=slots[0][2])

    def declaration(self, instance, kind, name):
        host = self.hosts.get(self.code.get(instance))
        if host is None:
            return None
        if kind == "getter":
            return next((m for m in host["methods"] if m["signature"] == name), None)
        fields = [f for f in host["fields"] if f["member"] == name and f["kind"] == kind]
        return fields[0] if len(fields) == 1 else None

    def arguments(self, declaration, raw):
        types = declaration.get("args", [])
        if not isinstance(raw, list) or len(types) != len(raw):
            raise ValueError("只读查询实参与签名不匹配")
        return tuple(normalize_arg(t, a, self.addresses) for t, a in zip(types, raw))

    def read(self, instance, kind, member, arguments=None):
        if kind not in {"storage", "immutable", "getter"} or not isinstance(instance, str) or not isinstance(member, str):
            raise ValueError("查询须提供实例、受支持的读取种类及成员名")
        query = dict(instance=instance, kind=kind, member=member)
        decl = self.declaration(instance, kind, member)
        if not decl:
            return dict(query, status="unknown", reason="no_unique_declaration")
        args = self.arguments(decl, [] if arguments is None else arguments)
        if kind == "getter":
            query["arguments"] = list(args)
        owner = self.code[instance] if kind == "immutable" else instance
        fact = self.facts.get((owner, kind, member, args))
        if fact is None:
            return dict(query, status="unknown", reason="no_fact_at_phase")
        result = dict(query, status="known", value_instance=owner, **fact)
        target_code = self.code.get(fact["target"])
        if target_code:
            host = self.hosts[target_code]
            result["target_code"] = dict(instance=target_code, source=host["source"],
                                         contract=host["contract"], sha256=self.sources[host["source"]])
            if target_code != fact["target"]:
                result["target_code"]["evidence"] = self.instances[fact["target"]]["evidence"]
        return result

    def context(self, item):
        entry = item["entry"].split("(")[0]
        matches = self.entries.get((item["path"], item["contract"], item["line"], entry), ())
        if len(matches) != 1:
            return None
        host, entry = matches[0]
        contexts = []
        refs = set()
        for alias, code in self.code.items():
            if self.hosts[code] is not host:
                continue
            reads = [self.read(alias, f["kind"], f["member"]) for f in entry["fields"]]
            for call in entry["lookups"]:
                binding = self.read(alias, call["via"]["kind"], call["via"]["member"])
                if binding["status"] != "known":
                    continue
                target = binding["target"]
                if any(a is None for a in call["args"]):
                    reads.append(dict(instance=target, kind="getter", member=call["member"],
                                      status="unknown", reason="arguments_not_statically_known"))
                else:
                    try:
                        reads.append(self.read(target, "getter", call["member"], call["args"]))
                    except ValueError:
                        reads.append(dict(instance=target, kind="getter", member=call["member"],
                                          status="unknown", reason="unsupported_literal"))
            if reads:
                refs.update(r["evidence"] for r in reads if r["status"] == "known")
                refs.update(r["target_code"]["evidence"] for r in reads if "evidence" in r.get("target_code", {}))
                ctx = dict(storage_instance=alias, address=self.addresses[alias], code_instance=code, reads=reads)
                if alias != code:
                    ctx["code_evidence"] = self.instances[alias]["evidence"]
                    refs.add(ctx["code_evidence"])
                contexts.append(ctx)
        if not contexts:
            return None
        return dict(scenario=self.scenario, phase=self.phase,
                    entry=dict(source=item["path"], contract=item["contract"], name=entry["name"], line=item["line"]),
                    scope="Each instance is a separate execution context. Facts hold at the named phase; later writes may change storage.",
                    instances=contexts, evidence={r:self.evidence[r] for r in sorted(refs)})

    def entry_contexts(self):
        records = []
        for source, contract, line, entry in self.entries:
            anchor = dict(path=source, contract=contract, line=line, entry=entry)
            context = self.context(anchor)
            if context:
                records.append(dict(anchor=anchor, context=context))
        return records

    def downstream_bindings(self):
        """Internal lookup table. Only facts used by an actual call site enter a review."""
        hosts = []
        reads = []
        for alias, code in sorted(self.code.items()):
            host = self.hosts[code]
            row = dict(instance=alias, code_instance=code, source=host["source"], contract=host["contract"],
                       sha256=self.sources[host["source"]])
            if "address" in self.instances[alias]:
                row["address"] = self.addresses[alias]
            if alias != code:
                row["evidence"] = self.instances[alias]["evidence"]
            hosts.append(row)
            for owner, kind, member, args in sorted(self.facts):
                if owner == (code if kind == "immutable" else alias):
                    reads.append(self.read(alias, kind, member, list(args)))
        return dict(scenario=self.scenario, phase=self.phase, hosts=hosts, reads=reads, evidence=self.evidence)

    def describe(self):
        return dict(schema=SCHEMA, sha256=self.sha256, scenario=self.scenario, phase=self.phase,
                    instances=self.addresses, code_instances=self.code, sources=self.sources,
                    code_evidence={a: self.instances[a]["evidence"] for a,c in self.code.items() if a != c},
                    facts=len(self.facts), evidence=self.evidence)


def legacy_lookup_state(fixture, sha256, files, settings, compiler, fallback):
    """Adapt the explicit C1 synthetic fixture to the same source/ABI-checked queries."""
    default = fixture["source_unit"]
    hashes = {s["path"]:s["sha256"] for s in files if not auxiliary_source(Path(s["path"]))}
    instances = {alias:dict(source=node.get("source_unit", default), contract=node["contract"], address=node["address"])
                 for alias, node in fixture["instances"].items()}
    sources = {n["source"]:hashes[n["source"]] for n in instances.values()}
    key = digest(canonical(fixture))
    spec = dict(scenario="fixture-" + key[:12], phase="local", instances=instances, sources=sources, facts=[])
    hosts = source_index(files, settings, compiler, fallback, {n["contract"] for n in instances.values()})
    return InstanceState(spec, {"lookup":dict(kind="lookup_fixture", sha256=sha256)}, hosts, {"lookup":fixture})


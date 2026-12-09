"""Offline checks for time-scoped EVM storage attachments."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import re


DIRECTORY = "description/assets/storage-snapshots"
IDENTIFIER = re.compile(r"[a-zA-Z_$][a-zA-Z0-9_$]*")


def object_fields(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() <= set(required) | set(optional):
        raise ValueError(f"字段与格式不符，必填 {', '.join(required)}，可选 {', '.join(optional)}")


def hex_bytes(value, size):
    if not isinstance(value, str) or not re.fullmatch(rf"0x[0-9a-f]{{{2 * size}}}", value):
        raise ValueError(f"需要 0x 开头、{size} 字节的小写十六进制值")


def number(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"需要大于等于 {minimum} 的整数")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"JSON 键重复：{key}")
        result[key] = value
    return result


def validate_point(point):
    object_fields(point, ("chain_id", "block_number", "block_hash", "position"), ("transaction_hash",))
    number(point["chain_id"], 1)
    number(point["block_number"])
    hex_bytes(point["block_hash"], 32)
    if point["position"] in ("before_tx", "after_tx"):
        hex_bytes(point.get("transaction_hash"), 32)
    elif point["position"] != "block_end" or "transaction_hash" in point:
        raise ValueError("时点须为 block_end，或带交易哈希的 before_tx / after_tx")


def check_source(unit, name, source_units):
    if not isinstance(unit, str) or unit not in source_units:
        raise ValueError(f"未登记的案例源码：{unit}")
    if not isinstance(name, str) or not IDENTIFIER.fullmatch(name):
        raise ValueError(f"无效 Solidity 标识符：{name}")


def width(solidity_type):
    if solidity_type in ("address", "bool"):
        return 20 if solidity_type == "address" else 1
    match = re.fullmatch(r"uint([1-9][0-9]{0,2})", str(solidity_type))
    if match:
        bits = int(match[1])
        if bits <= 256 and bits % 8 == 0:
            return bits // 8
    raise ValueError(f"不支持的解码类型：{solidity_type}")


def validate_fields(fields, word, source_units, seen_fields):
    if not isinstance(fields, list):
        raise ValueError("fields 必须是数组")
    used_bits = 0
    for field in fields:
        object_fields(field, ("source_unit", "declaring_contract", "name", "offset_bytes", "type"), ("key_words",))
        unit, owner, name = (field[k] for k in ("source_unit", "declaring_contract", "name"))
        check_source(unit, owner, source_units)
        check_source(unit, name, source_units)
        keys = field.get("key_words", [])
        if not isinstance(keys, list):
            raise ValueError("key_words 必须是按索引次序排列的数组")
        for key in keys:
            hex_bytes(key, 32)
        identity = (unit, owner, name, *keys)
        if identity in seen_fields:
            raise ValueError(f"同一实例字段重复：{owner}.{name}")
        seen_fields.add(identity)
        offset = field["offset_bytes"]
        number(offset)
        size = width(field["type"])
        if offset + size > 32:
            raise ValueError("字段越出存储槽")
        mask = (1 << (size * 8)) - 1
        shifted = mask << (offset * 8)
        if used_bits & shifted:
            raise ValueError("槽内字段的字节范围重叠")
        used_bits |= shifted
        if field["type"] == "bool" and ((word >> (offset * 8)) & mask) not in (0, 1):
            raise ValueError("声明为 bool 的字节应为 0 或 1")


def validate_observation(obj, case, case_dir):
    at = obj["at"]
    object_fields(at, ("chain_id", "scope"))
    number(at["chain_id"], 1)
    if at["scope"] != "archived_reproduction":
        raise ValueError("此类执行记录需要 archived_reproduction 作用域")
    observation = obj["observation"]
    object_fields(observation, ("caller", "callee", "operation", "outcome"))
    for role in ("caller", "callee"):
        if not isinstance(observation[role], str) or observation[role] not in obj["instances"]:
            raise ValueError(f"执行记录引用未知实例：{role}")
    if not isinstance(observation["operation"], str) or not observation["operation"].strip():
        raise ValueError("缺少已观测的操作")
    if observation["outcome"] != "accepted":
        raise ValueError("此类观察记录操作在指定执行中获准")
    if not isinstance(obj["evidence"], list) or not obj["evidence"] or case_dir is None:
        raise ValueError("执行观察需要可核验的本案附件")
    registered = {a["path"]: a.get("sha256") for a in case["assets"]}
    for ref in obj["evidence"]:
        object_fields(ref, ("path", "sha256"), ("excerpt",))
        name = ref["path"]
        if not isinstance(name, str):
            raise ValueError("证据路径须为字符串")
        path = PurePosixPath(name)
        if (name != path.as_posix() or not path.is_relative_to("description/assets") or ".." in path.parts
                or path.is_relative_to(DIRECTORY)):
            raise ValueError(f"证据须引用本案已有的原始附件：{name}")
        if not isinstance(ref["sha256"], str) or registered.get(f"{case['directory']}/{name}") != ref["sha256"]:
            raise ValueError(f"证据与已登记附件不符：{name}")
        file = case_dir.resolve() / path
        if file.resolve() != file or not file.is_file():
            raise ValueError(f"缺少原始附件或路径被重定向：{name}")
        data = file.read_bytes()
        if hashlib.sha256(data).hexdigest() != ref["sha256"]:
            raise ValueError(f"证据文件哈希不符：{name}")
        if "excerpt" in ref:
            excerpt = ref["excerpt"]
            object_fields(excerpt, ("start_line", "end_line", "text"))
            start, end = excerpt["start_line"], excerpt["end_line"]
            number(start, 1)
            number(end, start)
            lines = data.decode("utf-8").splitlines()
            if end > len(lines) or "\n".join(lines[start - 1:end]) != excerpt["text"]:
                raise ValueError(f"证据摘录与指定行不符：{name}")


def validate(data: bytes, case: dict, *, case_dir: Path | None = None) -> None:
    obj = json.loads(data, object_pairs_hook=unique_object)
    is_observation = isinstance(obj, dict) and obj.get("kind") == "execution_observation"
    payload_fields = ("kind", "observation", "evidence") if is_observation else ("storage",)
    object_fields(obj, ("schema_version", "at", "instances", *payload_fields))
    if type(obj["schema_version"]) is not int or obj["schema_version"] != 2:
        raise ValueError("storage snapshot 需要 schema_version 2")
    prefix = case["directory"] + "/"
    units = {s["path"][len(prefix):] for s in case.get("source_files", [])
             if s["path"].startswith(prefix + "buggy/") and s["path"].endswith(".sol")}
    instances = obj["instances"]
    if not isinstance(instances, dict) or not instances:
        raise ValueError("需要至少一个实例")
    addresses = set()
    for alias, instance in instances.items():
        if not alias or alias != alias.strip() or not alias.isprintable():
            raise ValueError(f"无效实例 ID：{alias}")
        object_fields(instance, ("address",), ("source_unit", "contract"))
        address = instance["address"]
        hex_bytes(address, 20)
        if address in addresses:
            raise ValueError("同一地址不能重复命名")
        addresses.add(address)
        if "source_unit" in instance or "contract" in instance:
            check_source(instance.get("source_unit"), instance.get("contract"), units)
    if is_observation:
        validate_observation(obj, case, case_dir)
        return
    validate_point(obj["at"])
    if not isinstance(obj["storage"], list) or not obj["storage"]:
        raise ValueError("需要至少一条实际观测的存储槽")
    slots = set()
    fields_by_instance = {alias: set() for alias in instances}
    for row in obj["storage"]:
        object_fields(row, ("instance", "slot", "word"), ("fields",))
        instance = row["instance"]
        if not isinstance(instance, str) or instance not in instances:
            raise ValueError(f"未声明的实例：{instance}")
        hex_bytes(row["slot"], 32)
        hex_bytes(row["word"], 32)
        identity = (instance, row["slot"])
        if identity in slots:
            raise ValueError("同一快照内的实例、槽组合必须唯一")
        slots.add(identity)
        validate_fields(row.get("fields", []), int(row["word"], 16), units, fields_by_instance[instance])

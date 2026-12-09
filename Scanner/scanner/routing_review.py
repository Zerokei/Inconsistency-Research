"""Request encoding for the published routing and forwarding review protocols."""

import json


LEGACY_FIELDS = ("model", "reasoning", "tools", "store", "max_output_tokens", "instructions", "input", "text")
REVIEW_FIELDS = ("model", "instructions", "input", "reasoning", "tools", "store", "max_output_tokens", "text")
TAINT_FIELDS = {"A1":LEGACY_FIELDS,"B2":LEGACY_FIELDS,"B3":REVIEW_FIELDS,"C1":LEGACY_FIELDS}


def taint_request(key, task, profile):
    style = profile["text"]["format"]
    schema = style["schema"]
    properties = {}
    for name in schema["required"]:
        prop = schema["properties"][name]
        properties[name] = {kind: prop[kind] for kind in ("type", "enum", "items") if kind in prop}
    schema = {"type":schema["type"],"properties":properties,"required":schema["required"],
              "additionalProperties":schema["additionalProperties"]}
    text = {
        "format": {
            "type": style["type"],
            "name": style["name"],
            "strict": style["strict"],
            "schema": schema,
        }
    }
    instructions = profile["instructions"]
    if task.get("downstream"):
        instructions = instructions.replace("原始行号", "文档行号")
        instructions += ("\nsource_lines 引用 documents 中显示的行号，document_line_map 可还原源文件行号。"
                         "仅在下游记录列明的场景、阶段和查询参数下判断。动态指令列出的方法是可选范围。"
                         "caller_selected 表示调用目标由入口参数或调用者决定，只依据已有源码认定权限或资产。")
    fields = {**profile, "instructions":instructions, "input": json.dumps(task, ensure_ascii=False), "text": text}
    return {name: fields[name] for name in TAINT_FIELDS[key]}


def request_bytes(stage, body):
    if stage == "decider":
        return (json.dumps(body, ensure_ascii=False, indent=2) + "\n").encode()
    return json.dumps(body, ensure_ascii=False).encode()

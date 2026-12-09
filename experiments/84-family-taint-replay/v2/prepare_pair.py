"""Freeze an independent paired arm with the same 24 source tasks."""
from pathlib import Path
import hashlib
import json

here = Path(__file__).resolve().parent
first = here.parent
prompt = (first/"prompt.txt").read_text() + """
裁决对象固定为 observations.entry 对应入口所实现的这项效果。confirmed 唯一含义是该入口存在所问的越权。若证明授权有效、行为合法，应选 refuted。若无法区分，选 unresolved。不要将“确认存在授权检查”写为 confirmed。related_lines 与其他源码块可用作证据；若另一个入口存在风险，只有本入口实际通向该步骤且产生同一未授权效果，才可归于本入口。每个任务只裁决这个命题。
"""
(here/"prompt.txt").write_text(prompt)
tasks = (first/"inputs.json").read_bytes()
(here/"inputs.json").write_bytes(tasks)
m = json.loads((first/"manifest.json").read_bytes())
m["prompt_sha256"] = hashlib.sha256(prompt.encode()).hexdigest()
m["arm"] = "paired-v2-polarity-entry"
(here/"manifest.json").write_text(json.dumps(m,ensure_ascii=False,indent=2)+"\n")

"""Offline provenance regression for same-body, different-origin context inputs."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
spec = importlib.util.spec_from_file_location("context_v2", RUN / "tools/with_context_v2.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.RUN = HERE / "context-fixture"
body = "BEGIN SOURCE unit_001.sol\n00001 | contract WholeContract {}\nEND SOURCE unit_001.sol\n"
sha = hashlib.sha256(body.encode()).hexdigest()
identifier = "input-" + sha[:20]
parent = module.RUN / "inputs" / identifier
parent.mkdir(parents=True, exist_ok=True)
(parent / "source.txt").write_text(body)
origins = []
for name in ("one", "two"):
    metadata = {"input_id": identifier, "prompt_sha256": sha, "maximum_prompt_chars": 1500000,
                "source_root": f"fixture/{name}", "source_files": []}
    origin = parent / f"origin-{name}.json"
    origin.write_text(json.dumps(metadata))
    origins.append(origin)
context = module.RUN / "context.txt"
context.write_text("Neutral historical execution semantics.\n")
a = module.add_context(identifier, context, origins[0])
b = module.add_context(identifier, context, origins[1])
assert a["input_id"] == b["input_id"]
assert a["origin_manifest"] != b["origin_manifest"]
assert a["source_root"] == "fixture/one" and b["source_root"] == "fixture/two"
assert json.loads((module.ROOT / b["origin_manifest"]).read_text())["source_root"] == "fixture/two"
value = (module.RUN / "inputs" / a["input_id"] / "source.txt").read_text()
assert value.endswith(body)
assert value.startswith("BEGIN EVALUATION ENVIRONMENT\n" + context.read_text())
bad = parent / "origin-invalid.json"
bad.write_text(json.dumps({"input_id": "input-invalid", "prompt_sha256": sha}))
try:
    module.add_context(identifier, context, bad)
except ValueError:
    rejected = True
else:
    rejected = False
assert rejected
report = {"checks_passed": 7, "same_body_different_origin_provenance_verified": True,
          "source_body_intact": True, "wrong_parent_origin_rejected": True,
          "context_builder_sha256": hashlib.sha256((RUN / "tools/with_context_v2.py").read_bytes()).hexdigest()}
(HERE / "context-v2-verification.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report))

"""Offline supplied-source preflight of both PT draw snapshots; no detector access."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
spec = importlib.util.spec_from_file_location("builder_v4", RUN / "tools/build_input_v4.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
rows = []
for root in sorted((RUN / "acquisition/shared/pt-draw").iterdir()):
    if not root.is_dir():
        continue
    meta = builder.build(root, output_root=HERE / "inputs-v4")
    rows.append({"revision": root.name, "input_id": meta["input_id"], "source_file_count": meta["source_file_count"],
                 "unresolved_imports": meta["unresolved_imports"], "origin_manifest": meta["origin_manifest"],
                 "inferred_ancestor_fallbacks": [row for row in meta["import_resolution"] if row.get("unavailable_inferred_remappings")]})
report = {"builder_sha256": hashlib.sha256((RUN / "tools/build_input_v4.py").read_bytes()).hexdigest(),
          "snapshots": rows, "no_model_or_compiler_calls": True}
(HERE / "pt-draw-preflight-v4.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({"snapshots": [{"revision": row["revision"], "files": row["source_file_count"],
      "unresolved": len(row["unresolved_imports"]), "inferred_ancestor_fallbacks": len(row["inferred_ancestor_fallbacks"])} for row in rows]}))

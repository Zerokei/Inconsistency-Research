"""Read-only target-import diagnostics; never changes supplied source scope."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
ROOT = RUN.parents[3]
manifest_path = RUN / "acquisition/shared/final-inputs-c4.v2.json"
manifest = json.loads(manifest_path.read_text())
rows = []
for case in manifest["cases"]:
    source_manifest = json.loads((ROOT / case["source_pair_manifest"]).read_text())
    original = next(row for row in source_manifest.get("pairs", source_manifest.get("cases", [])) if row["case_id"] == case["case_id"])
    for version, source in case["sources"].items():
        metadata = json.loads((ROOT / source["origin_manifest"]).read_text())
        supplied = {row["source_path"] for row in metadata["source_files"]}
        seeds = [row["path"] for row in original["sources"][version].get("files", []) if row["path"].endswith(".sol")]
        graph = {}
        for edge in metadata.get("import_resolution", []):
            if edge.get("target"):
                graph.setdefault(edge["file"], set()).add(edge["target"]["path"])
        closure = set(seeds)
        pending = list(seeds)
        while pending:
            for target in graph.get(pending.pop(), set()):
                if target not in closure:
                    closure.add(target)
                    pending.append(target)
        within = [row for row in metadata["unresolved_imports"] if row["file"] in closure]
        outside = [row for row in metadata["unresolved_imports"] if row["file"] not in closure]
        row = {"case_id": case["case_id"], "version": version, "input_id": source["input_id"],
               "origin_manifest": source["origin_manifest"], "target_seed_files": seeds,
               "target_seed_files_missing_from_body": sorted(set(seeds) - supplied),
               "resolved_target_import_closure": sorted(closure),
               "unresolved_within_target_closure": within, "unresolved_outside_target_closure": outside,
               "whole_supplied_import_graph_resolved": not metadata["unresolved_imports"],
               "within_size_limit": metadata["within_size_limit"],
               "qualification_decision": case.get("qualification_decision")}
        row["target_static_import_closure_resolved"] = bool(seeds) and not within and not row["target_seed_files_missing_from_body"]
        rows.append(row)
result = {"source_manifest": str(manifest_path.relative_to(ROOT)), "source_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
          "method": "Closure from acquisition target Solidity files through recorded resolved import edges. Only evaluation qualification; no scope filtering of model input, no compiler/model, no validation output.",
          "limitations": "Import closure alone does not prove runtime external-callee semantics, deployments or complete AC correctness. Other supplied files remain in the actual model input; their diagnostics remain visible.",
          "rows": rows}
(HERE / "c4-target-closure-v2.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps([{"case_id": row["case_id"], "version": row["version"], "target_closure_resolved": row["target_static_import_closure_resolved"],
                   "closure_files": len(row["resolved_target_import_closure"]), "outside_unresolved": len(row["unresolved_outside_target_closure"])}
                  for row in rows if row["case_id"] in {"maple-h1", "lens-m3", "revert-lend-h4", "decent-bridge-h1"}]))

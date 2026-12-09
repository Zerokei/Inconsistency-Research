"""Provide a neutral source map for the locally patched variant."""
from pathlib import Path
import json

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
OLD = "Controller.f745a360.sol"
NEW = "Controller.f745a360.local-allowedvaults-check.sol"
BASE = "assets/fixed/local-patch-20261030"

fixed = json.loads((RUN / "prepared/fixed-version.json").read_text())
parent = ROOT / "datasets/test_cases/yaxis-m13/description/assets/fixed/context-20261030/source-context.json"
context = json.loads(parent.read_text())
context["provenance"] = "local_derivative_of_registered_upstream_source_set"
context["parent_context"] = "assets/fixed/context-20261030/source-context.json"
context["local_patch"] = {key: fixed["local_derivation"][key] for key in ["version_id", "upstream_commit", "parent_source_sha256", "source_sha256", "patch_sha256", "patch_file", "upstream_archive"]}
for item in context["source_files"]:
    if item["dataset_path"].endswith("/fixed/" + OLD):
        item["dataset_path"] = item["dataset_path"].removesuffix(OLD) + NEW
        item["derived_from_sha256"] = fixed["local_derivation"]["parent_source_sha256"]
        item["sha256"] = fixed["local_derivation"]["source_sha256"]
        item["registered_sha256"] = item["sha256"]
        item["registered_byte_difference"] = "One local allowedVaults require added at the start of setCap; see patch file."
        item["provenance"] = "locally_patched"
        item["source_url_role"] = "upstream_base_not_exact_local_bytes"
fixed["source_context"] = BASE + "/source-context.json"
for name, data in [("source-context.json", context), ("fixed-version.json", fixed)]:
    (RUN / "prepared" / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
print("Prepared neutral source map for local variant")

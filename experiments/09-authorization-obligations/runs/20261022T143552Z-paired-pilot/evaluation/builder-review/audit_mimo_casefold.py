"""Read-only exact/casefold path audit; no renames, dependency guesses or compilation."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
ROOT = RUN.parents[3]
spec = importlib.util.spec_from_file_location("builder_v4", RUN / "tools/build_input_v4.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
rows = []
for source_root in sorted((RUN / "acquisition/shared/mimo").iterdir()):
    if not source_root.is_dir():
        continue
    primary, supplied = builder.source_files(source_root)
    supplied = set(supplied)
    for origin in primary:
        for imported in builder.solidity_imports(origin.read_text()):
            if not imported.startswith(("./", "../")):
                continue
            expected = (origin.parent / imported).resolve()
            if expected in supplied:
                continue
            candidates = sorted(path for path in supplied if str(path).casefold() == str(expected).casefold())
            if candidates:
                rows.append({"source_root": str(source_root.relative_to(ROOT)), "origin": str(origin.relative_to(ROOT)),
                    "import": imported, "status": "exact_import_unresolved_source_spelling_candidate_supplied",
                    "candidates": [{"path": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                    "bytes": path.stat().st_size, "is_primary_and_thus_full_body_supplied": path in primary} for path in candidates]})
result = {"rows": rows, "count": len(rows), "no_rename": True, "no_compilation_claim": True,
          "method": "Exact import path compared with supplied path catalogue, then casefold hints. A candidate is not an assumed resolved import."}
(HERE / "mimo-casefold-provenance.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({"casefold_imports": len(rows), "revisions": sorted({Path(row["source_root"]).name for row in rows}),
                  "all_candidate_bodies_primary": all(candidate["is_primary_and_thus_full_body_supplied"] for row in rows for candidate in row["candidates"])}))

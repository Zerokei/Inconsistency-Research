"""Independently resolve imports, including more specific nested-package contexts."""
from pathlib import Path
import json
import posixpath
import re

RUN = Path(__file__).resolve().parent


def check_root(root):
    units = {item["source_unit_path"]: item for item in root["files"]}
    errors = []
    count = 0
    for name, item in units.items():
        text = re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", (RUN / item["local_path"]).read_text())
        for target in re.findall(r'\bimport\s+(?:[^;]*?\bfrom\s*)?["\']([^"\']+)["\']\s*;', text):
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), target)) if target.startswith(".") else target
            matches = []
            for order, mapping in enumerate(root["remappings"] + root.get("nested_remappings", [])):
                left, right = mapping.split("=", 1)
                context = ""
                if ":" in left:
                    context, left = left.split(":", 1)
                    if not name.startswith(context):
                        continue
                if target.startswith(left):
                    matches.append((len(left), len(context), order, posixpath.normpath(right + target[len(left):])))
            resolved = max(matches)[3] if matches else target
            if resolved not in units:
                errors.append({"importer": name, "import": target, "target": resolved})
            count += 1
    return {"name": root["name"], "source_units": len(units), "imports_checked": count, "errors": errors}


if __name__ == "__main__":
    roots = json.loads((RUN / "vault-claimer/resolved-compiler-roots.json").read_text())["compiler_roots"]
    results = [check_root(root) for root in roots]
    report = {"status": "passed" if all(not root["errors"] for root in results) else "failed", "compiler_roots": results, "compiler_executed": False}
    (RUN / "preflight-imports.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    assert report["status"] == "passed"

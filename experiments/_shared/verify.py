"""Verify saved experiments while keeping their historical layout out of the root.

Run with ``uv run --offline python experiments/_shared/verify.py``. All child
commands are fixed, read-only verifiers; no model or deployment command is run.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


sys.dont_write_bytecode = True
SHARED = Path(__file__).resolve().parent
ROOT = SHARED.parents[1]
sys.path.insert(0, str(SHARED))
from src.legacy_layout import materialize_legacy_paths

EXPERIMENTS = {
    "05": "05-source-rule-recovery",
    "06": "06-graph-authorization",
    "07": "07-compact-graph",
    "08": "08-benddao-graph",
}
IGNORED = {".git", ".venv", ".pytest_cache", ".sites-runtime", "__pycache__",
           "node_modules", "vulnerability-atlas.git", ".cache", "archives"}


def _ignore(path, names):
    ignored = IGNORED.intersection(names)
    if Path(path) == ROOT / "datasets":
        # Historical checkouts use the pre-flat raw/curated paths. Recreate
        # those from the frozen archive rather than copying live dataset data.
        ignored = ignored | {"raw", "curated", "test_cases", "excluded_cases"}
    if Path(path) == ROOT / "experiments":
        ignored = ignored | {"09-authorization-obligations"}
    return ignored


def _run(identifier: str, command: list[str], repository: Path) -> dict:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((str(repository / "experiments/_shared"), str(repository)))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(command, cwd=repository, env=env, capture_output=True, text=True)
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        result = {"stdout": completed.stdout, "stderr": completed.stderr}
    success_field = {"checkpoint": "runtime_checks_passed", "05": "all_passed",
                     "06": "all_integrity_checks_passed", "07": "all_integrity_checks_passed",
                     "08": "all_passed", "09": "passed"}[identifier]
    passed = completed.returncode == 0 and isinstance(result, dict) and result.get(success_field) is True
    if identifier == "09" and isinstance(result, dict):
        result = {"passed": result.get("passed"),
                  "verification": result.get("verification", result),
                  "temporary_historical_repository_view": result.get("layout_context", {}).get("temporary_historical_repository_view", False)}
    return {"id": identifier, "passed": passed,
            "exit_code": completed.returncode, "result": result,
            **({"stderr": completed.stderr} if completed.stderr else {})}


def verify(selected: list[str]) -> dict:
    checks = []
    historical = [identifier for identifier in selected if identifier != "09"]
    if historical:
        with tempfile.TemporaryDirectory(prefix="research-saved-verification-") as temporary:
            view = Path(temporary) / "repository"
            # Independent bytes avoid writes through hardlinks to frozen inputs.
            # Experiment 09 owns its own isolated full verification wrapper below.
            shutil.copytree(ROOT, view, symlinks=True, ignore=_ignore, copy_function=shutil.copy2)
            materialize_legacy_paths(
                view,
                archive_path=ROOT / "misc/archives/datasets-before-flat-20261029.tar.gz",
            )
            for identifier in historical:
                if identifier == "checkpoint":
                    command = [sys.executable, "-B", "-m", "src.checkpoint"]
                else:
                    script = view / "experiments" / EXPERIMENTS[identifier] / "tools/verify.py"
                    command = [sys.executable, "-B", str(script)]
                    if identifier == "08":
                        command.append("--manifest")
                checks.append(_run(identifier, command, view))
    if "09" in selected:
        script = ROOT / "experiments/09-authorization-obligations/tools/verify_saved.py"
        checks.append(_run("09", [sys.executable, "-B", str(script)], ROOT))
    return {"passed": all(row["passed"] for row in checks), "model_calls": 0,
            "temporary_historical_paths_only": True, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", choices=["checkpoint", *EXPERIMENTS, "09"], action="append")
    args = parser.parse_args()
    try:
        result = verify(list(dict.fromkeys(args.experiment or ["checkpoint", *EXPERIMENTS, "09"])))
    except Exception as exc:
        result = {"passed": False, "model_calls": 0, "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_saved_experiment_verifies_offline():
    verifier = load("ac14_test_verify", HERE / "tools" / "verify.py")
    result = verifier.verify()
    assert result["status"] == "ok", result["errors"]
    assert result["validation_attempts"] == 18
    assert result["validation_statuses"] == {"ok": 15, "unknown": 3}
    assert result["model_invoked"] is False


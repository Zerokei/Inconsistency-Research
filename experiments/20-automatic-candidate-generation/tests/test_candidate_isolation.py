from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "experiments/20-automatic-candidate-generation/tools"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_focus_projected_fields_cannot_change_candidates(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    generator = load_module("exp20_generate_candidates", TOOLS / "generate_candidates.py")
    facts_path = (
        ROOT
        / "experiments/19-lane-only-unified-replay/results/lane-only-v1/sample-011/facts.json"
    )
    config_path = ROOT / "experiments/20-automatic-candidate-generation/config/structural-ranking-v1.json"
    facts = json.loads(facts_path.read_text(encoding="utf-8"))
    config = json.loads(config_path.read_text(encoding="utf-8"))
    baseline = generator.generate_from_facts(facts, config)
    mutated = copy.deepcopy(facts)
    for field in (
        "capsules",
        "functions",
        "guards",
        "effects",
        "call_edges",
        "data_edges",
        "lifecycle_facts",
        "unresolved",
    ):
        mutated[field] = [{"deliberate": "focus-dependent mutation", "field": field}]
    assert generator.generate_from_facts(mutated, config) == baseline


def test_score_is_lexically_invariant(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    generator = load_module("exp20_generate_candidates_lexical", TOOLS / "generate_candidates.py")
    config_path = ROOT / "experiments/20-automatic-candidate-generation/config/structural-ranking-v1.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    counts = {
        "state_writes": 2,
        "effects": 3,
        "call_edges": 1,
        "unresolved": 1,
        "guards": 0,
        "modifiers": 0,
        "data_edges": 8,
    }
    first = generator.score_features(counts, config)
    second = generator.score_features(dict(counts), config)
    assert first == second

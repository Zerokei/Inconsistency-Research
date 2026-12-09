from __future__ import annotations

import importlib.util
from pathlib import Path


EXPERIMENT = Path(__file__).resolve().parents[1]
ROOT = EXPERIMENT.parents[1]


def load_module():
    path = EXPERIMENT / "tools" / "aggregate.py"
    spec = importlib.util.spec_from_file_location("ac12_aggregate", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


aggregate = load_module()


def test_token_usage_sum_preserves_separately_reported_counters():
    assert aggregate.sum_token_usage({
        "policy": {"input_tokens": 10, "output_tokens": 2},
        "detect": {"input_tokens": 20, "output_tokens": 4, "cached_input_tokens": 3},
    }) == {"cached_input_tokens": 3, "input_tokens": 30, "output_tokens": 6}


def test_aggregate_sample_scope_is_exactly_the_five_registered_groups():
    manifest = aggregate.read_json(EXPERIMENT / "manifest.json")
    spec = aggregate.read_json(EXPERIMENT / "evaluation" / "quickset-v1.json")
    assert sorted(group["sample_id"] for group in manifest["groups"]) == aggregate.EXPECTED_SAMPLES
    assert sorted(group["sample_id"] for group in spec["groups"]) == aggregate.EXPECTED_SAMPLES
    assert sum(len(group["ground_truth"]) for group in spec["groups"]) == 8


def test_aggregate_writer_default_is_under_results_aggregates():
    expected = EXPERIMENT / "results" / "aggregates" / "final-v10-luna1-complete.json"
    assert expected.parent == EXPERIMENT / "results" / "aggregates"
    assert ROOT in expected.resolve().parents

"""Verify --rubric flag switches the judge system prompt."""
import importlib
import sys

import pytest


def test_select_judge_prompt_strict_returns_strict():
    from src.eval.judge import select_judge_prompt
    from src.prompts import STRICT_JUDGE_PROMPT
    assert select_judge_prompt("strict") is STRICT_JUDGE_PROMPT


def test_select_judge_prompt_lenient_returns_lenient():
    from src.eval.judge import select_judge_prompt
    from src.prompts import LENIENT_JUDGE_PROMPT
    assert select_judge_prompt("lenient") is LENIENT_JUDGE_PROMPT


def test_select_judge_prompt_unknown_raises():
    from src.eval.judge import select_judge_prompt
    with pytest.raises(ValueError, match="unknown rubric"):
        select_judge_prompt("medium")


def test_tier_simplified_to_hml_only():
    # After the refactor, classify_tier is gone; tier defaults to 1 for H/M, 2 for L.
    from src.eval import judge as detect_eval
    assert not hasattr(detect_eval, "classify_tier")
    assert not hasattr(detect_eval, "strip_below_threshold")

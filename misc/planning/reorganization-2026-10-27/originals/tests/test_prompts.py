"""Sanity tests for prompt strings — assert presence and key phrases."""
from src.prompts import DETECTION_PROMPT, LENIENT_JUDGE_PROMPT, STRICT_JUDGE_PROMPT


def test_detection_prompt_nonempty_and_mentions_ac():
    assert isinstance(DETECTION_PROMPT, str)
    assert len(DETECTION_PROMPT) > 200
    assert "access control" in DETECTION_PROMPT.lower()


def test_detection_prompt_has_file_marker_instruction():
    # Input is multi-file, the prompt must tell the model so.
    assert "file markers" in DETECTION_PROMPT.lower() or "concatenated" in DETECTION_PROMPT.lower()


def test_detection_prompt_fewshot_is_mint_not_ownable_constructor():
    # Spec §5.2: we replaced the faulty Ownable-constructor example with a mint-missing-modifier example.
    assert "function mint" in DETECTION_PROMPT
    assert "onlyOwner" in DETECTION_PROMPT
    # The faulty ACToolBench example (Ownable constructor flagged as AC issue) must NOT appear.
    assert "Function Ownable()" not in DETECTION_PROMPT


def test_lenient_judge_prompt_marks_itself_lenient():
    assert "LENIENT" in LENIENT_JUDGE_PROMPT


def test_lenient_judge_does_not_require_attack_path_match():
    # Lenient by definition does NOT demand attack-path match.
    text = LENIENT_JUDGE_PROMPT.lower()
    assert "do not need to verify" in text or "do not require" in text
    assert "attack path" in text


def test_strict_judge_prompt_unchanged_marker():
    # Strict prompt is the EVMbench-origin one. Check for a signature phrase.
    assert "Would fixing" in STRICT_JUDGE_PROMPT or "would fixing" in STRICT_JUDGE_PROMPT.lower()

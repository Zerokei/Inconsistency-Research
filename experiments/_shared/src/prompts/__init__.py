"""Prompt library. Each experiment may add its own prompt module here."""
from src.prompts.astra_medium_pilot_v1 import (
    ASTRA_PILOT_EVAL_BATCH_TEMPLATE,
    ASTRA_PILOT_EVAL_INSTRUCTIONS,
)
from src.prompts.baseline_v1 import (
    DETECTION_PROMPT,
    LENIENT_JUDGE_PROMPT,
    STRICT_JUDGE_PROMPT,
    FILE_MARKER_TEMPLATE,
    PROJECT_HEADER_TEMPLATE,
)
from src.prompts.rule_recovery_v1 import RULE_RECOVERY_INSTRUCTIONS
from src.prompts.graph_authorization_v1 import GRAPH_AUTHORIZATION_INSTRUCTIONS

__all__ = [
    "ASTRA_PILOT_EVAL_BATCH_TEMPLATE",
    "ASTRA_PILOT_EVAL_INSTRUCTIONS",
    "DETECTION_PROMPT",
    "LENIENT_JUDGE_PROMPT",
    "STRICT_JUDGE_PROMPT",
    "FILE_MARKER_TEMPLATE",
    "PROJECT_HEADER_TEMPLATE",
    "RULE_RECOVERY_INSTRUCTIONS",
    "GRAPH_AUTHORIZATION_INSTRUCTIONS",
]

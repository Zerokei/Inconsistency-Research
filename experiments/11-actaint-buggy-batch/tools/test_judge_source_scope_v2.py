"""Scope audits retain zero-match outcomes and protect human-confirmed findings."""
from copy import deepcopy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import judge_source_scope_v2 as scope
from test_judge_source_scope_v1 import fixture


def test_zero_positive_mock_findings_is_a_valid_scope_audit():
    result, plan = fixture()
    result['findings'] = [result['findings'][1]]
    result['errors'] = []
    old = deepcopy(result)
    projected = scope.project(result, plan)
    assert result == old
    assert projected['findings'] == old['findings']
    assert projected['sources'] == old['sources']
    assert projected['source_scope_projection']['excluded_findings'] == []
    assert projected['source_scope_projection']['excluded_report_blocks'] == ['B-1']
    assert projected['source_scope_projection']['clean_input_detection_rerun'] is False


def test_confirmed_extra_tp_cannot_be_discarded():
    result, plan = fixture()
    result['findings'][0]['status'] = 'extra_tp'
    with pytest.raises(ValueError, match='human decision'):
        scope.project(result, plan)

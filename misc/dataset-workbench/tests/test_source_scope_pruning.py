"""Scope removal preserves production bytes and cannot remove evidence silently."""
import html
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import source_scope_pruning as scope


RAW = (b"pragma solidity ^0.6.12;\r\n// File contracts/Vault.sol\r\n"
       b"contract Vault {}\r\n// File contracts/mocks/MockVault.sol\r\n"
       b"contract MockVault {}\r\n// File contracts/Router.sol\r\ncontract Router {}\r\n")


def test_production_bytes_are_exact_and_line_map_is_contiguous():
    filtered, mapping, sections = scope.prune(RAW, ["contracts/mocks/MockVault.sol"])
    assert filtered == b"".join(RAW.splitlines(keepends=True)[:3] + RAW.splitlines(keepends=True)[5:])
    assert mapping == {1: 1, 2: 2, 3: 3, 6: 4, 7: 5}
    assert sections[0]["contracts"] == ["MockVault"]


@pytest.mark.parametrize("selected", [["contracts/Vault.sol"], ["contracts/mocks/Missing.sol"],
                                       ["contracts/mocks/MockVault.sol"] * 2])
def test_invalid_scope_is_rejected(selected):
    with pytest.raises(ValueError):
        scope.prune(RAW, selected)


def test_evidence_intersection_is_rejected_even_if_endpoints_survive():
    _, mapping, _ = scope.prune(RAW, ["contracts/mocks/MockVault.sol"])
    with pytest.raises(ValueError, match="intersects"):
        scope.remap_span(3, 6, mapping)


def test_html_annotation_coordinates_follow_retained_code():
    _, mapping, _ = scope.prune(RAW, ["contracts/mocks/MockVault.sol"])
    legacy = html.escape(json.dumps({"start": 6, "end": 7, "notes": [{"from": 7}]}), quote=True)
    old = f'<article data-record-type="snippet" data-source-file="A.sol" data-start="6" data-end="7" data-legacy-json="{legacy}"><h3>A.sol:6-7</h3><span id="snippet-0-L7"><span class="line-no">7</span>contract Router {{}}</span></article>'
    new = scope.remap_html(old, "A.sol", mapping)
    assert 'data-start="4"' in new and 'data-end="5"' in new
    assert 'snippet-0-L5' in new and 'class="line-no">5</span>' in new
    assert 'A.sol:4–5' in new and 'contract Router {}' in new


def test_reference_display_already_rebound_is_not_remapped_twice():
    _, mapping, _ = scope.prune(RAW, ["contracts/mocks/MockVault.sol"])
    reference = scope.refs.START + '<a href="A.sol#L4">4–5</a>' + scope.refs.END
    old = '<article data-record-type="snippet" data-source-file="A.sol" data-start="6" data-end="7">' + reference + '</article>'
    new = scope.remap_html(old, "A.sol", mapping)
    assert reference in new and 'data-start="4"' in new

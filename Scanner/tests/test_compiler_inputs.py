from pathlib import Path
import subprocess

import pytest

from scanner.__main__ import CATALOG, file_coverage, select_detectors
from scanner.reporting import frontend_status


PACKAGE = Path(__file__).resolve().parents[1]


def test_import_path_precedes_flattened_alias_without_hiding_duplicates():
    probe = """
const assert=require('node:assert/strict');
const {standaloneViews}=require('./scanner/rules/116-source-ast.cjs');
const exact={path:'base/Unit.sol',text:'contract Real {}'};
const alias=path=>({path,text:'// File: base/Unit.sol\\ncontract Alias {}'});
function resolve(sources) {
  let result;
  const solc={version:()=> '0.8.25',compile:(_,callbacks)=>{
    result=callbacks.import('base/Unit.sol');
    return '{"errors":[{"severity":"error"}]}';
  }};
  standaloneViews(sources,solc,{});
  return result;
}
assert.equal(resolve([exact,alias('Flat.sol')]).contents,exact.text);
assert.ok(resolve([exact,{...exact}]).error);
assert.ok(resolve([alias('F.sol'),alias('G.sol')]).error);
"""
    subprocess.run(["node","-e",probe],cwd=PACKAGE,check=True)


def test_legacy_declarations_are_unavailable_to_active_detectors():
    sources = [{"path":"Unit.sol","role":"production"}]
    frontend = [{"path":"Unit.sol","mode":"legacy_ast","version":"0.4.10"}]
    for key in CATALOG:
        assert frontend_status(file_coverage(key,sources,frontend)) == "unavailable"


def test_retired_b1_is_absent_from_default_and_explicit_selection():
    assert "B1" not in select_detectors(None)
    with pytest.raises(ValueError, match="未知 Detector B1"):
        select_detectors("B2,B1")

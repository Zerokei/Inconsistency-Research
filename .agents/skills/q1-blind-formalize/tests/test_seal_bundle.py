"""Regression checks for original Solidity bytes and the neutral input boundary."""

import hashlib
import json
import runpy
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1]
seal = runpy.run_path(str(SKILL / "scripts/seal_bundle.py"))["seal"]
SOURCE = b"""pragma solidity ^0.8.20;
contract Specimen {
    // Fixed point comparison using gt(a, b).
    function getSpecimenOracle(uint a, uint b) public pure {
        assembly { if gt(a, b) {} }
    }
    function name() public pure returns (string memory) {
        return "Specimen";
    }
    function uri() public pure returns (string memory) {
        return "https://unit.invalid/GT";
    }
}
""".replace(b"\n", b"\r\n")


class BundleScopeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "input"
        self.root.mkdir()
        self.terms = self.root.parent / "terms.txt"
        self.terms.write_text("Specimen\n")
        self.source = self.root / "Unit.sol"
        self.source.write_bytes(SOURCE)

    def test_original_abi_strings_and_yul_are_preserved(self):
        manifest = seal(self.root, self.terms)
        self.assertEqual(manifest["files"], [["Unit.sol", hashlib.sha256(SOURCE).hexdigest()]])
        self.assertEqual(self.source.read_bytes(), SOURCE)

    def test_source_line_links_are_allowed(self):
        for anchor in (b"#L77", b"#L347-L356", b"#L347-356", b"#L687"):
            with self.subTest(anchor=anchor):
                content = SOURCE + b"// See https://github.com/org/repo/blob/abc/File.sol" + anchor
                self.source.write_bytes(content)
                manifest = seal(self.root, self.terms)
                self.assertEqual(manifest["files"], [["Unit.sol", hashlib.sha256(content).hexdigest()]])

    def test_source_annotations_are_rejected(self):
        for annotation in (b"// GT", b"/* @audit finding */", b"/**\n * fixed: annotation\n */",
                           b"// expected_verdict: SAFE", b"// L-01 finding", b"// H-01 vuln",
                           b"// M-02", b"// L77", b"// #L77", b"// fixed here", b"// buggy",
                           b"// See https://example.org/File.sol#L77 (L77)",
                           b"// See https://example.org/H-01/File.sol#L77"):
            with self.subTest(annotation=annotation):
                self.source.write_bytes(SOURCE + annotation)
                with self.assertRaisesRegex(ValueError, "assessment annotation"):
                    seal(self.root, self.terms)

    def test_names_brief_and_decoded_json_stay_strict(self):
        for name, content in (("GT.sol", ""), ("Specimen.sol", ""), ("fixed/Unit.sol", ""),
                              ("brief.md", "buggy"), ("brief.md", "GT"), ("brief.md", "Specimen"),
                              ("state.json", '{"\\u0047\\u0054":true}'),
                              ("state.json", json.dumps({"x": "PR123"})),
                              ("state.json", json.dumps({"x": "Specimen"}))):
            with self.subTest(name=name, content=content):
                path = self.root / name
                path.parent.mkdir(exist_ok=True)
                path.write_text(content)
                with self.assertRaisesRegex(ValueError, "disallowed marker"):
                    seal(self.root, self.terms)
                path.unlink()
                if path.parent != self.root:
                    path.parent.rmdir()

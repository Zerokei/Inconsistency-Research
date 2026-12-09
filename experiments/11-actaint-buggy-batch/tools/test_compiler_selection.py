from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from compiler_selection import Version, parse_pragma, select_version


class CompilerSelectionTests(unittest.TestCase):
    def evaluate(self, files: dict[str, str], installed: list[str], preferred: str | None = None, selected: list[str] | None = None):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, content in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
            return select_version(root, selected or list(files), installed, preferred)

    def test_caret_and_conjunction_choose_lowest_version_satisfying_whole_closure(self):
        result = self.evaluate(
            {"Root.sol": "pragma solidity ^0.8.1;", "deps/Lib.sol": "pragma solidity >=0.8.20 <0.9.0;"},
            ["0.8.1", "0.8.19", "0.8.20", "0.8.25", "0.9.0"],
        )
        self.assertEqual(result["selected"], "0.8.20")
        self.assertEqual(result["status"], "minimum_compatible_installed")

    def test_or_ranges_match_any_branch(self):
        alternatives = parse_pragma("^0.7.0 || >=0.8.10 <0.9.0")
        self.assertTrue(any(all({"=": v == b, ">=": v >= b, "<=": v <= b, ">": v > b, "<": v < b}[op] for op, b in alt) for alt in alternatives for v in [Version.parse("0.8.20")]))
        result = self.evaluate({"A.sol": "pragma solidity ^0.7.0 || >=0.8.10 <0.9.0;"}, ["0.8.9", "0.8.10", "0.8.20", "0.9.0"])
        self.assertEqual(result["selected"], "0.8.10")

    def test_comments_do_not_add_fake_pragmas(self):
        result = self.evaluate({"A.sol": "// pragma solidity 0.4.0;\n/* pragma solidity =0.5.1; */\npragma solidity ^0.8.4;"}, ["0.8.4", "0.8.20"])
        self.assertEqual(result["selected"], "0.8.4")
        self.assertEqual(len(result["constraints"]), 1)

    def test_verified_preferred_pin_wins_when_compatible(self):
        result = self.evaluate({"A.sol": "pragma solidity ^0.8.0;", "B.sol": "pragma solidity <0.9.0;"}, ["0.8.0", "0.8.21", "0.8.25"], preferred="0.8.25")
        self.assertEqual(result["selected"], "0.8.25")
        self.assertEqual(result["status"], "preferred_pin_satisfies_all")

    def test_preferred_conflict_is_reported_without_breaking_constraints(self):
        result = self.evaluate({"A.sol": "pragma solidity ^0.8.0;", "B.sol": "pragma solidity <0.8.20;"}, ["0.8.10", "0.8.19", "0.8.21"], preferred="0.8.21")
        self.assertEqual(result["selected"], "0.8.10")
        self.assertEqual(result["status"], "minimum_compatible_with_preferred_conflict")
        self.assertEqual(result["preferred_conflicts"][0]["type"], "preferred_pin_conflicts_with_closure_pragmas")

    def test_unrecognized_syntax_fails_closed(self):
        result = self.evaluate({"A.sol": "pragma solidity ^0.8.0, <0.9.0;"}, ["0.8.21"])
        self.assertIsNone(result["selected"])
        self.assertEqual(result["status"], "fail_closed_parse_or_source_error")

    def test_empty_intersection_and_missing_source_are_not_guessed(self):
        conflict = self.evaluate({"A.sol": "pragma solidity ^0.8.0;", "B.sol": "pragma solidity ^0.7.0;"}, ["0.8.21"])
        self.assertEqual(conflict["status"], "no_installed_compatible_version")
        missing = self.evaluate({"A.sol": "pragma solidity ^0.8.0;"}, ["0.8.21"], selected=["does-not-exist.sol"])
        self.assertIsNone(missing["selected"])
        self.assertEqual(missing["status"], "fail_closed_parse_or_source_error")

    def test_only_explicit_context_files_are_read(self):
        result = self.evaluate(
            {"root/A.sol": "pragma solidity ^0.8.20;", "unrelated-case/Bad.sol": "pragma solidity 0.4.0;"},
            ["0.8.20"], selected=["root/A.sol"],
        )
        self.assertEqual(result["selected"], "0.8.20")
        self.assertEqual([x["path"] for x in result["constraints"]], ["root/A.sol"])

    def test_context_hash_mismatch_fails_closed(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "A.sol").write_text("pragma solidity ^0.8.0;")
            result = select_version(root, [{"path": "A.sol", "sha256": "0" * 64}], ["0.8.21"])
            self.assertIsNone(result["selected"])
            self.assertEqual(result["status"], "fail_closed_parse_or_source_error")
            self.assertEqual(result["errors"][0]["error"], "source SHA-256 differs from context index")


if __name__ == "__main__":
    unittest.main()

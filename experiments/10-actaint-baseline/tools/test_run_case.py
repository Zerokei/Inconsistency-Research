"""Input-isolation checks for the host-side single-case entry point."""

import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("actaint_run_case", Path(__file__).with_name("run_case.py"))
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class CaseInputTests(unittest.TestCase):
    def test_selected_case_contains_registered_protocol_source_only(self):
        files, entry = runner.source_selection("dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report", None)
        self.assertEqual(len(files), 1)
        self.assertEqual(entry["input_disposition"], "protocol_source")
        self.assertIn("/buggy/", entry["path"])

    def test_excluded_case_cannot_be_selected(self):
        excluded = next((runner.REPOSITORY / "datasets/excluded_cases").iterdir()).name
        with self.assertRaisesRegex(ValueError, "frozen test_cases"):
            runner.source_selection(excluded, None)

    def test_known_public_reproduction_is_rejected_as_entrypoint(self):
        index = json.loads((runner.EXPERIMENT / "inputs/source-index.json").read_text())
        case, reproduction = next((c, f) for c in index["cases"] for f in c["source_files"] if f["input_disposition"] == "exclude_public_reproduction")
        relative = str(Path(reproduction["path"]).relative_to(Path("datasets/test_cases") / case["case_id"] / "buggy"))
        with self.assertRaisesRegex(ValueError, "eligible registered protocol source"):
            runner.source_selection(case["case_id"], relative)

    def test_key_in_url_is_rejected_before_a_run_can_start(self):
        with patch.dict("os.environ", {"ACTAINT_API_KEY": "synthetic-test-secret"}), self.assertRaisesRegex(ValueError, "embedded credentials"):
            runner.model_configuration("detect", "synthetic-model", "https://example.invalid/v1?key=unsafe")


if __name__ == "__main__":
    unittest.main()

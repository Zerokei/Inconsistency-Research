"""A2 must repair or report upstream evidence gaps before consulting either model."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scanner import review
from test_scanner import cli, receiver_input, receiver_response


class ReceiverPreflight(unittest.TestCase):
    def test_missing_evidence_never_reaches_cache_or_provider(self):
        original = receiver_input()
        for problem in ("coverage", "truncated", "unavailable", "missing_edge", "missing_decision", "omitted_fragment", "no_flag"):
            row = deepcopy(original)
            task = row["task"]
            c = task["coverage"]
            if problem == "coverage": del task["coverage"]
            if problem == "truncated": c.update(truncated=True, incomplete=True)
            if problem == "unavailable": c["locations"]["unavailable"] = 1
            if problem == "missing_edge": task["edges"][0]["site"] = None
            if problem == "missing_decision": del row["decision"]
            if problem == "omitted_fragment": row["decision"]["source_fragments"] = []
            if problem == "no_flag": del c["incomplete"]
            for mode in ({"live": False}, {"live": True}, {"static_only": True, "live": False}):
                with self.subTest(problem=problem, mode=mode), patch.object(review, "ask") as ask:
                    status, trail, answer = review.review("A2", row, cache=None, **mode)
                    self.assertEqual(status, "incomplete_task_context")
                    self.assertEqual(trail[0]["stage"], "evidence")
                    self.assertTrue(trail[0]["reason"])
                    self.assertIsNone(answer)
                    ask.assert_not_called()

    def test_complete_packet_obeys_all_four_decider_choices(self):
        choices = ("compliant", "out_of_scope", "concern", "insufficient")
        for choice in choices:
            response = receiver_response(choice)
            replies = [(response, {"stage": "decider"}), (None, {"stage": "taint", "status": "missing_receipt"})]
            with self.subTest(choice=choice), patch.object(review, "ask", side_effect=replies) as ask:
                status, _, _ = review.review("A2", receiver_input(), None, live=False)
                deferred = choice in {"compliant", "out_of_scope"}
                self.assertEqual(status, "filtered_decider" if deferred else "missing_receipt")
                self.assertEqual([c.args[0] for c in ask.call_args_list],
                                 ["decider"] if deferred else ["decider", "taint"])

    def test_cli_repacks_omitted_calls_and_reports_unfillable_excerpt(self):
        calls = "\n".join(f"function record{i}(address user) external {{ saved[user] = maker.make(); }}"
                          for i in range(33))
        source = """pragma solidity ^0.8.20;
contract Maker { uint n; function make() external returns(address){ ++n; return address(this); } }
interface IBook { function chosen(address who) external view returns(address); }
contract Book is IBook {
    Maker maker; mapping(address=>address) saved;
    function chosen(address who) public view returns(address) {return saved[who];}
""" + calls + """
}
contract Action { IBook book; function check(address candidate) external view {require(book.chosen(msg.sender)==candidate);} }
"""
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            file = base / "Book.sol"
            def scan(name, flags, code):
                output = base / name
                file.write_text(code)
                proc = cli("scan", file, "--detectors", "A2", *flags, "--output", output)
                self.assertTrue((output / "report.json").is_file(), proc.stderr)
                report = json.loads((output / "report.json").read_text())["detectors"]["A2"]
                item, = report["items"]
                return proc.returncode, report, item, (output / "report.md").read_text()

            _, _, frozen, _ = scan("frozen", ["--replay-frozen"], source)
            self.assertEqual(frozen["task"]["coverage"]["edges"], {"total": 33, "included": 32})
            self.assertTrue(frozen["task"]["coverage"]["truncated"])
            code, _, ready, _ = scan("ready", ["--static-only"], source)
            self.assertEqual(code, 0)
            self.assertEqual(ready["task"]["id"], frozen["task"]["id"])
            self.assertEqual(len(ready["decision"]["production_calls"]), 33)
            self.assertFalse(ready["task"]["coverage"]["incomplete"])
            self.assertEqual(ready["task"]["coverage"]["limits"]["maxEvidenceChars"], 48000)

            long_source = source.replace("++n;", "/*" + "x" * 49000 + "*/ ++n;")
            for name, flags in (("static-gap", ["--static-only"]), ("offline-gap", [])):
                code, report, item, markdown = scan(name, flags, long_source)
                self.assertEqual(code, 2)
                self.assertEqual(item["status"], "incomplete_task_context")
                self.assertIsNone(item["answer"])
                self.assertNotIn("decision", item)
                self.assertEqual(report["counts"]["unfinished_review_tasks"], 1)
                self.assertIn("片段截断", markdown)
                self.assertEqual([s["stage"] for s in item["stages"]], ["evidence"])

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


MODULE_PATH = Path(__file__).with_name("merge_retry_summaries.py")
SPEC = importlib.util.spec_from_file_location("merge_retry_summaries", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_json(path: Path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def summary(run_id, plan_sha, rows):
    return {
        "schema_version": 1,
        "run": {"run_id": run_id, "terminal": True},
        "inputs": {"plan_sha256": plan_sha},
        "summary": {"actual_cli_tasks": sum(x.get("actual_cli_task_artifact_count", 0) or 0 for x in rows)},
        "case_results_host_only": [{"case_id": "case-a", "roots": rows}],
    }


def plan(entries):
    return {
        "schema_version": 1, "bundle_root": ".", "source_map": "map.json",
        "context_index": {"path": "index.json", "sha256": "a" * 64},
        "compiler_selection": {"path": "compiler.json", "sha256": "b" * 64},
        "official_compiler_inventory": {"path": "compiler-list.json", "sha256": "c" * 64},
        "entries": entries,
    }


def entry(root_id, settings=None):
    return {
        "sample_id": "sample-00000000000000000000", "root_id": root_id,
        "source_dir": f"contexts/{root_id}", "entrypoint": "Contract.sol",
        "entrypoint_sha256": "d" * 64, "source_tree_sha256": "e" * 64,
        "compiler_version": "0.8.20", "compiler_sha256": "f" * 64,
        "compiler_settings": settings or {}, "remappings": [],
    }


def summary_row(root_id, status, status_class, tasks=0):
    e = entry(root_id)
    return {
        "root_id": root_id, "sample_id": e["sample_id"], "entrypoint": e["entrypoint"],
        "entrypoint_sha256": e["entrypoint_sha256"], "status": status,
        "status_class": status_class, "actual_cli_task_artifact_count": tasks,
        "artifacts": {},
    }


class MergeRetrySummaryTests(unittest.TestCase):
    def test_failed_roots_are_replaced_but_history_and_total_calls_remain(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            first_plan = write_json(d / "first-plan.json", plan([entry("root-a"), entry("root-b")]))
            retry_plan = write_json(d / "retry-plan.json", plan([entry("root-b")]))
            first = write_json(d / "first.json", summary("first", MODULE.sha256(first_plan), [
                summary_row("root-a", "completed", "success", 2),
                summary_row("root-b", "failed", "failure", 1),
            ]))
            retry = write_json(d / "retry.json", summary("retry", MODULE.sha256(retry_plan), [
                summary_row("root-b", "completed", "success", 2),
            ]))
            merged = MODULE.merge(first, retry, first_plan, retry_plan)
            self.assertEqual(merged["counts"]["retry_roots"], 1)
            self.assertEqual(merged["counts"]["cli_tasks_total_attempted"], 5)
            self.assertEqual(merged["counts"]["final_case_status_counts"], {"complete": 1})
            row_b = next(x for x in merged["roots"] if x["root_id"] == "root-b")
            self.assertEqual(row_b["first_attempt"]["status_class"], "failure")
            self.assertEqual(row_b["final_status_class"], "success")

    def test_rejects_retry_plan_that_includes_first_run_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            first_plan = write_json(d / "first-plan.json", plan([entry("root-a"), entry("root-b")]))
            retry_plan = write_json(d / "retry-plan.json", plan([entry("root-a"), entry("root-b")]))
            first = write_json(d / "first.json", summary("first", MODULE.sha256(first_plan), [
                summary_row("root-a", "completed", "success"),
                summary_row("root-b", "failed", "failure"),
            ]))
            retry = write_json(d / "retry.json", summary("retry", MODULE.sha256(retry_plan), [
                summary_row("root-a", "completed", "success"),
                summary_row("root-b", "completed", "success"),
            ]))
            with self.assertRaises(MODULE.MergeError):
                MODULE.merge(first, retry, first_plan, retry_plan)

    def test_rejects_missing_failed_root_or_wrong_plan_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            first_plan = write_json(d / "first-plan.json", plan([entry("root-a"), entry("root-b")]))
            retry_plan = write_json(d / "retry-plan.json", plan([entry("root-b")]))
            first = write_json(d / "first.json", summary("first", MODULE.sha256(first_plan), [
                summary_row("root-a", "completed", "success"),
                summary_row("root-b", "failed", "failure"),
            ]))
            missing = write_json(d / "missing.json", summary("retry", MODULE.sha256(retry_plan), []))
            with self.assertRaises(MODULE.MergeError):
                MODULE.merge(first, missing, first_plan, retry_plan)
            wrong_hash = write_json(d / "wrong-hash.json", summary("retry", "0" * 64, [
                summary_row("root-b", "failed", "failure"),
            ]))
            with self.assertRaises(MODULE.MergeError):
                MODULE.merge(first, wrong_hash, first_plan, retry_plan)

    def test_rejects_identity_change_between_parent_and_retry_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            first_plan_doc = plan([entry("root-a"), entry("root-b")])
            retry_entry = entry("root-b")
            retry_entry["compiler_settings"] = {"viaIR": True}
            first_plan = write_json(d / "first-plan.json", first_plan_doc)
            retry_plan = write_json(d / "retry-plan.json", plan([retry_entry]))
            first = write_json(d / "first.json", summary("first", MODULE.sha256(first_plan), [
                summary_row("root-a", "completed", "success"),
                summary_row("root-b", "failed", "failure"),
            ]))
            retry = write_json(d / "retry.json", summary("retry", MODULE.sha256(retry_plan), [
                summary_row("root-b", "completed", "success"),
            ]))
            with self.assertRaises(MODULE.MergeError):
                MODULE.merge(first, retry, first_plan, retry_plan)

    def test_accepts_terminal_retry_root_still_pending_without_erasing_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            first_plan = write_json(d / "first-plan.json", plan([entry("root-a"), entry("root-b")]))
            retry_plan = write_json(d / "retry-plan.json", plan([entry("root-b")]))
            first = write_json(d / "first.json", summary("first", MODULE.sha256(first_plan), [
                summary_row("root-a", "completed", "success"),
                summary_row("root-b", "failed", "failure"),
            ]))
            retry = write_json(d / "retry.json", summary("retry", MODULE.sha256(retry_plan), [
                summary_row("root-b", "not_started", "pending"),
            ]))
            merged = MODULE.merge(first, retry, first_plan, retry_plan)
            row = next(x for x in merged["roots"] if x["root_id"] == "root-b")
            self.assertEqual(row["first_attempt"]["status_class"], "failure")
            self.assertEqual(row["final_status_class"], "pending")


if __name__ == "__main__":
    unittest.main()

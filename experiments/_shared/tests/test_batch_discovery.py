"""Tests for the new project-level (GT, report) discovery."""
from pathlib import Path

from src.detection.batch import discover_baseline_pairs


FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "baseline_layout"


def test_discover_finds_both_datasets():
    pairs = discover_baseline_pairs(
        result_root=FIXTURE_ROOT / "result_root",
        dataset_root=FIXTURE_ROOT / "dataset_root",
        model_label="claude",
    )
    assert len(pairs) == 2
    audits = {p.audit_name for p in pairs}
    assert audits == {"audit-A", "chain@addr"}


def test_discover_attaches_dataset_name_to_audit():
    pairs = discover_baseline_pairs(
        result_root=FIXTURE_ROOT / "result_root",
        dataset_root=FIXTURE_ROOT / "dataset_root",
        model_label="claude",
    )
    by_audit = {p.audit_name: p for p in pairs}
    assert by_audit["audit-A"].dataset == "Code4rena"
    assert by_audit["chain@addr"].dataset == "DeFiHackLabsCVEs"


def test_discover_resolves_gt_and_report_paths():
    pairs = discover_baseline_pairs(
        result_root=FIXTURE_ROOT / "result_root",
        dataset_root=FIXTURE_ROOT / "dataset_root",
        model_label="claude",
    )
    p = next(p for p in pairs if p.audit_name == "audit-A")
    assert p.report_path.name == "claude.txt"
    assert p.gt_path.name == "ground_truth.md"
    assert p.gt_path.exists()
    assert p.report_path.exists()


def test_discover_skips_when_report_missing(tmp_path):
    # If there's a GT but no report for that model, the audit is omitted.
    (tmp_path / "dataset_root/Code4rena/lonely/ground_truth").mkdir(parents=True)
    (tmp_path / "dataset_root/Code4rena/lonely/ground_truth/ground_truth.md").write_text("# empty\n## 2. Vulns\n")
    (tmp_path / "result_root/Code4rena/lonely").mkdir(parents=True)
    # No claude.txt — only codex.txt
    (tmp_path / "result_root/Code4rena/lonely/codex.txt").write_text("body")

    pairs = discover_baseline_pairs(
        result_root=tmp_path / "result_root",
        dataset_root=tmp_path / "dataset_root",
        model_label="claude",
    )
    assert pairs == []

from pathlib import Path

from src.detection.batch import parse_ground_truth


def test_verwa_h7_is_excluded():
    root = next(
        parent for parent in Path(__file__).resolve().parents
        if (parent / "datasets").is_dir() and (parent / "experiments").is_dir()
    )
    gt = root / "datasets/Code4rena/2023-08-verwa/ground_truth/ground_truth.md"
    assert parse_ground_truth(gt) == []


def test_unmarked_ground_truth_remains_included(tmp_path):
    gt = tmp_path / "ground_truth.md"
    gt.write_text("## 2. 漏洞函数讲解\n### 漏洞一（High，H1）：missing authorization\nDetails.\n## 3. References\n")
    assert [v.id for v in parse_ground_truth(gt)] == ["H1"]

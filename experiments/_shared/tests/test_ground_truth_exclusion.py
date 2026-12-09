import asyncio
from pathlib import Path

from src.detection.batch import parse_ground_truth
from src.artifacts import resolve_path
from src.detection import runner


def test_verwa_h7_is_excluded():
    root = next(
        parent for parent in Path(__file__).resolve().parents
        if (parent / "datasets").is_dir() and (parent / "experiments").is_dir()
    )
    gt = resolve_path(
        "datasets/Code4rena/2023-08-verwa/ground_truth/ground_truth.md", root,
    )
    assert parse_ground_truth(gt) == []


def test_retired_dataset_aliases_are_absent_but_read_paths_still_resolve():
    root = next(
        parent for parent in Path(__file__).resolve().parents
        if (parent / "datasets").is_dir() and (parent / "experiments").is_dir()
    )
    assert not (root / "datasets/raw").exists()
    for dataset in ("Code4rena", "DeFiHackLabsCVEs", "metadata"):
        canonical = root / "datasets/raw/2021-2024" / dataset
        assert not canonical.exists()
        assert not (root / "datasets" / dataset).exists()
        assert resolve_path(f"datasets/{dataset}/example.txt", root).as_posix().endswith(
            f"datasets/raw/2021-2024/{dataset}/example.txt"
        )


def test_unmarked_ground_truth_remains_included(tmp_path):
    gt = tmp_path / "ground_truth.md"
    gt.write_text("## 2. 漏洞函数讲解\n### 漏洞一（High，H1）：missing authorization\nDetails.\n## 3. References\n")
    assert [v.id for v in parse_ground_truth(gt)] == ["H1"]


def test_legacy_raw_runner_requires_explicit_ack_before_client_creation(monkeypatch, capsys):
    args = runner.build_parser().parse_args(
        ["--dataset", "Code4rena", "--model-label", "test", "--model-id", "test/model"]
    )
    assert args.legacy_raw_baseline is False

    def forbidden_client(*args, **kwargs):
        raise AssertionError("Raw-runner refusal must happen before creating a model client")

    monkeypatch.setattr(runner, "AsyncOpenAI", forbidden_client)
    assert asyncio.run(runner.run(args)) == 1
    captured = capsys.readouterr()
    assert "--legacy-raw-baseline" in captured.err
    assert "datasets/manifest.json" in captured.err

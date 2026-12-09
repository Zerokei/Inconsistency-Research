"""Tests for input_builder — project-level source concat with markers."""
from pathlib import Path

from src.detection.input_builder import build_project_input


FIXTURE = Path(__file__).parent / "fixtures" / "mini_audit"


def test_build_project_input_contains_both_files():
    out = build_project_input(FIXTURE)
    assert "contract A" in out
    assert "contract B" in out


def test_build_project_input_has_file_markers():
    out = build_project_input(FIXTURE)
    assert "===== FILE: A.sol =====" in out
    assert "===== FILE: B.sol =====" in out


def test_build_project_input_has_project_header():
    out = build_project_input(FIXTURE)
    assert "===== PROJECT: mini_audit =====" in out
    assert "===== FILES =====" in out
    # File list body (indented with "- ")
    assert "- A.sol" in out
    assert "- B.sol" in out


def test_build_project_input_deterministic_order():
    # Files must appear in the same sorted order for reproducibility.
    out1 = build_project_input(FIXTURE)
    out2 = build_project_input(FIXTURE)
    assert out1 == out2
    # A.sol comes before B.sol alphabetically.
    assert out1.index("===== FILE: A.sol =====") < out1.index("===== FILE: B.sol =====")


def test_build_project_input_errors_on_missing_source_code_dir(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        build_project_input(tmp_path / "nonexistent")


def test_build_project_input_errors_on_empty_source_code_dir(tmp_path):
    import pytest
    (tmp_path / "source_code").mkdir()
    with pytest.raises(ValueError, match="no .sol files"):
        build_project_input(tmp_path)

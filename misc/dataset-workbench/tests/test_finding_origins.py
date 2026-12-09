"""Verify finding-level lineage when a later admission is split."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import finding_origins


def test_ledger_tracks_current_ids_and_requires_evidence(tmp_path):
    wb = tmp_path / "misc/dataset-workbench"
    wb.mkdir(parents=True)
    ledger = wb / "GT_ADDITIONS.md"
    for name in ("admission", "split"):
        (wb / name).mkdir()
    (wb / "admission/applied.json").write_text("{}")
    (wb / "review.md").write_text("Frozen review")
    (wb / "split/plan.json").write_text(json.dumps({
        "old_to_new_ids": [{"old_id": "extra", "new_ids": ["first", "second"]}],
    }))
    events = [{"case_id": "sample", "run": f"misc/dataset-workbench/{name}"}
              for name in ("admission", "split")]
    manifest = {"reference_extension_runs": [{**events[0], "added_finding_ids": ["extra"]}],
                "reference_revision_runs": [events[1]],
                "evaluation_references": {"revisions": events}}
    row = "| Sample | `sample` | `%s` | 本系统报警 | 原资料已有 | [准入](admission/applied.json) · [复核](review.md) |\n"
    ledger.write_text(row % "first" + row % "second")
    assert finding_origins.validate(tmp_path, manifest, {"sample"}) == []

    ledger.write_text(row % "first" + row % "first" + row % "extra")
    (wb / "review.md").unlink()
    errors = finding_origins.validate(tmp_path, manifest, {"sample"})
    assert any("缺少" in e and "second" in e for e in errors)
    assert any("重复" in e and "first" in e for e in errors)
    assert any("失效的身份" in e and "extra" in e for e in errors)
    assert any("证据链接无效" in e for e in errors)

"""Read frozen experiment inputs at their pre-admission location."""
from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=8)
def _before_directories(root: Path, version: int) -> tuple[Path, ...]:
    manifest = json.loads((root / "datasets/manifest.json").read_bytes())
    return tuple((root / entry["decision"]).parent / "before"
                 for entry in manifest.get("case_imports", [])
                 if entry["registry_before"] == version)


def registry_input(root: Path, version: int, path: Path) -> Path:
    """Use the recorded parent bytes when a case or its ledger has since moved."""
    relative = path.resolve().relative_to(root)
    for directory in _before_directories(root, version):
        archived = directory / relative
        if archived.is_file():
            return archived
    return path

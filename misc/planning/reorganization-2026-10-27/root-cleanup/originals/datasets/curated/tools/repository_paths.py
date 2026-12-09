"""Locate the research repository that owns the frozen source datasets."""
from pathlib import Path


def find_repository_root(start: str | Path | None = None) -> Path:
    """Return the repository root containing both corpora and the atlas.

    Resolve symlinks before walking upward so calls through the legacy
    ``vulnerability-atlas`` compatibility link use the same canonical root.
    """
    current = Path(start or __file__).expanduser().resolve()
    if current.is_file() or not current.is_dir():
        current = current.parent

    for candidate in (current, *current.parents):
        required = (
            candidate / "pyproject.toml",
            candidate / "datasets" / "raw" / "2021-2024" / "Code4rena",
            candidate / "datasets" / "raw" / "2021-2024" / "DeFiHackLabsCVEs",
            candidate / "datasets" / "curated",
        )
        if (required[0].is_file() and all(path.is_dir() for path in required[1:])):
            return candidate

    raise RuntimeError(
        "Could not locate the research repository root from "
        f"{current}; expected pyproject.toml, datasets/raw/2021-2024 corpora, "
        "and datasets/curated/"
    )

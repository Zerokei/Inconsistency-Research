"""Build a single project-level prompt string from a Code4rena or
DeFiHackLabsCVEs audit directory.

Input layout expected:
    <audit_dir>/
      source_code/
        *.sol
        (arbitrary subdirs also scanned recursively)

Output:
    A single string containing a project header (name + sorted file list)
    followed by each file body wrapped in a file marker. The marker format
    is kept in lockstep with src.prompts so the detection prompt's
    "file markers" phrasing matches what the model actually sees.
"""

from pathlib import Path

from src.prompts import FILE_MARKER_TEMPLATE, PROJECT_HEADER_TEMPLATE


def build_project_input(audit_dir: Path) -> str:
    """Return the prompt body for one audit project."""
    src = audit_dir / "source_code"
    if not src.is_dir():
        raise FileNotFoundError(f"source_code directory not found: {src}")

    sol_files = sorted(p for p in src.rglob("*.sol") if p.is_file())
    if not sol_files:
        raise ValueError(f"no .sol files under {src}")

    # Relative display names (relative to source_code/), sorted.
    rel_names = [p.relative_to(src).as_posix() for p in sol_files]

    file_list_body = "\n".join(f"- {name}" for name in rel_names)
    header = PROJECT_HEADER_TEMPLATE.format(
        audit_name=audit_dir.name,
        file_list=file_list_body,
    )

    parts: list[str] = [header]
    for path, name in zip(sol_files, rel_names):
        parts.append(FILE_MARKER_TEMPLATE.format(filename=name))
        parts.append(path.read_text(encoding="utf-8", errors="replace"))
        parts.append("\n")

    return "".join(parts)

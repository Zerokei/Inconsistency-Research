"""Read the frozen dataset manifest and build neutral source inputs.

Ground truth and provenance are deliberately retained as registry metadata only;
``build_input`` emits audit/project context and registered Solidity bytes only.
"""

from __future__ import annotations

import hashlib
import json
import argparse
from pathlib import Path
from typing import Collection

from src.prompts import FILE_MARKER_TEMPLATE, PROJECT_HEADER_TEMPLATE


def _repository_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if ((parent / "datasets" / "manifest.json").is_file()
                or (parent / "datasets" / "curated" / "registry.v1.json").is_file()):
            return parent
    raise RuntimeError("cannot locate repository dataset manifest")


ROOT = _repository_root()
DEFAULT_REGISTRY = ROOT / "datasets" / "manifest.json"
VALID_STATUSES = {"classified", "difficult", "excluded", "unclassified"}
INPUT_SCOPE = "reviewed source files, not guaranteed full project/import closure"


class CuratedIntegrityError(ValueError):
    """The frozen registry or a registered source blob failed integrity checks."""


def bound_receiver(config: dict, from_instance: str, source_unit: str,
                   declaring_contract: str, field_name: str) -> dict | None:
    """Look up a resolved storage declaration. None leaves static ABI resolution available."""
    declaration = {"source_unit": source_unit, "declaring_contract": declaring_contract, "name": field_name}
    for edge in config["bindings"]:
        if edge["from_instance"] == from_instance and edge["field"] == declaration:
            target = edge["to_instance"]
            return {"instance": target, **config["instances"][target]}
    return None


class CuratedRegistry:
    def __init__(self, path: Path, data: dict, cases: list[dict]):
        self.path = path
        self.data = data
        self.cases = cases
        self._by_id = {case["case_id"]: case for case in cases}

    def get_case(self, case_id: str) -> dict:
        try:
            return self._by_id[case_id]
        except KeyError:
            raise KeyError(f"unknown curated case: {case_id}") from None

    def build_input(self, case_id: str) -> str:
        return build_case_input(self.get_case(case_id))

    def instance_bindings(self, case_id: str, *, root: Path | None = None) -> dict:
        """Return only the bindings registered in this manifest snapshot."""
        from src.detection.instance_bindings import load_instance_bindings

        case = self.get_case(case_id)
        asset_path = f"{case.get('directory')}/description/assets/instance-bindings.json"
        records = [a for a in case.get("assets", ()) if a["path"] == asset_path]
        if not records:
            return {"schema_version": 1, "instances": {}, "bindings": []}
        if len(records) != 1 or not records[0].get("sha256"):
            raise CuratedIntegrityError(f"invalid binding asset for {case_id}")
        return load_instance_bindings(case, root=ROOT if root is None else root, expected_sha256=records[0]["sha256"])


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def load_registry(
    registry_path: Path | str | None = None,
    *,
    statuses: Collection[str] | None = ("classified",),
) -> CuratedRegistry:
    """Load and validate the current manifest or a frozen v1 registry.

    The live registry selects the cases named by the current evaluation cohort.
    Frozen snapshots use their registered statuses. Pass ``statuses=None`` to
    inspect the entire archive. Only registered Solidity is sent to the model.
    """
    path = Path(registry_path).resolve() if registry_path else DEFAULT_REGISTRY.resolve()
    if not path.is_file():
        raise FileNotFoundError(f"dataset manifest not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("cases"), list):
        raise CuratedIntegrityError("unsupported or malformed dataset manifest")
    if data.get("input_scope") != INPUT_SCOPE:
        raise CuratedIntegrityError("unexpected dataset input scope")
    if data.get("schema_version") == 2:
        selected_cases = None
        if path == DEFAULT_REGISTRY.resolve() and statuses is not None and set(statuses) == {"classified"}:
            selection = json.loads((ROOT / "datasets/cohorts/current.json").read_bytes())
            cohort = (ROOT / selection["cohort"]).read_bytes()
            if _sha256(cohort) != selection["cohort_sha256"]:
                raise CuratedIntegrityError("current cohort hash mismatch")
            selected_cases = {alias.rsplit("/", 1)[0] for entry in json.loads(cohort)["included"].values()
                              for alias in entry["findings"]}
        return _load_manifest_v2(path, data, statuses, selected_cases)
    if data.get("schema_version") != 1:
        raise CuratedIntegrityError("unsupported or malformed curated registry")
    return _load_registry_v1(path, data, statuses)


def _load_registry_v1(
    path: Path, data: dict, statuses: Collection[str] | None,
) -> CuratedRegistry:
    """Validate archived v1 registry bytes without changing its semantics."""
    expected_inputs = {
        "cases": "cases.json",
        "classification": "classification.json",
        "detail_pages": "detail-pages.json",
        "source_manifest": "source-manifest.json",
    }
    input_hashes = data.get("curation_input_sha256")
    if not isinstance(input_hashes, dict) or set(input_hashes) != set(expected_inputs):
        raise CuratedIntegrityError("curation input hash manifest is missing or malformed")
    content_root = ROOT / "datasets" / "curated" / "content"
    for key, filename in expected_inputs.items():
        input_path = content_root / filename
        if not input_path.is_file() or _sha256(input_path.read_bytes()) != input_hashes[key]:
            raise CuratedIntegrityError(f"curation input hash mismatch: {filename}")
    requested = None if statuses is None else set(statuses)
    if requested is not None and not requested <= VALID_STATUSES:
        raise ValueError(f"unsupported curated status filter: {sorted(requested - VALID_STATUSES)}")
    curated_root = ROOT / "datasets" / "curated"
    source_root = curated_root / "sources"
    seen_ids = set()
    selected = []
    for case in data["cases"]:
        case_id = case.get("case_id")
        if not case_id or case_id in seen_ids:
            raise CuratedIntegrityError(f"missing or duplicate curated case id: {case_id!r}")
        seen_ids.add(case_id)
        status = case.get("status")
        if status not in VALID_STATUSES:
            raise CuratedIntegrityError(f"invalid status for {case_id}: {status!r}")
        file_by_path = {}
        for source in case.get("source_files", []):
            relative = source.get("path", "")
            if not relative.startswith("datasets/curated/sources/"):
                raise CuratedIntegrityError(f"source pack path outside curated/sources: {relative}")
            blob = (ROOT / relative).resolve()
            if not _inside(blob, source_root) or not blob.is_file():
                raise CuratedIntegrityError(f"missing or escaped source blob for {case_id}: {relative}")
            content = blob.read_bytes()
            if _sha256(content) != source.get("sha256") or blob.stem != source.get("sha256"):
                raise CuratedIntegrityError(f"source hash mismatch for {case_id}: {relative}")
            lines = content.decode("utf-8", errors="strict").splitlines()
            if len(lines) != source.get("line_count"):
                raise CuratedIntegrityError(f"source line count mismatch for {case_id}: {relative}")
            file_by_path[relative] = lines
        for snippet in case.get("snippets", []):
            source_path = snippet.get("source_path")
            if source_path not in file_by_path:
                raise CuratedIntegrityError(f"snippet source is unregistered for {case_id}: {source_path}")
            lines = file_by_path[source_path]
            start, end = snippet.get("start"), snippet.get("end")
            if not isinstance(start, int) or not isinstance(end, int) or start < 1 or end < start or end > len(lines):
                raise CuratedIntegrityError(f"snippet bounds invalid for {case_id}: {start}-{end}")
        if requested is None or status in requested:
            selected.append(case)
    return CuratedRegistry(path, data, selected)


def _manifest_path(root: Path, value: object, *, label: str) -> tuple[str, Path]:
    relative = value if isinstance(value, str) else ""
    candidate = Path(relative)
    if not relative or candidate.is_absolute():
        raise CuratedIntegrityError(f"invalid {label} path: {relative!r}")
    resolved = (root / candidate).resolve()
    if not _inside(resolved, root) or not resolved.is_file():
        raise CuratedIntegrityError(f"missing or escaped {label}: {relative}")
    return candidate.as_posix(), resolved


def _validate_hash(path: Path, expected: object, *, label: str) -> str:
    actual = _sha256(path.read_bytes())
    if not isinstance(expected, str) or actual != expected:
        raise CuratedIntegrityError(f"{label} hash mismatch: {path}")
    return actual


def _load_manifest_v2(
    path: Path, data: dict, statuses: Collection[str] | None, selected_cases: set[str] | None,
) -> CuratedRegistry:
    registry_version = data.get("registry_version")
    if not isinstance(registry_version, int) or registry_version < 2:
        raise CuratedIntegrityError("manifest schema v2 requires integer registry_version >= 2")
    requested = None if statuses is None else set(statuses)
    if requested is not None and not requested <= VALID_STATUSES:
        raise ValueError(f"unsupported curated status filter: {sorted(requested - VALID_STATUSES)}")
    root = ROOT.resolve()
    seen_ids: set[str] = set()
    selected: list[dict] = []
    for case in data["cases"]:
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id or case_id in seen_ids:
            raise CuratedIntegrityError(f"missing or duplicate curated case id: {case_id!r}")
        seen_ids.add(case_id)
        status = case.get("status")
        if status not in VALID_STATUSES:
            raise CuratedIntegrityError(f"invalid status for {case_id}: {status!r}")
        if selected_cases is not None and case_id not in selected_cases:
            continue
        bucket = "test_cases" if status == "classified" else "excluded_cases"
        directory = f"datasets/{bucket}/{case_id}"
        case_json_rel = f"{directory}/description/case.json"
        html_rel = f"{directory}/description/index.html"
        metadata_path = case.get("metadata_path", case.get("case_json"))
        detail_path = case.get("detail_path", case.get("description_html"))
        if (metadata_path != case_json_rel or detail_path != html_rel
                or case.get("case_json", case_json_rel) != case_json_rel
                or case.get("description_html", html_rel) != html_rel):
            raise CuratedIntegrityError(f"case detail paths mismatch for {case_id}")
        _, case_json_path = _manifest_path(root, case_json_rel, label="case metadata")
        _, html_path = _manifest_path(root, html_rel, label="case detail HTML")
        _validate_hash(case_json_path, case.get("metadata_sha256"), label="case metadata")
        _validate_hash(html_path, case.get("detail_sha256"), label="case detail HTML")
        try:
            metadata = json.loads(case_json_path.read_text(encoding="utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise CuratedIntegrityError(f"malformed case metadata for {case_id}: {exc}") from exc
        if metadata.get("case_id") != case_id:
            raise CuratedIntegrityError(f"case metadata identity mismatch for {case_id}")

        file_by_path: dict[str, list[str]] = {}
        manifest_sources: dict[str, str] = {}
        source_by_sha: dict[str, tuple[str, list[str]]] = {}
        for source in case.get("source_files", []):
            relative, source_path = _manifest_path(root, source.get("path"), label="registered source")
            prefix = f"datasets/{bucket}/{case_id}/buggy/"
            if not relative.startswith(prefix):
                raise CuratedIntegrityError(f"source path outside buggy input for {case_id}: {relative}")
            content = source_path.read_bytes()
            _validate_hash(source_path, source.get("sha256"), label=f"source for {case_id}")
            lines = content.decode("utf-8", errors="strict").splitlines()
            if len(lines) != source.get("line_count"):
                raise CuratedIntegrityError(f"source line count mismatch for {case_id}: {relative}")
            file_by_path[relative] = lines
            manifest_sources[relative] = source["sha256"]
            source_by_sha[source["sha256"]] = (relative, lines)

        metadata_sources = metadata.get("sources", [])
        if not isinstance(metadata_sources, list):
            raise CuratedIntegrityError(f"case metadata sources malformed for {case_id}")
        metadata_source_map = {}
        for source in metadata_sources:
            relative_path = source.get("path")
            if not isinstance(relative_path, str):
                raise CuratedIntegrityError(f"case metadata source path malformed for {case_id}")
            resolved = (case_json_path.parent / relative_path).resolve()
            if not _inside(resolved, root) or not resolved.is_file():
                raise CuratedIntegrityError(f"case metadata source escapes dataset for {case_id}: {relative_path}")
            repo_relative = resolved.relative_to(root).as_posix()
            metadata_source_map[repo_relative] = source.get("sha256")
        if metadata_source_map != manifest_sources:
            raise CuratedIntegrityError(f"manifest/source metadata mismatch for {case_id}")

        reviewed_snippets = list(case.get("snippets", []))
        for source in case.get("source_files", []):
            reviewed_snippets.extend(source.get("reviewed_snippets", []))
        for snippet in reviewed_snippets:
            source_path = snippet.get("source_path")
            if source_path in file_by_path:
                lines = file_by_path[source_path]
                source_hash = manifest_sources[source_path]
            else:
                # v2 carries v1 reviewed-snippet provenance for historical
                # traceability. Resolve those old curated/sources paths only
                # through the recorded content hash; never read that old path.
                source_hash = snippet.get("sha256")
                match = source_by_sha.get(source_hash)
                if match is None:
                    raise CuratedIntegrityError(f"snippet source is unregistered for {case_id}: {source_path}")
                lines = match[1]
            start, end = snippet.get("start"), snippet.get("end")
            if (not isinstance(start, int) or not isinstance(end, int) or start < 1
                    or end < start or end > len(lines)):
                raise CuratedIntegrityError(f"snippet bounds invalid for {case_id}: {start}-{end}")
            if snippet.get("sha256") != source_hash:
                raise CuratedIntegrityError(f"snippet source hash mismatch for {case_id}: {source_path}")
        if requested is None or status in requested:
            selected.append(case)
    if selected_cases is not None and {row["case_id"] for row in selected} != selected_cases:
        raise CuratedIntegrityError("current cohort contains an unregistered or excluded case")
    return CuratedRegistry(path, data, selected)


def build_case_input(case: dict) -> str:
    """Build a neutral prompt body from this case's exact registered source files."""
    sources = case.get("source_files", [])
    if not sources:
        raise ValueError(f"curated case has no registered source files: {case.get('case_id')}")
    # Never expose finding IDs, labels, classifications, patterns, or provenance.
    audit_label = Path(str(case.get("audit") or case.get("project") or "audit")).name
    names = []
    for source in sources:
        name = Path(str(source.get("source_origin", "Contract.sol"))).name
        # Reconstruction provenance can point to a runtime evidence document.
        # The detector still receives the registered Solidity filename.
        if not name.lower().endswith(".sol"):
            name = Path(str(source.get("path", "Contract.sol"))).name
        names.append(name or "Contract.sol")
    counts: dict[str, int] = {}
    for name in names:
        counts[name] = counts.get(name, 0) + 1
    display_names = [f"source-{index:02d}/{name}" if counts[name] > 1 else name
                     for index, name in enumerate(names, 1)]
    header = PROJECT_HEADER_TEMPLATE.format(
        audit_name=audit_label,
        file_list="\n".join(f"- {name}" for name in display_names),
    )
    parts = [header]
    root = ROOT / "datasets" / "curated" / "sources"
    for source, name in zip(sources, display_names):
        path = (ROOT / source["path"]).resolve()
        if not path.is_file():
            raise CuratedIntegrityError(f"source missing: {source.get('path')}")
        allowed = ROOT / "datasets" / "test_cases"
        if not _inside(path, root) and not _inside(path, allowed):
            allowed = ROOT / "datasets" / "excluded_cases"
            if not _inside(path, allowed):
                raise CuratedIntegrityError(f"source outside registered dataset: {source.get('path')}")
        content = path.read_bytes()
        if _sha256(content) != source.get("sha256"):
            raise CuratedIntegrityError(f"source hash mismatch: {source.get('path')}")
        parts.extend((FILE_MARKER_TEMPLATE.format(filename=name), content.decode("utf-8", errors="strict"), "\n"))
    return "".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect curated cases or prepare a neutral source-only input.")
    parser.add_argument("--registry", type=Path, default=None)
    parser.add_argument("--case-id")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--instance-bindings", action="store_true",
                        help="emit the validated instance map for this case instead of Solidity text")
    mode.add_argument("--resolve-field", nargs=4, metavar=("INSTANCE", "SOURCE_UNIT", "DECLARING_CONTRACT", "FIELD"),
                      help="resolve a declared receiver field in this snapshot; null means no explicit binding")
    parser.add_argument("--all-statuses", action="store_true", help="include difficult and excluded cases")
    parser.add_argument("--output", type=Path, help="create a new prepared-input file; refuses overwrite")
    args = parser.parse_args()
    if (args.instance_bindings or args.resolve_field) and args.case_id is None:
        parser.error("binding queries require --case-id")
    registry = load_registry(args.registry, statuses=None if args.all_statuses else ("classified",))
    if args.case_id is None:
        print(f"{len(registry.cases)} cases selected")
        return 0
    if args.instance_bindings or args.resolve_field:
        config = registry.instance_bindings(args.case_id)
        result = bound_receiver(config, *args.resolve_field) if args.resolve_field else config
        prepared = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    else:
        prepared = registry.build_input(args.case_id)
    if args.output is None:
        try:
            print(prepared, end="")
        except BrokenPipeError:
            return 0
        return 0
    with args.output.open("x", encoding="utf-8") as handle:
        handle.write(prepared)
    print(f"created {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

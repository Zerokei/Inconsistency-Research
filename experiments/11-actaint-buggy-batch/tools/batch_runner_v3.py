#!/usr/bin/env python3
"""Run ACTaint over neutral, manifest-driven source roots.

Preflight is offline. Detection is an explicit, separately budgeted CLI mode.
The reversible case/source map is read only by the host privacy gate and is
never copied into the detector container.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from typing import Any

from resource_guard import ResourceGuard, ResourceUnavailable

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "misc/dataset-workbench"))
from source_target_scope import require_scope_coverage


HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parent
REPOSITORY = EXPERIMENT.parents[1]
ACTAINT = REPOSITORY / "experiments/10-actaint-baseline"
IMAGE = "actaint-baseline:10-02cb5ee"
EXPECTED_IMAGE_ID = "sha256:0ea078a23b11ada8304ac0c574d38a2013c0e231d497339708345924559be63e"
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
ALIAS_RE = re.compile(r"sample-[0-9a-f]{20}\Z")
ROOT_RE = re.compile(r"root-[0-9a-f]{20}\Z")
FINDING_RE = re.compile(r"(?i)(?<![a-z0-9])(?:H|M|L|QA|G|I|V)-\d{1,3}(?!\d)")
FORBIDDEN_PATH_RE = re.compile(r"(?i)(?:buggy[/\\]|fixed[/\\]|datasets[/\\])")
EVM_VERSIONS = {
    "homestead", "tangerineWhistle", "spuriousDragon", "byzantium",
    "constantinople", "petersburg", "istanbul", "berlin", "london",
    "paris", "shanghai", "cancun",
}


class PlanError(ValueError):
    """Invalid or privacy-unsafe batch plan."""


class PrivacyGateError(PlanError):
    """A privacy gate rejected detector-bound data; the batch must stop."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_sha256(directory: Path) -> str:
    """Hash every regular file and its neutral relative name, in stable order."""
    digest = hashlib.sha256()
    if directory.is_symlink() or not directory.is_dir():
        raise PlanError("source_dir must be a real directory")
    files: list[Path] = []
    for current, dirs, names in os.walk(directory, followlinks=False):
        base = Path(current)
        if any((base / name).is_symlink() for name in dirs + names):
            raise PlanError("Symlinks are forbidden in source_dir")
        files.extend(base / name for name in names)
    for path in sorted(files, key=lambda p: p.relative_to(directory).as_posix()):
        if not path.is_file():
            raise PlanError("source_dir may contain only regular files")
        relative = path.relative_to(directory).as_posix().encode("utf-8")
        payload = path.read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.hexdigest()


def _relative(value: Any, label: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value:
        raise PlanError(f"{label} must be a non-empty POSIX relative path")
    path = PurePosixPath(value)
    if path.is_absolute() or path.as_posix() != value or any(p in {"", ".", ".."} for p in path.parts):
        raise PlanError(f"{label} must be canonical and traversal-free")
    return path


def normalize_compiler_settings(value: Any) -> dict[str, Any] | None:
    """Validate a small, typed Solidity settings allowlist; reject free strings."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - {"optimizer", "viaIR", "evmVersion"}:
        raise PlanError("compiler_settings only allows optimizer, viaIR, and evmVersion")
    normalized: dict[str, Any] = {}
    if "optimizer" in value:
        optimizer = value["optimizer"]
        if not isinstance(optimizer, dict) or "enabled" not in optimizer or set(optimizer) - {"enabled", "runs"}:
            raise PlanError("optimizer requires enabled and optionally allows runs")
        enabled = optimizer["enabled"]
        if type(enabled) is not bool:
            raise PlanError("optimizer.enabled must be boolean")
        normalized_optimizer: dict[str, Any] = {"enabled": enabled}
        if "runs" in optimizer:
            runs = optimizer["runs"]
            if type(runs) is not int or not 1 <= runs <= 1_000_000:
                raise PlanError("optimizer.runs must be an integer in [1, 1000000]")
            normalized_optimizer["runs"] = runs
        normalized["optimizer"] = normalized_optimizer
    if "viaIR" in value:
        if type(value["viaIR"]) is not bool:
            raise PlanError("viaIR must be boolean")
        normalized["viaIR"] = value["viaIR"]
    if "evmVersion" in value:
        version = value["evmVersion"]
        if not isinstance(version, str) or version not in EVM_VERSIONS:
            raise PlanError("evmVersion is not in the supported compiler target allowlist")
        normalized["evmVersion"] = version
    return normalized or None


def solc_args_for_settings(settings: dict[str, Any] | None) -> list[str]:
    """Build CryticCompile's solc_args tokens without accepting shell text."""
    normalized = normalize_compiler_settings(settings)
    if not normalized:
        return []
    args: list[str] = []
    optimizer = normalized.get("optimizer")
    if optimizer and optimizer["enabled"]:
        args.append("--optimize")
        if "runs" in optimizer:
            args.extend(("--optimize-runs", str(optimizer["runs"])))
    if normalized.get("viaIR") is True:
        args.append("--via-ir")
    if "evmVersion" in normalized:
        args.extend(("--evm-version", normalized["evmVersion"]))
    return args


def _below(root: Path, relative: PurePosixPath, label: str) -> Path:
    target = root.joinpath(*relative.parts)
    try:
        target.resolve(strict=True).relative_to(root.resolve(strict=True))
    except (OSError, ValueError) as exc:
        raise PlanError(f"{label} escapes its prepared bundle or is missing") from exc
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise PlanError(f"Symlink is forbidden in {label}")
    return target


def load_plan(path: Path) -> tuple[dict[str, Any], Path, list[dict[str, Any]]]:
    if path.is_symlink() or not path.is_file():
        raise PlanError("Plan must be a regular file")
    plan = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or plan.get("schema_version") != 1:
        raise PlanError("Unsupported plan schema_version")
    bundle_value = plan.get("bundle_root", ".")
    bundle_rel = _relative(bundle_value, "bundle_root")
    bundle = (path.parent / Path(*bundle_rel.parts)).resolve(strict=True)
    if bundle.is_symlink() or not bundle.is_dir():
        raise PlanError("bundle_root must resolve to a prepared bundle directory")
    entries = plan.get("entries")
    if not isinstance(entries, list) or not entries:
        raise PlanError("Plan requires a non-empty entries array")
    seen_roots: set[str] = set()
    validated: list[dict[str, Any]] = []
    for index, raw in enumerate(entries):
        if not isinstance(raw, dict):
            raise PlanError(f"Entry {index} must be an object")
        sample, root = raw.get("sample_id"), raw.get("root_id")
        if not isinstance(sample, str) or not ALIAS_RE.fullmatch(sample):
            raise PlanError(f"Entry {index} sample_id must be an opaque sample alias")
        if not isinstance(root, str) or not ROOT_RE.fullmatch(root):
            raise PlanError(f"Entry {index} root_id must be an opaque root alias")
        if root in seen_roots:
            raise PlanError("Duplicate root_id in plan")
        seen_roots.add(root)
        source_rel = _relative(raw.get("source_dir"), f"entry {index} source_dir")
        entry_rel = _relative(raw.get("entrypoint"), f"entry {index} entrypoint")
        source = _below(bundle, source_rel, f"entry {index} source_dir")
        entrypoint = _below(source, entry_rel, f"entry {index} entrypoint")
        digest = raw.get("entrypoint_sha256")
        tree_digest = raw.get("source_tree_sha256")
        compiler_sha = raw.get("compiler_sha256")
        if not isinstance(digest, str) or not SHA_RE.fullmatch(digest) or sha256(entrypoint) != digest:
            raise PlanError(f"Entry {index} entrypoint hash mismatch")
        if not isinstance(compiler_sha, str) or not SHA_RE.fullmatch(compiler_sha):
            raise PlanError(f"Entry {index} compiler_sha256 is invalid")
        if not isinstance(tree_digest, str) or not SHA_RE.fullmatch(tree_digest) or tree_sha256(source) != tree_digest:
            raise PlanError(f"Entry {index} source tree hash mismatch")
        version = raw.get("compiler_version")
        if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
            raise PlanError(f"Entry {index} compiler_version is invalid")
        remappings = raw.get("remappings", [])
        if not isinstance(remappings, list) or any(not isinstance(x, str) or not x for x in remappings):
            raise PlanError(f"Entry {index} remappings must be an array of strings")
        compiler_settings = normalize_compiler_settings(raw.get("compiler_settings"))
        compiler_args = solc_args_for_settings(compiler_settings)
        if "target_scope" not in raw:
            raise PlanError("New target-aware plans require an explicit target_scope field (null for ordinary sources)")
        try:
            target_scope = require_scope_coverage(entrypoint.read_bytes(), raw["target_scope"])
        except ValueError as exc:
            raise PlanError(str(exc)) from exc
        # All paths visible in the container are neutral, relative paths.
        validated.append({
            "sample_id": sample, "root_id": root,
            "source_dir_relative": source_rel.as_posix(),
            "entrypoint": entry_rel.as_posix(), "entrypoint_sha256": digest,
            "source_tree_sha256": tree_digest,
            "compiler_version": version, "compiler_sha256": compiler_sha,
            "compiler_settings": compiler_settings, "compiler_args": compiler_args,
            "target_scope": target_scope,
            "remappings": list(remappings), "_source": source, "_entrypoint": entrypoint,
        })
    return plan, bundle, validated


def runtime_manifest(entry: dict[str, Any], mode: str, settings: dict[str, Any]) -> dict[str, Any]:
    """Return the deliberately minimal detector-visible manifest."""
    return {
        "schema_version": 1,
        "mode": mode,
        "sample_id": entry["sample_id"],
        "root_id": entry["root_id"],
        "entrypoint": entry["entrypoint"],
        "entrypoint_sha256": entry["entrypoint_sha256"],
        "source_tree_sha256": entry["source_tree_sha256"],
        "compiler_version": entry["compiler_version"],
        "compiler_sha256": entry["compiler_sha256"],
        "compiler_settings": entry["compiler_settings"],
        "compiler_args": entry["compiler_args"],
        "target_scope": entry["target_scope"],
        "remappings": entry["remappings"],
        "settings": settings,
    }


def extract_forbidden_ids(bundle: Path, source_map_relative: str = "provenance/source-map.json") -> list[str]:
    """Build host-only path/ID tokens from provenance; never serialize this list."""
    relative = _relative(source_map_relative, "source_map")
    path = _below(bundle, relative, "source_map")
    if path.is_symlink() or not path.is_file():
        raise PlanError("Host-only provenance/source-map.json is required")
    document = json.loads(path.read_text(encoding="utf-8"))
    forbidden: set[str] = set()
    for case in document.get("cases", []):
        case_id = case.get("case_id")
        if isinstance(case_id, str) and (len(case_id) >= 8 or re.search(r"[0-9_-]", case_id)):
            forbidden.add(case_id)
            forbidden.update(FINDING_RE.findall(case_id))
        directory = case.get("case_directory")
        if isinstance(directory, str) and directory:
            forbidden.add(directory)
            forbidden.update(FINDING_RE.findall(directory))
        for source in case.get("sources", []) + case.get("excluded_public_poc_sources", []):
            # Canonical source paths and registered IDs are label-bearing.
            # Relative Solidity filenames are legitimate compiler context and
            # must remain usable (e.g. MainContractFlattened.sol).
            value = source.get("original_path")
            if isinstance(value, str) and value:
                forbidden.add(value)
                forbidden.update(FINDING_RE.findall(value))
    return sorted(forbidden, key=lambda item: (-len(item), item))


def check_payload_privacy(payload: Any, forbidden_ids: list[str]) -> None:
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    if FORBIDDEN_PATH_RE.search(serialized):
        raise PrivacyGateError("Outgoing model payload contains a dataset-label path token")
    lowered = serialized.casefold()
    for token in forbidden_ids:
        if token and token.casefold() in lowered:
            raise PrivacyGateError("Outgoing model payload contains a registered case/path/finding identifier")


def task_cap(global_remaining: int, candidate_contracts: int, per_root_max: int | None = None) -> int:
    if global_remaining < 0 or candidate_contracts < 0 or (per_root_max is not None and per_root_max < 1):
        raise ValueError("Invalid task budget")
    cap = 2 * candidate_contracts
    return min(global_remaining, cap, per_root_max) if per_root_max is not None else min(global_remaining, cap)


def root_wall_timeout(mode: str, scale_with_tasks: bool, base_timeout: int, task_cap_value: int, request_timeout: int) -> int:
    """Derive the opt-in detect wall timeout; preflight always keeps its base."""
    if min(base_timeout, request_timeout) < 1 or task_cap_value < 0:
        raise ValueError("Wall timeout inputs must be positive, with a non-negative task cap")
    if mode == "detect" and scale_with_tasks:
        return base_timeout + task_cap_value * request_timeout
    return base_timeout


def validate_resume(previous: dict[str, Any], current_plan_sha256: str, current_mode: str) -> None:
    if previous.get("plan_sha256") != current_plan_sha256:
        raise PlanError("Resume plan_sha256 differs from the current plan")
    if previous.get("mode") != current_mode:
        raise PlanError("Resume mode differs from the current mode")


def enumeration_outcome(eligible_count: Any, observed_count: Any) -> str:
    if not isinstance(eligible_count, int) or not isinstance(observed_count, int):
        return "review_missing_counts"
    if eligible_count != observed_count:
        return "review_count_mismatch"
    if eligible_count == 0:
        return "matched_zero_eligible"
    return "matched_nonzero_eligible"


def _copy_frozen_runner(destination: Path) -> None:
    destination.mkdir(parents=True)
    scope_helper = REPOSITORY / "misc/dataset-workbench/source_target_scope.py"
    shutil.copyfile(scope_helper, destination / "source_target_scope.py")
    upstream_hashes: dict[str, str] = {}
    for source_name, target_name, source_root in (
        ("run_in_container.py", "run_in_container.py", ACTAINT / "tools"),
        ("file_bridge.py", "file_bridge.py", ACTAINT / "tools"),
        ("codex_transport_v2.py", "codex_transport.py", HERE),
    ):
        source = source_root / source_name
        if not source.is_file():
            raise PlanError(f"Required exp10 v2 transport is missing: {source_name}")
        upstream_hashes[source_name] = sha256(source)
        shutil.copyfile(source, destination / target_name)
    # Experiment 11's narrow runtime adaptation: remappings are passed from
    # the neutral run manifest into Slither. The frozen upstream stays intact.
    runtime = destination / "run_in_container.py"
    text = runtime.read_text(encoding="utf-8")
    old = 'config.slither_library = []'
    if text.count(old) != 1:
        raise PlanError("Frozen runner layout changed; refusing an unreviewed adaptation")
    runtime.write_text(text.replace(old, 'config.slither_library = manifest.get("remappings", [])'), encoding="utf-8")
    text = runtime.read_text(encoding="utf-8")
    marker = '        runpy.run_path("/opt/ACTaint/src/analyze_smart_contract.py", run_name="__main__")'
    probe = '''        # Experiment 11 observation-only probe: wrap the exact Slither call the
        # upstream entry point imports. This neither recompiles nor changes its
        # source-file or candidate filtering.
        from slither import slither as slither_module
        original_slither = slither_module.Slither

        def observed_slither(*args, **kwargs):
            settings = manifest.get("compiler_settings")
            compiler_args = []
            if settings:
                optimizer = settings.get("optimizer")
                if optimizer and optimizer["enabled"]:
                    compiler_args.append("--optimize")
                    if "runs" in optimizer:
                        compiler_args.extend(("--optimize-runs", str(optimizer["runs"])))
                if settings.get("viaIR") is True:
                    compiler_args.append("--via-ir")
                if "evmVersion" in settings:
                    compiler_args.extend(("--evm-version", settings["evmVersion"]))
            if compiler_args != manifest.get("compiler_args", []):
                raise ValueError("Neutral compiler settings and their snapshot arguments disagree")
            result["compiler_settings"] = settings
            result["compiler_args"] = compiler_args
            if compiler_args:
                # CryticCompile parses this controlled token string; values were
                # schema-validated on the host and checked against the snapshot.
                kwargs["solc_args"] = " ".join(compiler_args)
            instance = original_slither(*args, **kwargs)
            inventory = []
            for contract in instance.contracts:
                short_name = contract.source_mapping.filename.short
                functions = contract.functions_declared
                implemented = [function for function in functions if function.is_implemented]
                all_pure_or_view = all(function.pure or function.view for function in implemented)
                if short_name != config.SOL_FILE_PATH:
                    reason = "filename_mismatch"
                elif contract.is_interface:
                    reason = "interface"
                elif contract.is_abstract:
                    reason = "abstract"
                elif contract.is_library:
                    reason = "library"
                elif not implemented:
                    reason = "no_implemented_functions"
                elif all_pure_or_view:
                    reason = "all_implemented_functions_pure_or_view"
                else:
                    reason = None
                inventory.append({
                    "contract": contract.name,
                    "filename_short": short_name,
                    "filename_matches_entrypoint": short_name == config.SOL_FILE_PATH,
                    "is_interface": bool(contract.is_interface),
                    "is_abstract": bool(contract.is_abstract),
                    "is_library": bool(contract.is_library),
                    "has_implemented_functions": bool(implemented),
                    "all_implemented_functions_pure_or_view": bool(all_pure_or_view),
                    "upstream_skip_reason": reason,
                    "upstream_eligible": reason is None,
                })
            result["slither_contract_inventory"] = inventory
            result["entrypoint_contract_count"] = sum(item["filename_matches_entrypoint"] for item in inventory)
            result["upstream_entrypoint_eligible_count"] = sum(item["upstream_eligible"] for item in inventory)
            from source_target_scope import scope_slither
            return scope_slither(instance, manifest.get("target_scope"), config.SOL_FILE_PATH, result)

        slither_module.Slither = observed_slither
'''
    if text.count(marker) != 1:
        raise PlanError("Frozen runner entry point changed; refusing an unreviewed Slither probe")
    text = text.replace(marker, probe + marker)
    after_marker = marker + '\n        if mode == "preflight":'
    after_probe = marker + '\n        result["build_cv_graph_observed_count"] = len(result["contracts"])\n        result["eligible_to_graph_count_match"] = result.get("upstream_entrypoint_eligible_count") == result["build_cv_graph_observed_count"]\n        if mode == "preflight":'
    if text.count(after_marker) != 1:
        raise PlanError("Frozen runner result block changed; refusing an unreviewed count probe")
    text = text.replace(after_marker, after_probe)
    runtime.write_text(text, encoding="utf-8")
    provenance = {
        "origin": "experiments/10-actaint-baseline/tools",
        "upstream_sha256": upstream_hashes,
        "experiment_11_runtime_sha256": {
            target_name: sha256(destination / target_name)
            for _source_name, target_name, source_root in (
                ("run_in_container.py", "run_in_container.py", ACTAINT / "tools"),
                ("file_bridge.py", "file_bridge.py", ACTAINT / "tools"),
                ("codex_transport_v2.py", "codex_transport.py", HERE),
            )
        },
        "target_scope_helper_sha256": sha256(scope_helper),
        "target_scope_adapter": "Compiled dependencies remain intact; only bound top-level detector targets are filtered",
        "adaptations": [
            "run_in_container.py reads neutral manifest remappings into config.slither_library",
            "Target-aware v3: explicitly bound dependency sections are excluded before ACTaint target iteration, with compilation context retained",
            "observation-only Slither wrapper records entrypoint-file inventory and upstream filter reasons; compares eligible count with BuildCVGraph observed count",
            "observation-only Slither wrapper converts validated compiler_settings into CryticCompile solc_args tokens; default remains unchanged",
        ],
    }
    (destination / "runner-provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _runtime_settings(mode: str, model: str, timeout: int, wall_timeout: int, max_requests: int) -> dict[str, Any]:
    return {
        "backend": "codex-cli", "model": model, "reasoning_effort": "high",
        "request_timeout_seconds": timeout, "wall_timeout_seconds": wall_timeout,
        "max_requests": max_requests if mode == "detect" else 0,
        "sdk_max_retries": 0, "temperature": None, "top_p": None,
        "request_budget_unit": "Codex CLI tasks; internal retries unobservable",
    }


def _docker_prefix() -> list[str]:
    """Use exp10's anonymous Docker config without starting a shell."""
    config_dir = ACTAINT / ".runtime/docker-config"
    config_file = config_dir / "config.json"
    if not config_file.is_file():
        raise PlanError("Experiment 10 anonymous Docker config is missing")
    if os.environ.get("ACTAINT_DOCKER_HOST"):
        docker_host = os.environ["ACTAINT_DOCKER_HOST"]
    else:
        docker_home = Path(os.environ.get("HOME", str(Path.home()))) / ".docker/run/docker.sock"
        docker_host = f"unix://{docker_home}" if docker_home.is_socket() else "unix:///var/run/docker.sock"
    return ["docker", "--config", str(config_dir), "--host", docker_host]


def _stop_named_container(container_name: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            _docker_prefix() + ["stop", "--time", "5", container_name],
            capture_output=True, text=True, timeout=20, check=False,
        )
    except subprocess.TimeoutExpired:
        return subprocess.run(
            _docker_prefix() + ["kill", container_name],
            capture_output=True, text=True, timeout=20, check=False,
        )


def _docker_command(run: Path, entry: dict[str, Any], output: Path, runner: Path, compiler_root: Path, mode: str, settings: dict[str, Any], forbidden_ids: list[str], container_name: str) -> list[str]:
    sources = run / "input"
    manifest_path = run / "run.json"
    runtime = runtime_manifest(entry, mode, settings)
    check_payload_privacy(runtime, forbidden_ids)
    manifest_path.write_text(json.dumps(runtime, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return [
        *_docker_prefix(), "run", "--rm", "--init", "--name", container_name, "--platform", "linux/amd64", "--network", "none",
        "--env", "PYTHONHASHSEED=0",
        "--mount", f"type=bind,src={sources},dst=/work,readonly",
        "--mount", f"type=bind,src={output},dst=/out",
        "--mount", f"type=bind,src={manifest_path},dst=/run.json,readonly",
        "--mount", f"type=bind,src={runner},dst=/runner,readonly",
        "--mount", f"type=bind,src={compiler_root},dst=/opt/actaint-env/.venv/.solc-select,readonly",
        "--workdir", "/work", IMAGE,
        "/runner/run_in_container.py", "--manifest", "/run.json", "--out", "/out",
    ]


def _scan_preflight_output(output: Path, forbidden_ids: list[str]) -> None:
    for path in output.glob("candidate-*.sink.messages.json"):
        check_payload_privacy(json.loads(path.read_text(encoding="utf-8")), forbidden_ids)


def _count_cli_tasks(output: Path) -> int:
    """Count CLI processes actually started; conservatively count legacy metadata."""
    total = 0
    for path in (output / "calls").glob("*.cli-meta.json"):
        try:
            metadata = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            # A malformed record cannot prove that no model process started.
            total += 1
            continue
        if not isinstance(metadata, dict) or "cli_process_started" not in metadata:
            # Compatibility with older run artifacts that predate the flag.
            total += 1
        elif metadata["cli_process_started"] is True:
            total += 1
    return total


def _count_model_request_jobs(output: Path) -> int:
    """Count ACTaint request attempts, including requests rejected before dispatch."""
    return len(list((output / "calls").glob("*.codex-job.json")))


def _gated_run_job(
    original_run_job: Any,
    job: Path,
    settings: dict[str, Any],
    runtime: Path,
    forbidden_ids: list[str],
    container_name: str,
) -> None:
    """Reject and immediately terminate on any detector-bound privacy leak."""
    request = json.loads(job.read_text(encoding="utf-8"))
    try:
        check_payload_privacy(request["payload"], forbidden_ids)
    except PrivacyGateError as error:
        base = job.name.removesuffix(".codex-job.json")
        (job.parent / f"{base}.privacy-gate-rejected.json").write_text(
            json.dumps({"status": "rejected_before_model_dispatch", "reason": "payload contained a forbidden path or identity token"}) + "\n",
            encoding="utf-8",
        )
        (job.parent / f"{base}.codex-reply.json").write_text(
            json.dumps({"ok": False, "error_type": "PrivacyGateRejected"}) + "\n",
            encoding="utf-8",
        )
        _stop_named_container(container_name)
        raise PrivacyGateError("Outgoing model payload failed the host privacy gate") from error
    original_run_job(job, settings, runtime)


DECLARATION_RE = re.compile(r"\b(?:contract|interface|library)\s+([A-Za-z_$][A-Za-z0-9_$]*)")


def count_source_declarations(source_dir: Path) -> int:
    """Textual upper bound used to flag zero-analysis cases for manual review."""
    count = 0
    sources = [source_dir] if source_dir.is_file() else list(source_dir.rglob("*.sol"))
    for source in sources:
        text = source.read_text(encoding="utf-8", errors="replace")
        # This is intentionally diagnostic only; it does not rewrite detector input.
        text = re.sub(r"/\*.*?\*/|//[^\n]*", " ", text, flags=re.S)
        count += len(DECLARATION_RE.findall(text))
    return count


def _run_preflight(entry: dict[str, Any], run: Path, image_id: str, compiler_root: Path, timeout: int, wall_timeout: int, forbidden_ids: list[str], resource_guard: ResourceGuard) -> dict[str, Any]:
    run.mkdir(parents=True, exist_ok=False)
    (run / "input").mkdir(parents=True)
    shutil.copytree(entry["_source"], run / "input", dirs_exist_ok=True, symlinks=False)
    copied_entry = run / "input" / Path(*PurePosixPath(entry["entrypoint"]).parts)
    if sha256(copied_entry) != entry["entrypoint_sha256"]:
        raise PlanError("Copied entrypoint hash differs from the plan")
    if tree_sha256(run / "input") != entry["source_tree_sha256"]:
        raise PlanError("Copied source tree differs from the plan snapshot")
    compiler = compiler_root / "artifacts" / f"solc-{entry['compiler_version']}" / f"solc-{entry['compiler_version']}"
    if compiler.is_symlink() or not compiler.is_file() or sha256(compiler) != entry["compiler_sha256"]:
        raise PlanError(f"Pinned compiler hash mismatch for {entry['compiler_version']}")
    output = run / "output"
    output.mkdir()
    runner = run / "runner"
    _copy_frozen_runner(runner)
    settings = _runtime_settings("preflight", "gpt-6-luna", timeout, wall_timeout, 0)
    container_name = "actaint-11-pre-" + uuid.uuid4().hex[:12]
    command = _docker_command(run, entry, output, runner, compiler_root, "preflight", settings, forbidden_ids, container_name)
    stdout = output / "container.stdout.txt"
    stderr = output / "container.stderr.txt"
    started = time.monotonic()
    try:
        with stdout.open("w") as out, stderr.open("w") as err:
            proc = resource_guard.run_spawn(
                lambda: subprocess.run(command, stdout=out, stderr=err, timeout=wall_timeout, check=False),
                context="preflight_docker_run",
            )
    except subprocess.TimeoutExpired:
        _stop_named_container(container_name)
        result = {"status": "wall_timeout", "seconds": round(time.monotonic() - started, 3)}
        (output / "host-result.json").write_text(json.dumps(result, indent=2) + "\n")
        return result
    stderr_text = stderr.read_text(encoding="utf-8", errors="replace")
    if proc.returncode and _looks_like_resource_exhaustion(stderr_text):
        raise ResourceUnavailable("preflight_docker_runtime", 0.0, resource_guard.snapshot(), 1, "docker_reported_resource_exhaustion")
    result_path = output / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else {"status": "container_failed_without_result"}
    result["docker_exit_code"] = proc.returncode
    result["verified_image_id"] = image_id
    result["candidate_contracts"] = sum(bool(c.get("sink_prompt")) for c in result.get("contracts", []))
    result["analyzed_contracts"] = result.get("build_cv_graph_observed_count", len(result.get("contracts", [])))
    result["upstream_entrypoint_eligible_count"] = result.get("upstream_entrypoint_eligible_count")
    result["enumeration_outcome"] = enumeration_outcome(
        result.get("upstream_entrypoint_eligible_count"), result.get("analyzed_contracts")
    )
    result["source_text_declaration_count"] = count_source_declarations(entry["_entrypoint"])
    result["declaration_scan_method"] = "entrypoint-only textual Solidity declaration scan; diagnostic upper bound, comments stripped"
    if result["enumeration_outcome"].startswith("review_") and result.get("status") in {"preflight_ready", "preflight_no_model_candidates"}:
        result["status"] = "preflight_review_enumeration_mismatch"
    result["seconds_host"] = round(time.monotonic() - started, 3)
    _scan_preflight_output(output, forbidden_ids)
    (output / "host-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--mode", choices=("preflight", "detect"), default="preflight")
    parser.add_argument("--max-tasks", type=int, help="Required global Codex CLI task budget for detect mode")
    parser.add_argument("--max-tasks-per-root", type=int, help="Optional tighter cap; otherwise each root is capped at 2*C")
    parser.add_argument("--request-timeout", type=int, default=120)
    parser.add_argument("--wall-timeout", type=int, default=600)
    parser.add_argument(
        "--scale-wall-timeout-with-tasks", action="store_true",
        help="In detect mode, add per-root task cap × request timeout to the root wall timeout",
    )
    parser.add_argument("--model", default="gpt-6-luna")
    parser.add_argument("--run-id")
    parser.add_argument("--resume-from", type=Path)
    parser.add_argument("--resource-reserve-processes", type=int, default=32)
    parser.add_argument("--resource-wait-seconds", type=float, default=120.0)
    parser.add_argument("--resource-poll-seconds", type=float, default=5.0)
    args = parser.parse_args(argv)
    if args.mode == "detect" and (args.max_tasks is None or args.max_tasks < 1):
        parser.error("detect mode requires an explicit positive --max-tasks global budget")
    if args.mode == "preflight" and args.max_tasks is not None:
        parser.error("--max-tasks is only accepted with detect mode")
    if args.mode == "preflight" and args.scale_wall_timeout_with_tasks:
        parser.error("--scale-wall-timeout-with-tasks is only accepted with detect mode")
    if (args.max_tasks_per_root is not None and args.max_tasks_per_root < 1) or min(args.request_timeout, args.wall_timeout) < 1:
        parser.error("Per-root task budget and timeouts must be positive")
    if args.resource_reserve_processes < 1 or args.resource_wait_seconds < 0 or args.resource_poll_seconds <= 0:
        parser.error("Resource reserve must be positive; resource wait must be non-negative and poll interval positive")
    plan, bundle, entries = load_plan(args.plan)
    source_map_relative = plan.get("source_map", "provenance/source-map.json")
    forbidden = extract_forbidden_ids(bundle, source_map_relative)
    plan_digest = sha256(args.plan)
    source_map_path = _below(bundle, _relative(source_map_relative, "source_map"), "source_map")
    dataset_manifest_sha256 = json.loads(source_map_path.read_text(encoding="utf-8"))["dataset_manifest_sha256"]
    resume_path: Path | None = None
    previous: dict[str, Any] = {}
    if args.resume_from:
        resume_path = args.resume_from.resolve(strict=True)
        previous_path = resume_path / "batch-result.json"
        if previous_path.is_symlink() or not previous_path.is_file():
            raise PlanError("Resume run is missing batch-result.json")
        previous = json.loads(previous_path.read_text(encoding="utf-8"))
        validate_resume(previous, plan_digest, args.mode)
    resource_guard = ResourceGuard(
        reserve_processes=args.resource_reserve_processes,
        wait_seconds=args.resource_wait_seconds,
        poll_seconds=args.resource_poll_seconds,
    )
    docker = resource_guard.run_spawn(
        lambda: subprocess.run(_docker_prefix() + ["image", "inspect", IMAGE, "--format", "{{.Id}}"], capture_output=True, text=True, check=True),
        context="docker_image_inspect",
    ).stdout.strip()
    if docker != EXPECTED_IMAGE_ID:
        raise PlanError("ACTaint image does not match the previously verified image digest")
    compiler_root = ACTAINT / ".runtime/solc-select"
    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + args.mode + "-" + uuid.uuid4().hex[:6]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,100}", run_id):
        raise PlanError("Invalid run ID")
    run = EXPERIMENT / "runs" / run_id
    run.mkdir(parents=True, exist_ok=False)
    (run / "roots").mkdir()
    completed_before: set[str] = set()
    resume_source: dict[str, Path] = {}
    if resume_path:
        for row in previous.get("entries", []):
            done_statuses = ({"preflight_ready", "preflight_no_model_candidates"} if args.mode == "preflight" else {"completed", "completed_without_model_calls"})
            if row.get("status") in done_statuses:
                completed_before.add(row["root_id"])
                resume_source[row["root_id"]] = resume_path / "roots" / row["root_id"]
    remaining = args.max_tasks or 0
    entry_results: list[dict[str, Any]] = []
    summary: dict[str, Any] = {
        "schema_version": 1, "run_id": run_id, "mode": args.mode,
        "plan_sha256": plan_digest, "bundle_manifest_sha256": dataset_manifest_sha256,
        "image": IMAGE, "image_id": docker, "model": args.model if args.mode == "detect" else None,
        "global_task_budget": args.max_tasks, "global_tasks_remaining": remaining if args.mode == "detect" else None,
        "per_root_cap_policy": "min(global remaining, 2*C preflight candidate contracts, optional max-tasks-per-root)",
        "status": "running", "entries": entry_results,
    }

    def persist_progress(status: str = "running") -> None:
        summary["status"] = status
        summary["global_tasks_remaining"] = remaining if args.mode == "detect" else None
        summary["resource_guard"] = resource_guard.summary()
        (run / "batch-result.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    wall_timeout_policy = (
        "preflight uses base wall_timeout_seconds; detect root timeout = base + per-root task cap * request_timeout_seconds"
        if args.scale_wall_timeout_with_tasks else "fixed wall_timeout_seconds for preflight and detect roots"
    )
    (run / "batch-manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "harness": "batch_runner_v2",
        "harness_provenance": {
            "batch_runner_v2_sha256": sha256(Path(__file__).resolve()),
            "resource_guard_sha256": sha256(Path(__file__).with_name("resource_guard.py")),
            "codex_transport_v2_sha256": sha256(HERE / "codex_transport_v2.py"),
            "exp10_runner_inputs": {
                name: sha256(ACTAINT / "tools" / name)
                for name in ("run_in_container.py", "file_bridge.py")
            },
        },
        "run_id": run_id,
        "mode": args.mode,
        "plan_sha256": plan_digest,
        "image": IMAGE,
        "image_id": docker,
        "request_timeout_seconds": args.request_timeout,
        "wall_timeout_seconds": args.wall_timeout,
        "scale_wall_timeout_with_tasks": args.scale_wall_timeout_with_tasks,
        "wall_timeout_policy": wall_timeout_policy,
        "global_task_budget": args.max_tasks,
        "max_tasks_per_root": args.max_tasks_per_root,
        "resource_guard": {
            "reserve_processes": args.resource_reserve_processes,
            "wait_seconds_per_gate": args.resource_wait_seconds,
            "poll_seconds": args.resource_poll_seconds,
            "max_consecutive_spawn_errors": resource_guard.max_consecutive_spawn_errors,
            "spawn_policy": "bounded retry only for EAGAIN/ENOMEM before child creation; no model retry after CLI starts",
        },
        "docker_invocation": "direct docker CLI using exp10 anonymous config/socket; no shell wrapper",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    persist_progress()
    abort_after_privacy_failure = False
    abort_after_budget_failure = False
    for entry in entries:
        record = {"sample_id": entry["sample_id"], "root_id": entry["root_id"]}
        record["compiler_settings"] = entry["compiler_settings"]
        record["compiler_args"] = entry["compiler_args"]
        if entry["root_id"] in completed_before:
            record.update({"status": "skipped_completed", "source_run": str(resume_path), "resume_artifact": str(resume_source[entry["root_id"]])})
            entry_results.append(record)
            persist_progress()
            continue
        root_run = run / "roots" / entry["root_id"]
        phase = "preflight"
        try:
            root_run.mkdir()
            pre = _run_preflight(entry, root_run / "preflight", docker, compiler_root, args.request_timeout, args.wall_timeout, forbidden, resource_guard)
            record["preflight_status"] = pre.get("status")
            record["candidate_contracts"] = pre.get("candidate_contracts", 0)
            record["analyzed_contracts"] = pre.get("analyzed_contracts", 0)
            record["upstream_entrypoint_eligible_count"] = pre.get("upstream_entrypoint_eligible_count")
            record["enumeration_outcome"] = pre.get("enumeration_outcome")
            record["source_text_declaration_count"] = pre.get("source_text_declaration_count", 0)
            record["preflight_artifact"] = f"roots/{entry['root_id']}/preflight/output"
            if args.mode == "preflight":
                record["status"] = pre.get("status", "failed")
            elif pre.get("status") == "preflight_review_enumeration_mismatch":
                record["status"] = "preflight_review_enumeration_mismatch"
                record["model_tasks_used"] = 0
            elif pre.get("status") not in {"preflight_ready", "preflight_no_model_candidates"}:
                record["status"] = "preflight_failed"
            elif record["enumeration_outcome"] == "review_missing_counts" or record["enumeration_outcome"] == "review_count_mismatch":
                record["status"] = "preflight_review_enumeration_mismatch"
                record["model_tasks_used"] = 0
            elif record["candidate_contracts"] == 0:
                record["status"] = "completed_without_model_calls"
                record["model_tasks_used"] = 0
                empty = root_run / "detect/output"
                empty.mkdir(parents=True, exist_ok=True)
                (empty / "host-result.json").write_text(json.dumps({"status": "completed_without_model_calls", "candidate_contracts": 0, "analyzed_contracts": record["analyzed_contracts"], "source_text_declaration_count": record["source_text_declaration_count"], "model_requests_attempted": 0, "reason": "ACTaint analyzed declarations but found no static sink candidate"}, indent=2) + "\n", encoding="utf-8")
            elif remaining <= 0:
                record["status"] = "budget_exhausted_before_root"
            else:
                phase = "detect"
                cap = task_cap(remaining, record["candidate_contracts"], args.max_tasks_per_root)
                actual_wall_timeout = root_wall_timeout(
                    "detect", args.scale_wall_timeout_with_tasks, args.wall_timeout, cap, args.request_timeout
                )
                record["root_wall_timeout_seconds"] = actual_wall_timeout
                detection = _run_detection(entry, root_run / "detect", docker, compiler_root, args.model, args.request_timeout, actual_wall_timeout, cap, forbidden, resource_guard)
                used = detection.get("model_tasks_used", 0)
                if type(used) is not int or used < 0:
                    raise PlanError("Host CLI task count is invalid")
                remaining = max(0, remaining - used)
                record.update({"status": detection.get("status", "failed"), "model_tasks_used": used, "task_cap_2C": cap, "detection_artifact": f"roots/{entry['root_id']}/detect/output"})
                if used > cap:
                    record["status"] = "task_budget_exceeded"
                    record["budget_error"] = "Observed host CLI task count exceeded the configured per-root cap"
                    abort_after_budget_failure = True
                if record["status"] == "privacy_gate_failed":
                    abort_after_privacy_failure = True
        except PrivacyGateError as error:
            record.update({"status": "privacy_gate_failed", "error_type": type(error).__name__, "error_phase": phase})
            abort_after_privacy_failure = True
            if phase == "detect":
                output = root_run / "detect/output"
                used = _count_cli_tasks(output)
                record["model_tasks_used"] = used
                remaining = max(0, remaining - used)
        except ResourceUnavailable as error:
            record.update({
                "status": "resource_unavailable",
                "error_type": type(error).__name__,
                "error_phase": phase,
                "resource_error": {
                    "stage": error.stage,
                    "waited_seconds": error.waited_seconds,
                    "reason": error.reason,
                    "spawn_errors": error.spawn_errors,
                    "last_snapshot": error.last_snapshot,
                },
            })
            if phase == "detect":
                used = _count_cli_tasks(root_run / "detect/output")
                record["model_tasks_used"] = used
                remaining = max(0, remaining - used)
            entry_results.append(record)
            for pending in entries[len(entry_results):]:
                entry_results.append({
                    "sample_id": pending["sample_id"], "root_id": pending["root_id"],
                    "status": "pending_resource_recovery", "model_tasks_used": 0,
                })
            persist_progress("resource_unavailable")
            break
        except Exception as error:
            record.update({"status": f"{phase}_failed", "error_type": type(error).__name__, "error_phase": phase})
            if phase == "detect":
                output = root_run / "detect/output"
                used = _count_cli_tasks(output)
                record["model_tasks_used"] = used
                remaining_before_failure = remaining
                remaining = max(0, remaining - used)
                if used > remaining_before_failure:
                    record["status"] = "task_budget_exceeded"
                    record["budget_error"] = "Observed host CLI task count exceeded the remaining global budget"
                    abort_after_budget_failure = True
        entry_results.append(record)
        in_progress_status = "privacy_gate_failed" if abort_after_privacy_failure else "task_budget_exceeded" if abort_after_budget_failure else "running"
        persist_progress(in_progress_status)
        if abort_after_privacy_failure or abort_after_budget_failure:
            break
    good_statuses = {"preflight_ready", "preflight_no_model_candidates", "completed", "completed_without_model_calls", "skipped_completed"}
    final_status = "resource_unavailable" if any(r.get("status") == "resource_unavailable" for r in entry_results) else "privacy_gate_failed" if abort_after_privacy_failure else "task_budget_exceeded" if abort_after_budget_failure else ("completed" if all(r.get("status") in good_statuses for r in entry_results) and len(entry_results) == len(entries) else "partial_or_failed")
    persist_progress(final_status)
    print(json.dumps({"run": str(run), "mode": args.mode, "entries": len(entry_results), "global_tasks_remaining": summary["global_tasks_remaining"]}, ensure_ascii=False))
    return 0 if final_status == "completed" else 1


def _looks_like_resource_exhaustion(value: str) -> bool:
    lowered = value.casefold()
    return any(token in lowered for token in ("resource temporarily unavailable", "cannot allocate memory", "fork: resource"))


def _run_detection(entry: dict[str, Any], run: Path, image_id: str, compiler_root: Path, model: str, timeout: int, wall_timeout: int, max_requests: int, forbidden_ids: list[str], resource_guard: ResourceGuard) -> dict[str, Any]:
    """Detection path; explicit budget is passed into ACTaint's existing client."""
    # Re-run the identical preflight-controlled source/compiler checks. Input is
    # copied from the same immutable plan paths, not reconstructed from labels.
    run.mkdir(parents=True, exist_ok=False)
    (run / "input").mkdir()
    shutil.copytree(entry["_source"], run / "input", dirs_exist_ok=True, symlinks=False)
    copied_entry = run / "input" / Path(*PurePosixPath(entry["entrypoint"]).parts)
    if sha256(copied_entry) != entry["entrypoint_sha256"]:
        raise PlanError("Copied detection entrypoint hash differs from plan")
    if tree_sha256(run / "input") != entry["source_tree_sha256"]:
        raise PlanError("Copied detection source tree differs from plan snapshot")
    compiler = compiler_root / "artifacts" / f"solc-{entry['compiler_version']}" / f"solc-{entry['compiler_version']}"
    if compiler.is_symlink() or not compiler.is_file() or sha256(compiler) != entry["compiler_sha256"]:
        raise PlanError("Pinned compiler hash mismatch during detection")
    output = run / "output"
    output.mkdir()
    runner = run / "runner"
    _copy_frozen_runner(runner)
    settings = _runtime_settings("detect", model, timeout, wall_timeout, max_requests)
    container = "actaint-11-" + uuid.uuid4().hex[:12]
    command = _docker_command(run, entry, output, runner, compiler_root, "detect", settings, forbidden_ids, container)
    sys.path.insert(0, str(runner))
    import codex_transport as transport
    from codex_transport import supervise
    original = transport.run_job

    def gated_run_job(job: Path, settings: dict[str, Any], runtime: Path) -> None:
        # Reply before terminating so a concurrently waiting HTTP bridge does
        # not hang; the helper then stops Docker and raises through supervise.
        _gated_run_job(original, job, settings, runtime, forbidden_ids, container)

    transport.run_job = gated_run_job
    def before_cli_spawn(spawn_error: OSError | None = None) -> dict[str, Any]:
        try:
            return resource_guard.wait_ready(context="codex_cli_spawn", spawn_error=spawn_error)
        except ResourceUnavailable:
            _stop_named_container(container)
            raise

    def spawn_container(container_factory: Any):
        return resource_guard.run_spawn(
            container_factory,
            context="detect_docker_run",
        )

    try:
        with (output / "container.stdout.txt").open("w") as out, (output / "container.stderr.txt").open("w") as err:
            stop = lambda: _stop_named_container(container)
            settings["max_requests"] = max_requests
            settings["_before_cli_spawn"] = before_cli_spawn
            settings["_spawn_container"] = spawn_container
            # The guard wraps only Docker's initial Popen. Once Docker starts,
            # a resource error from a nested CLI task must propagate and must
            # never cause this whole detector run to be launched again.
            exit_code = supervise(command, os.environ.copy(), out, err, output, settings, Path(tempfile.gettempdir()), stop)
    except subprocess.TimeoutExpired:
        result = {
            "status": "wall_timeout",
            "model_requests_attempted": _count_model_request_jobs(output),
            "model_tasks_used": _count_cli_tasks(output),
        }
        return result
    except PrivacyGateError:
        return {
            "status": "privacy_gate_failed",
            "model_requests_attempted": _count_model_request_jobs(output),
            "model_tasks_used": _count_cli_tasks(output),
            "privacy_gate_rejections": len(list((output / "calls").glob("*.privacy-gate-rejected.json"))),
        }
    finally:
        transport.run_job = original
    result_path = output / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else {"status": "container_failed_without_result"}
    result["docker_exit_code"] = exit_code
    # The global/per-root budget is in host CLI tasks, including failed tasks.
    # ACTaint request attempts (including gate rejections) are reported separately.
    result["model_tasks_used"] = _count_cli_tasks(output)
    result["model_requests_attempted"] = _count_model_request_jobs(output)
    if list((output / "calls").glob("*.privacy-gate-rejected.json")):
        result["status"] = "privacy_gate_failed"
    stderr_text = (output / "container.stderr.txt").read_text(encoding="utf-8", errors="replace")
    if exit_code and _looks_like_resource_exhaustion(stderr_text):
        raise ResourceUnavailable("detect_docker_runtime", 0.0, resource_guard.snapshot(), 1, "docker_reported_resource_exhaustion")
    _scan_preflight_output(output, forbidden_ids)
    return result


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PlanError as exc:
        print(f"batch_runner: {exc}", file=sys.stderr)
        raise SystemExit(2)
    except ResourceUnavailable as exc:
        print(f"batch_runner: resources unavailable at {exc.stage}: {exc.reason}", file=sys.stderr)
        raise SystemExit(3)

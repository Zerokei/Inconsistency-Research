"""Prepare one frozen case and run ACTaint in Docker, without exposing labels."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit
import uuid


EXPERIMENT = Path(__file__).resolve().parents[1]
REPOSITORY = EXPERIMENT.parents[1]
IMAGE = "actaint-baseline:10-02cb5ee"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def source_selection(case_id: str, requested_entrypoint: str | None) -> tuple[list[dict], dict]:
    index = json.loads((EXPERIMENT / "inputs/source-index.json").read_text())
    case = next((c for c in index["cases"] if c["case_id"] == case_id), None)
    if case is None:
        raise ValueError("Case is not in the frozen test_cases snapshot")
    selected = [f for f in case["source_files"] if f["input_disposition"] == "protocol_source"]
    base = REPOSITORY / "datasets/test_cases" / case_id / "buggy"
    for file in selected:
        path = REPOSITORY / file["path"]
        path.resolve().relative_to(base.resolve())
        if sha(path) != file["sha256"]:
            raise ValueError(f"Frozen source hash mismatch: {file['path']}")
    if requested_entrypoint:
        entry = next((f for f in selected if str((REPOSITORY / f["path"]).relative_to(base)) == requested_entrypoint), None)
        if entry is None:
            raise ValueError("Entrypoint must be an eligible registered protocol source")
    elif len(selected) == 1:
        entry = selected[0]
    else:
        raise ValueError("Case requires an explicit --entrypoint among its eligible sources")
    return selected, entry


def model_configuration(mode: str, model: str | None, base_url: str | None) -> tuple[dict, str | None]:
    if mode == "preflight":
        return {"model": None, "base_url": None}, None
    # This file is ignored; its values are never serialized or passed in argv.
    from dotenv import dotenv_values

    local = dotenv_values(EXPERIMENT / ".env")
    value = lambda key: os.environ.get(key) or local.get(key)
    secret = value("ACTAINT_API_KEY")
    model = model or value("ACTAINT_MODEL")
    base_url = base_url or value("ACTAINT_BASE_URL")
    if not (secret and model and base_url):
        raise ValueError("Configure ACTAINT_API_KEY, ACTAINT_MODEL and ACTAINT_BASE_URL before detection")
    url = urlsplit(base_url)
    if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("Base URL must be an HTTP(S) endpoint without embedded credentials or query parameters")
    return {"model": model, "base_url": base_url}, secret


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--entrypoint")
    parser.add_argument("--mode", choices=("preflight", "detect"), default="preflight")
    parser.add_argument("--backend", choices=("api", "codex-cli"), default="api")
    parser.add_argument("--reasoning-effort", choices=("low", "medium", "high", "xhigh", "max"), default="high")
    parser.add_argument("--model")
    parser.add_argument("--base-url")
    parser.add_argument("--max-requests", type=int, default=4)
    parser.add_argument("--request-timeout", type=int, default=120)
    parser.add_argument("--wall-timeout", type=int, default=600)
    parser.add_argument("--run-id")
    args = parser.parse_args()
    if min(args.max_requests, args.request_timeout, args.wall_timeout) < 1:
        parser.error("Budgets must be positive")
    files, entry = source_selection(args.case, args.entrypoint)
    experiment_manifest = json.loads((EXPERIMENT / "manifest.json").read_text())
    frozen_manifest_sha = experiment_manifest["dataset"]["manifest_sha256"]
    if sha(EXPERIMENT / experiment_manifest["dataset"]["snapshot"]) != frozen_manifest_sha:
        raise ValueError("Frozen dataset manifest hash mismatch")
    if args.backend == "codex-cli":
        settings = {"model": args.model or "gpt-6-luna", "base_url": None}
        secret = None
    else:
        settings, secret = model_configuration(args.mode, args.model, args.base_url)
    settings.update({
        "max_requests": args.max_requests if args.mode == "detect" else 0,
        "request_timeout_seconds": args.request_timeout,
        "wall_timeout_seconds": args.wall_timeout,
        "sdk_max_retries": 0,
        "temperature": 0, "top_p": 0.9,
        "output_token_cap": None,
        "backend": args.backend,
        "reasoning_effort": args.reasoning_effort if args.backend == "codex-cli" else None,
        "request_budget_unit": "Codex CLI tasks" if args.backend == "codex-cli" else "API attempts with SDK retries disabled",
        "harness_is_experimental_factor": args.backend == "codex-cli",
    })
    if args.backend == "codex-cli":
        settings["temperature"] = None
        settings["top_p"] = None
    upstream = json.loads((EXPERIMENT / "provenance/upstream.json").read_text())
    for path, digest in upstream["files_sha256"].items():
        if sha(EXPERIMENT / "third_party/ACTaint" / path) != digest:
            raise ValueError(f"Pinned upstream was modified: {path}")
    inventory = json.loads((EXPERIMENT / "environment/compiler-inventory.json").read_text())
    compiler = next(f["upstream_selection_candidate"] for f in inventory["source_files"] if f["source_path"] == entry["path"])
    plan = json.loads((EXPERIMENT / "environment/compiler-download-plan.v2.json").read_text())
    artifact = next(a for a in plan["artifacts"] if a["version"] == compiler)
    binary = EXPERIMENT / f".runtime/solc-select/artifacts/solc-{compiler}/solc-{compiler}"
    if sha(binary) != artifact["sha256"]:
        raise ValueError("Persisted compiler hash mismatch")
    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + args.mode + "-" + uuid.uuid4().hex[:6]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,100}", run_id):
        raise ValueError("Invalid run ID")
    run = EXPERIMENT / "runs" / run_id
    run.mkdir(parents=True, exist_ok=False)
    sources = run / "input"
    sources.mkdir()
    output = run / "output"
    output.mkdir()
    runner = run / "runner"
    runner.mkdir()
    for name in ("run_case.py", "run_in_container.py", "docker.sh", "codex_transport.py", "file_bridge.py"):
        shutil.copyfile(EXPERIMENT / "tools" / name, runner / name)
    base = REPOSITORY / "datasets/test_cases" / args.case / "buggy"
    for file in files:
        relative = (REPOSITORY / file["path"]).relative_to(base)
        destination = sources / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPOSITORY / file["path"], destination)
    entrypoint = str((REPOSITORY / entry["path"]).relative_to(base))
    manifest = {
        "schema_version": 1, "run_id": run_id, "mode": args.mode,
        "case_id": args.case, "selection": "User-authorized single-case integration; no accuracy claim",
        "dataset_manifest_sha256": frozen_manifest_sha,
        "source_index_sha256": sha(EXPERIMENT / "inputs/source-index.json"),
        "sources": files, "entrypoint": entrypoint, "entrypoint_sha256": entry["sha256"],
        "compiler_version": compiler, "compiler_sha256": artifact["sha256"],
        "upstream_commit": upstream["commit"], "upstream_files_sha256": upstream["files_sha256"],
        "runner_sha256": {p.name: sha(p) for p in runner.iterdir()},
        "settings": settings, "image": IMAGE,
        "input_policy": "Eligible registered protocol sources only; no descriptions, labels, fixed code or public reproductions mounted",
        "adaptations": ["in-memory input and service configuration", "request/response and graph logging", "request timeout and disabled SDK retries", "preflight only: sink processing captures prompts and returns an offline sentinel"],
    }
    if args.backend == "codex-cli":
        manifest["adaptations"] += ["Codex harness and High reasoning", "system content replaces built-in instructions; original assistant formatting message appended to user input", "temperature/top_p not applied by CLI", "host CLI file bridge; container remains offline"]
    write_json(run / "manifest.json", manifest)
    docker = ["sh", str(EXPERIMENT / "tools/docker.sh")]
    actual_id = subprocess.check_output(docker + ["image", "inspect", IMAGE, "--format", "{{.Id}}"], text=True).strip()
    expected_id = json.loads((EXPERIMENT / "results/environment/docker-image.inspect.json").read_text())["Id"]
    if actual_id != expected_id:
        raise ValueError("Docker image differs from the verified environment")
    write_json(run / "image.json", {"tag": IMAGE, "id": actual_id})
    if args.backend == "codex-cli":
        version = subprocess.check_output(["codex", "--version"], text=True).strip()
        auth = subprocess.run(["codex", "login", "status"], capture_output=True, text=True)
        if auth.returncode or "ChatGPT" not in auth.stderr + auth.stdout:
            raise ValueError("Codex must be signed in with ChatGPT for the subscription backend")
        write_json(run / "codex.json", {"version": version, "auth_mode": "ChatGPT subscription", "model": settings["model"]})
    container_name = "actaint-10-" + uuid.uuid4().hex[:12]
    command = docker + ["run", "--rm", "--init", "--name", container_name, "--platform", "linux/amd64", "--env", "PYTHONHASHSEED=0"]
    process_env = os.environ.copy()
    if args.mode == "preflight" or args.backend == "codex-cli":
        command += ["--network", "none"]
        process_env.pop("ACTAINT_API_KEY", None)
    else:
        command += ["--env", "ACTAINT_API_KEY"]
        process_env["ACTAINT_API_KEY"] = secret
    for origin, destination, readonly in [
        (sources, "/work", True), (output, "/out", False),
        (run / "manifest.json", "/run.json", True),
        (runner, "/runner", True),
        (EXPERIMENT / ".runtime/solc-select", "/opt/actaint-env/.venv/.solc-select", True),
    ]:
        command += ["--mount", f"type=bind,src={origin},dst={destination}" + (",readonly" if readonly else "")]
    command += ["--workdir", "/work", IMAGE, "/runner/run_in_container.py", "--manifest", "/run.json", "--out", "/out"]
    with (output / "upstream.stdout.txt").open("w") as stdout, (output / "upstream.stderr.txt").open("w") as stderr:
        try:
            if args.mode == "detect" and args.backend == "codex-cli":
                from codex_transport import supervise

                stop = lambda: subprocess.run(docker + ["stop", "--time", "5", container_name], capture_output=True, timeout=20)
                exit_code = supervise(command, process_env, stdout, stderr, output, settings, Path(tempfile.gettempdir()), stop)
            else:
                completed = subprocess.run(command, env=process_env, stdout=stdout, stderr=stderr, timeout=args.wall_timeout)
                exit_code = completed.returncode
        except subprocess.TimeoutExpired:
            subprocess.run(docker + ["stop", "--time", "5", container_name], capture_output=True, timeout=20)
            write_json(run / "host-status.json", {"status": "wall_timeout", "seconds": args.wall_timeout})
            print(json.dumps({"status": "wall_timeout", "run": str(run)}))
            return 1
    result_path = output / "result.json"
    result = json.loads(result_path.read_text()) if result_path.exists() else {"status": "container_failed_without_result"}
    write_json(run / "host-status.json", {"exit_code": exit_code, "status": result["status"]})
    print(json.dumps({"run": str(run), "status": result["status"], "model_requests_attempted": result.get("model_requests_attempted"), "contracts": len(result.get("contracts", []))}, ensure_ascii=False, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

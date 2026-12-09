#!/usr/bin/env python3
"""Expand one lazy relation stub from its bound project fact store."""

from __future__ import annotations

import argparse
from pathlib import Path

from closure_stubs import build_graph, expand_stub, load_project
from common import EXP_DIR, REPO_ROOT, load_json, repo_path, sha256_file, write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--analysis", required=True, type=Path)
    parser.add_argument("--stub-ref", required=True)
    parser.add_argument("--via-function-ref")
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def _repo_or_absolute(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def main() -> int:
    args = parse_args()
    analysis_path = _repo_or_absolute(args.analysis)
    output_path = _repo_or_absolute(args.output)
    analysis = load_json(analysis_path)
    config_binding = analysis["bindings"]["config"]
    config_path = repo_path(config_binding["path"])
    if sha256_file(config_path) != config_binding["sha256"]:
        raise RuntimeError("analysis-bound config changed")
    config = load_json(config_path)
    catalog_binding = analysis["bindings"]["project_catalog"]
    catalog_path = repo_path(catalog_binding["path"])
    if sha256_file(catalog_path) != catalog_binding["sha256"]:
        raise RuntimeError("analysis-bound project catalog changed")
    project = load_project(catalog_path)
    graph = build_graph(project, config)
    expansion = expand_stub(
        project,
        graph,
        analysis,
        args.stub_ref,
        via_function_ref=args.via_function_ref,
    )
    expansion["bindings"] = {
        "analysis": {
            "path": str(analysis_path.relative_to(REPO_ROOT)),
            "sha256": sha256_file(analysis_path),
        },
        "project_catalog": catalog_binding,
        "config": {
            "path": str(config_path.relative_to(REPO_ROOT)),
            "sha256": sha256_file(config_path),
        },
    }
    write_json(output_path, expansion)
    print(output_path.relative_to(REPO_ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

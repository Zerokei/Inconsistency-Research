#!/bin/sh
# Run during Codex Cloud environment setup; never starts inference.
set -eu
repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$repo_dir"
command -v uv >/dev/null 2>&1 || {
    echo "Install uv in this environment, then rerun sh tools/cloud_setup.sh." >&2
    exit 1
}
uv sync --locked
uv run --locked python -m src.checkpoint
uv run --locked pytest -q tests \
    experiments/02-astra-medium-pilot/tools/test_evaluate_pilot.py \
    experiments/03-astra-high-pilot/tools/test_run_codex.py \
    experiments/03-astra-high-pilot/tools/test_evaluate_high.py \
    experiments/04-astra-ultra-pilot/tools/test_run_ultra.py \
    experiments/04-astra-ultra-pilot/tools/test_evaluate_ultra.py

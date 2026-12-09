#!/bin/sh
# Run during Codex Cloud environment setup; never starts inference.
set -eu
repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
while [ "$repo_dir" != / ]; do
    if [ -d "$repo_dir/datasets" ] && [ -d "$repo_dir/experiments" ]; then
        break
    fi
    repo_dir=$(dirname -- "$repo_dir")
done
if [ ! -d "$repo_dir/datasets" ] || [ ! -d "$repo_dir/experiments" ]; then
    echo "Could not locate repository root containing datasets/ and experiments/." >&2
    exit 1
fi
cd "$repo_dir"
command -v uv >/dev/null 2>&1 || {
    echo "Install uv in this environment, then rerun sh misc/environment/cloud_setup.sh." >&2
    exit 1
}
uv sync --locked
uv run --offline python experiments/_shared/verify.py
uv run --locked pytest -q

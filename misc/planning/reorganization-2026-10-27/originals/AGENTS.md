When you want to run python code, you must use the `uv run` command to execute it.

## Repository layout

- `src/` — shared library: detection (runner / input_builder / batch), eval (judge / aggregate), prompts (versioned), analysis (failure-mode utilities)
- `experiments/<NN-name>/` — one directory per experiment; each contains `manifest.json`, `README.md`, `results/`, and optionally `docs/`
- `datasets/` — frozen input corpora (Code4rena, DeFiHackLabsCVEs)
- `tests/` — pytest suite for shared `src/` library
- `docs/superpowers/` — specs and plans that span multiple experiments

## Adding a new experiment

1. Pick the next number: `experiments/02-<short-slug>/`
2. Copy `experiments/01-baseline/manifest.json` as a starting template; edit fields
3. If the experiment needs a new prompt: add `src/prompts/<exp_slug>_v1.py` and re-export from `src/prompts/__init__.py`
4. Run pipeline with `--output-root experiments/02-<slug>/results/...` overrides
5. Commit the manifest + README alongside the results so the experiment is self-describing

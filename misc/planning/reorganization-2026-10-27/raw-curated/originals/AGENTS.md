When running Python code, always use `uv run`.

## Repository layout

- `datasets/Code4rena/`, `datasets/DeFiHackLabsCVEs/`, `datasets/metadata/` — frozen source corpora and original metadata; do not overwrite them during curation or experiments.
- `datasets/curation/` — classification workbench and case-level source, identity, inclusion/exclusion and review evidence. The workbench has its own Git history and AGENTS.md.
- `datasets/releases/` — versioned dataset releases, when published; experiments keep the exact reference snapshots they used.
- `experiments/<NN-name>/` — experiment-specific code, prompts, tests, protocol, inputs, requests, responses, results, and documentation.
- `experiments/_shared/` — shared execution, evaluation, graph and integrity code and tests. The legacy import package is `src`; root `src` and `tests` are compatibility links.
- `misc/` — literature, writing, cross-experiment planning, migration records and environment tooling.
- Root configuration, `.agents/` and `.claude/` remain repository-level entry points.

## Adding an experiment

1. Use the next unused experiment number (currently `10-<short-slug>`).
2. Start from an existing manifest and describe the new question, data version, model/prompt, source inputs, evaluation and budget.
3. Keep experiment-specific implementations, prompts and tests in that experiment. Reuse `experiments/_shared/` for genuinely shared behavior.
4. Store all generated inputs, requests, outputs, failures and results within the experiment using explicit output paths.
5. Preserve historical records and hashes. Resolve moved paths through the compatibility layout; never rewrite historical model-visible text or overwrite a frozen run to fix paths.
6. Save README, manifest and continuation notes with the results. Read `experiments/AGENTS.md` and any experiment-specific instructions before continuing.

## Verification

- Run `uv run --offline python -m src.checkpoint` to verify saved experiment 01–04 state without inference.
- Run `uv run --offline pytest -q` for the configured shared and experiment tests.
- Run `uv run --offline python misc/planning/reorganization-2026-10-27/verify_layout.py` for relocation integrity.
- Other read-only experiment verifiers are listed in `experiments/README.md`.
- Classification updates, previews and publication are separate work; do not run them as a side effect of experimental research or repository verification.

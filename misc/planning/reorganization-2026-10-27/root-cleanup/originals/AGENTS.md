When running Python code, always use `uv run`.

## Repository layout

- `datasets/raw/` — immutable source corpora and original metadata; preserve source records and dates.
- `datasets/curated/` — maintained classified dataset, source supplements, registry/materials and case-level evidence.
- `experiments/<NN-name>/` — experiment-specific protocols, code, prompts, tests, inputs, requests, responses, results and documentation.
- `experiments/_shared/src/` and `experiments/_shared/tests/` — shared execution, evaluation, analysis and integrity code/tests. There are no root-level source/test compatibility paths; invoke shared modules with `PYTHONPATH=experiments/_shared`.
- `misc/` — literature, writing, planning history, migration records and environment tooling.

## Adding a new experiment

1. Use the next unused experiment number (currently `10-<short-slug>`).
2. Start from a suitable manifest and state the research question, curated dataset version, model/prompt, source inputs and evaluation protocol.
3. Keep experiment-specific implementation, prompts and tests with that experiment. Put genuinely shared behavior in `experiments/_shared/`.
4. Construct new inputs from the curated dataset registry and record the exact selected identities, sources and input snapshot in the experiment. Do not treat raw corpora as the current sample set.
5. Keep generated requests, responses, failures and results within the experiment. Preserve historical experiment inputs and hashes; path compatibility must not alter historical model-visible text.
6. Save the manifest, README and continuation notes with results. Read `experiments/AGENTS.md` and experiment-specific instructions first.

## Verification

- `PYTHONPATH=experiments/_shared uv run --offline python -m src.checkpoint` verifies saved experiment state without inference.
- `uv run --offline pytest -q` runs configured shared and experiment tests.
- `uv run --offline python misc/planning/reorganization-2026-10-27/verify_layout.py` verifies relocation integrity.
- Dataset classification updates, previews and publication are separate from experiment verification. Never publish unless the user explicitly requests publication.

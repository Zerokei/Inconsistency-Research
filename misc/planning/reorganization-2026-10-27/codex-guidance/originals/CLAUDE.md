When running Python code, always use `uv run`.

## Repository layout

- `datasets/raw/` — immutable source corpora and original metadata; preserve source records and dates.
- `datasets/curated/` — maintained classified dataset, source supplements, registry/materials and case-level evidence.
- `experiments/<NN-name>/` — experiment-specific protocols, code, prompts, tests, inputs, requests, responses, results and documentation.
- `experiments/_shared/src/` and `experiments/_shared/tests/` — shared execution, evaluation, analysis and integrity code/tests. Invoke shared modules with `PYTHONPATH=experiments/_shared`; the root has no source/test aliases.
- `misc/` — literature, writing, planning history, migration records and environment tooling.

## Adding a new experiment

1. Use the next unused experiment number (currently `10-<short-slug>`).
2. Start from a suitable manifest and state the research question, curated dataset version, model/prompt, source inputs and evaluation protocol.
3. Keep experiment-specific implementation, prompts and tests with that experiment. Put genuinely shared behavior in `experiments/_shared/`.
4. Construct new inputs from the curated dataset registry and record the exact selected identities, sources and input snapshot in the experiment. Do not treat raw corpora as the current sample set.
5. Keep generated requests, responses, failures and results within the experiment. Preserve historical experiment inputs and hashes; path compatibility must not alter historical model-visible text.
6. Save the manifest, README and continuation notes with results. Read `experiments/AGENTS.md` and experiment-specific instructions first.

## Verification

- `uv run --offline python experiments/_shared/verify.py` verifies the saved checkpoint and experiments 05–09 without inference. Use `--experiment 05` (or another experiment number) to select one.
- `uv run --offline pytest -q` runs configured shared and experiment tests.
- The verifier creates any legacy path view it needs in a temporary directory; do not recreate root compatibility aliases.
- Dataset classification updates, previews and publication are separate from experiment verification. Never publish unless the user explicitly requests publication.

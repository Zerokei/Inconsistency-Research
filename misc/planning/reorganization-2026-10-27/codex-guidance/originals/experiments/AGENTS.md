# Experiment continuity

- Read the repository's `CONTINUE.md` and the experiment's `CONTINUE.md` before continuing an existing run.
- Use `uv run --offline python experiments/_shared/verify.py` for read-only verification; use `--experiment 05` through `--experiment 09` to select one experiment. It must never call a model and builds legacy path views only in a temporary directory.
- Preserve historical prompts, responses, results, metadata and hashes. Do not rewrite frozen experiment documents or recreate old root-level aliases.
- Resume saved requests only after their identity and output checks pass. Preserve terminal platform refusals. New data or changed model settings belong in a new experiment.
- Update the continuation note with completed work, pending items and the next command when saving a new checkpoint.

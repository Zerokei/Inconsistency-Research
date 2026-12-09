# Experiment continuity

- Read the repository's `CONTINUE.md` and the experiment's `CONTINUE.md` before continuing an existing run.
- Use `uv run python -m src.checkpoint` for read-only migration verification; it must never call a model.
- Preserve historical prompts, responses, results, metadata and hashes. Resolve legacy checkout paths at read time; write repository-relative paths for new artifacts.
- Resume saved requests only after their identity and output checks pass. Preserve terminal platform refusals. New data or changed model settings belong in a new experiment.
- Update the continuation note with completed work, pending items and the next command when saving a new checkpoint.

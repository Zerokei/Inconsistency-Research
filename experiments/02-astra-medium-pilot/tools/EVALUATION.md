# Offline evaluation adapter

Run these commands from the repository root. They make no model calls:

```sh
uv run python experiments/02-astra-medium-pilot/tools/evaluate_pilot.py prepare
uv run python experiments/02-astra-medium-pilot/tools/evaluate_pilot.py ingest
```

Prepare after the selected detection runs finish. `sample.json` must contain
`{"audits": [{"audit_id": "Code4rena/project"}]}`. The new report path is
`results/raw/<dataset>/<audit>/gpt-6-astra-medium.txt` within this experiment.
Three historical reports are read from `01-baseline/results/raw/`.

The generated `requests/eval/index.json` lists request paths. Each per-audit request
has evaluator `instructions`, `prompt`, `output_schema`, and an absolute `output_path` pointing to
`responses/eval/<dataset>__<audit>.json`. The external runner must send ONLY the
instructions, prompt, and output schema to a fresh judge session. `private_metadata` contains the
model-to-anonymous-label mapping and local paths, and must not be sent to the judge.
Labels are shuffled deterministically and independently for each audit.

Each request includes the exact baseline extraction, lenient, and strict rubrics.
The evaluator instructions and batch template are versioned in
`src/prompts/astra_medium_pilot_v1.py` and exported by `src.prompts`.
`prompts/eval_batch_v1.txt` in this experiment is retained as the original frozen
template snapshot; the shared prompt module supplies the runtime template.
Each report has one finding extraction and shares its F IDs between both rubrics.
All GT items and all valid reports are judged in that audit's single response.
The adapter validates exact report/GT coverage, sequential F IDs, finding references,
boolean decisions, nonempty reasons, verbatim evidence excerpts, and unchanged
report/GT content. It rejects missing or inconsistent results rather than silently
dropping GT items. A strict=true / lenient=false decision is retained and flagged.

`<RUN FAILED: ...>` reports, empty files, and missing files are excluded from the
judge prompt. They remain completion failures in the all-output recall denominator.
The summary also reports recall restricted to completed outputs. Precision counts
distinct matched report findings, as in the shared evaluator; multiple findings
matching one GT count separately. Unmatched findings are counted, not declared
proven false positives. Zero precision denominators are shown as n/a.

Ingest expects pure JSON responses. By default every requested audit must have a
response. `ingest --allow-partial` writes a clearly labeled partial summary and
excludes pending audit evaluations from all model denominators.

## Interpretation limits

This pilot changes the judge from separate GPT-5.4 extraction/per-GT calls to one
Astra medium batch per audit. All four models' reports are rejudged uniformly, but
the scores are not interchangeable with historical baseline scores. Four reports
and both rubrics share one context, so their decisions can influence each other.
GT is visible during extraction in this procedure. Anonymous labels and explicit
independence instructions reduce disclosure but do not establish statistical
independence or remove style recognition. The new detector and judge also use the
same model/configuration, which can cause correlated errors or self-preference.
Use this pilot for a first comparison; manually review disputes before making
claims about model superiority.

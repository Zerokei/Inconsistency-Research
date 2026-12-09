# 权限的边界 · 数据工作台

This local static site and CLI read the v2 dataset directly from `datasets/test_cases/`, `datasets/excluded_cases/`, `datasets/ac_categories.json`, and `datasets/manifest.json`. Each case's compact public metadata lives in `description/case.json`; its full explanation, classification rationale, review history, evidence anchors, and semantic source annotations live in `description/index.html`. Structured research details use the three uniform JSON attachments described below.

[Evaluation Reference 制定规范](EVALUATION_REFERENCE_SPEC.md) defines the detector-neutral GT field, evidence requirements, review states, and frozen Judge projection. The workbench implements first-import hydration, source quote/line/hash validation, generated HTML display, manifest reference hashes, and versioned source supplements. The synthetic [example](examples/evaluation-reference-v1/description/case.json) is outside the dataset. All 120 test cases contain one reference each: 120 source_checked, 0 disputed, and 0 insufficient_evidence after the [eight-case review](evaluation-reference-revisions/20261029-eight-review/README.md) and user-authorized [LAND NFT runtime reconstruction](source-reconstruction-runs/20261029-landnft-minter-r3/README.md). Minter is explicitly reconstructed, bound to historical runtime, and validated on 30 local EVM checks; it is not recovered original project Solidity. Experiments should state whether this source stratum is included. These are agent reviews; human_reviewed is 0. Judge v9 reads the compact metadata and external reference details; Judge v1–v8 and their frozen inputs remain unchanged.

The generated site is disposable build output at `misc/dataset-workbench/dist/`. Case URLs are `cases/<case_id>.html`, category URLs are `patterns/<id>.html`, and local case files are mirrored under `dist/cases/<case_id>/`. The original frontend layout is restored from Site commit `1427632e34b3d88ff4d1516418874c11486b2cf6`: grouped Pattern lists, search and filter controls, the entries table, and native case pages with annotated source code. Case details are rendered directly in the page.

Current metadata uses `metadata_schema_version: 3`. `source_records` is the path `assets/source-records.json`; `fixed_version`, when researched, is `assets/fixed-version.json`. `evaluation_reference` has only `judge` and `details`: the former lists only finding ID and description; the latter is `assets/evaluation-reference.json`. Paths are relative to `description/`. `sources` retains only path, SHA-256 and available line count. The source-records attachment is an envelope `{metadata_schema_version: 3, records, sources}` preserving both the original source records and complete source metadata (snippets, origin, provenance, flags, upstream path, commit and Git blob). Full reference v1 evidence, quotes, source binding, revision and reviews remain in the reference attachment. The inline Judge index is generated from that attachment and must match it; it is not a second independently edited GT. Moving storage does not increment a finding's revision or change its content digest.

`case_metadata.expand_metadata()` restores the original structure after checking canonical paths, manifest asset SHA-256/bytes, and inline/detail consistency. Workbench validation, rendering, source supplements and reference revisions use this resolver. The details remain visible in the existing case HTML, with explicit attachment links. Legacy inline and v2 data can be expanded for migration, but a registered dataset layout rejects entries written back in an older format; the archived initial-import example remains a v1 storage example.

Layout migration is a separate transaction:

```sh
uv run --offline --no-cache python misc/dataset-workbench/workbench.py compact-metadata \
  --run misc/dataset-workbench/metadata-layout-runs/20261029-v3 \
  --reason '统一详情附件，精简 case.json'
```

The run seals all parent files and proposed writes, registers the detail assets, regenerates case links and manifest hashes, and verifies exact expansion back to the parent metadata. It rolls back on failure. Existing source, evidence bytes, reference revisions/reviews, classification and historical experiments are preserved. Applied runs cannot be overwritten; a fully migrated dataset is an idempotent no-op with a fresh unused run path. Do not manually repeat the already-applied run.

If an editor writes back the exact legacy case JSON after migration, `restore-metadata-entry --run <applied-layout-run> --case <id>` can restore its sealed compact entry. It requires the same manifest, verifies the sealed output and current detail assets, and refuses any semantic metadata change. The reverted file and recovery event are archived separately under `metadata-layout-repairs/`. It cannot overwrite a later research revision. In the manifest, `metadata_layout.cases` counts all registered compact cases; transaction `applied.json.cases` counts only cases changed by that run.

`frontend/` contains the presentation assets. `site_data.py` compiles the current metadata, classification map, and semantic case HTML into the frontend's build output. It does not maintain another authored case database. Images, attachments, current classification reasons, per-label summaries, and review history remain linked to the canonical case contents. Full source views are generated with original line numbers and SHA-256 values. `excluded.html` and older report URLs redirect to the corresponding current views.

Run commands from the repository root:

```sh
UV_CACHE_DIR=/private/tmp/reorg-uv-cache uv run --offline --no-sync python misc/dataset-workbench/workbench.py validate
UV_CACHE_DIR=/private/tmp/reorg-uv-cache uv run --offline --no-sync python misc/dataset-workbench/workbench.py build
UV_CACHE_DIR=/private/tmp/reorg-uv-cache uv run --offline --no-sync python misc/dataset-workbench/workbench.py preview
```

`preview` binds only to `127.0.0.1:8766` or `127.0.0.1:8767`, reusing an existing workbench preview when present. It does not publish the site.

When the user explicitly decides a classification, record it in the canonical detail page and category map with:

```sh
UV_CACHE_DIR=/private/tmp/reorg-uv-cache uv run --offline --no-sync python misc/dataset-workbench/workbench.py update <case_id> \
  --status classified --category <category-id> --summary "..." \
  --reason "..." --review-note "..."
```

For a case with multiple labels, existing per-label summaries are retained. Change one explicitly with `--category-summary <category-id>="..."`; repeat the option for additional labels.

Fixed-version research is stored in each test case's `description/assets/fixed-version.json`, referenced by `case.json.fixed_version`; its exact provenance, verification and limitations follow [the collection protocol](../fixed-collection/2026-10-29/PROTOCOL.md). Edit that detail file, then synchronize its visible HTML section and manifest asset hashes with:

```sh
UV_CACHE_DIR=/private/tmp/reorg-uv-cache uv run --offline --no-sync python misc/dataset-workbench/workbench.py sync-fixed --case <case_id>
```

Omit `--case` to synchronize all recorded cases. The command preserves a versioned manifest snapshot and registers fixed files separately as `fixed_source_files`; existing `source_files` remain the buggy detection input. `validate` checks fixed file hashes, version identifiers, scope and manifest registration. A verified fix concerns the registered finding and does not certify the whole contract as a clean negative.

An explicit user admission may be stored as `test_admission: {"included": true, "expected_label": "TN", "decision_by": "user", "decided_at": "YYYY-MM-DD"}`. It requires a verified fixed version with source files and an `authorization_review` of `eligible_with_assumptions` with nonempty assumptions. Validation checks the admission and the case page displays its assumptions; the decision is not a human security audit. Freeze an explicit source/hash selection for the intended fixed test cohort, such as the [46-case selection](../fixed-test-scope/2026-10-30-initial-review-admission/selection.json), rather than selecting every verified version. Admission and review fields are evaluation metadata and must stay out of detector input. The accepted source-level standard admits an initially reviewed fixed source when the original fix is confirmed and the reviewed authorization paths show no additional issue. Complete build closure, whole-protocol security proofs, and historical deployment reconstruction are not universal admission gates; retain scope assumptions without reopening passed reviews solely for those omissions. Specific recorded authorization risks remain outside that passed-review cohort.

For an explicitly authorized cleanup of archived fixed-context work attachments, use `--refresh-context` together with one or more explicit `--case <case_id>` options. This refresh may replace, add, or remove only that case's `description/assets/fixed/` attachments; all other assets and fixed Solidity source bindings remain strictly verified. Context symlinks are rejected. Do not use this option for a global sync.

Exact npm dependencies may be recorded separately from Git and chain versions. Add a `versions` entry with `package`, exact `version`, canonical npm or Yarn registry `resolved_url`, archive `sha1`, and SHA-512 `integrity`; each extracted Solidity file carries the same identity in `source_package`, with its package-relative `upstream_path` and source-file SHA-256. Preserve the lockfile URL, including its SHA-1 fragment when present. If the lockfile lacks SHA-512 integrity, compute it from the verified archive and record that provenance. `source_url` must equal the pinned registry archive URL. Validation rejects mutable ranges, a mismatched package/archive/hash, missing or malformed integrity, noncanonical archive paths, package path traversal, and conflicting chain/package identities. Archive integrity and extracted bytes are checked during the source collection run; the workbench validates the registered bindings without downloading packages.

The completed first import of all `test_cases` is archived at `misc/dataset-workbench/evaluation-reference-runs/20261029-v1`. It contains a baseline, per-case source/analysis packets, and one authored draft per case. The initial import used the following command; the applied run cannot be imported again:

```sh
UV_CACHE_DIR=/private/tmp/reorg-uv-cache uv run --offline --no-sync python misc/dataset-workbench/workbench.py sync-evaluation-references \
  --run misc/dataset-workbench/evaluation-reference-runs/20261029-v1 \
  --reason '按规范建立全部test_cases参考'
```

The run includes an integrity seal for its baseline, original manifest, every packet, every draft and the independent review log. The seal is checked before preparation and before canonical writes. Before writing canonical files, the command verifies the frozen baseline, source SHA-256 values, evidence line ranges and exact quotes, authoring IDs, qualifications, and review-content hashes. It creates byte backups under that run's `before/` directory and appends import events with reviewer identities and old-to-new finding ID mappings. Concurrent fixed-version metadata/display updates are preserved only after checking that the original authorization facts, labels and buggy sources remain unchanged. The import journal records these differences and archives the actual integration parent. If dataset validation fails, it rolls back the write and retains a failed-attempt journal; an applied run is immutable and cannot be applied again. This command supports the initial import only. Later source supplements use `supplement-sources`; reference-only changes use `revise-evaluation-references`. Both require a new run with parent revision and explicit ID mapping.

`evaluation_references.judge_projection()` projects only finding facts, locations, evidence quotes and qualifications. It omits review metadata, hashes, and classification fields. Judge v9 expands compact metadata and consumes the same projection after checking every cited source path and hash against the exact detector input. Prepare freezes the full manifest, compact case JSON, detail attachments, evidence and source binding in a portable snapshot; the bundled helpers verify it without the mutable repository. v1–v8 code and frozen packages remain unchanged. The explicit `accepted_review_statuses` allowlist currently admits only `source_checked` and `human_reviewed`. The full registry and withheld reasons remain program metadata and are never sent to the model. Partial GT produces only ready-subset matching metrics; case recall/precision remain undefined, extra-finding analysis pauses, and withheld references are not FN/FP or extra vulnerabilities. All-withheld cases make zero model calls.

For an explicitly requested source supplement, use a new sealed run under `source-supplement-runs/` and the `supplement-sources` command. The run contains `plan.json`, `reference.json`, original source bytes, evidence snapshots and an `integrity.json` inventory. The plan binds the integration parent manifest/categories/metadata/HTML hashes, parent reference revision/hash, complete old-to-new finding ID mapping, immutable GitHub repository commits, per-file Git blob SHA-1 and SHA-256. A dependency may retain its own repository and pinned commit rather than inheriting the main audit version. Only new `buggy/` Solidity files and new evidence assets may be added; existing sources and classifications are preserved. Same-version deployment scripts may be registered as `source_code: true` evidence assets with their own upstream path and Git blob binding, without duplicating Solidity or putting scripts/reports into the detector source list. A supplement must contain new Solidity or such deployment code, and no old finding may map to an empty ID list. A temporary case view validates every reference quote and review hash before canonical writes; the transaction archives the prior manifest, metadata, HTML and categories under `before/`, rolls back on validation failure, and writes `applied.json` once. This entry point records agent source review, not human review. It does not make the source collection a complete compilation project.

The first applied supplement is [BendDAO H-07](source-supplement-runs/20261029-benddao-h7/applied.json), at the audit commit cited by the original finding. It added the public liquidation entry and four proxy/dispatch/base contracts, preserved the original flattened logic, and revised reference H-07 from revision 1 to 2. The run is already applied and must not be reapplied:

```sh
uv run --offline --no-cache python misc/dataset-workbench/workbench.py supplement-sources \
  --run misc/dataset-workbench/source-supplement-runs/20261029-benddao-h7 \
  --reason '补齐原审计提交的外层入口及调用链'
```

The [remaining-case audit](source-supplement-runs/20261029-remaining-audit/summary.json) covers all 13 not-ready references after BendDAO. Six cases have missing Solidity/business-path code, and TraitForge only lacked a deployment configuration script. Four cases received 11 original Solidity files; TraitForge received one source-bound TypeScript deployment asset. Wildcat and TraitForge became source_checked. At the time of that audit, MIMO remained insufficient_evidence and Decent/Gondi retained protocol/role disputes; the later eight-case review supersedes those statuses with additional primary evidence. The original Minter for LAND NFT and Pool for Carrot could not be recovered as verified original Solidity. No classifications, historical experiments, or finding counts were changed. That audit recorded 39 passing directed tests; no model, detector, compilation or PoC was run.

For an authorized reference-only change, create a new sealed run under `evaluation-reference-revisions/` with `plan.json`, `reference.json` and any new evidence assets. Run `revise-evaluation-references --run <run> --reason <reason>`. The transaction uses the same parent hashes, quote validation, backups, integrity checks and rollback as source supplements, but rejects source/deployment-code additions and finding renames, splits or deletions. It preserves the existing detector source files and records a separate `reference_revisions` event; the user’s decision is recorded without automatically claiming human review.

The first such [revision](evaluation-reference-revisions/20261029-trustpad-r2/applied.json) updates TrustPad V-1 to revision 2, source_checked by an agent. It states the combined untrusted-history/accounting mechanism from registered source, keeps payout and historical instance qualifications, and archives the pinned public PoC while explicitly recording its callback return-value defect. That PoC is not execution-success evidence. There are now 44 passing workbench tests; no detector, model, compilation or PoC was run for the revision.

The [Melo revision](evaluation-reference-revisions/20261029-melo-r2/applied.json) updates V-1 to revision 2, agent source_checked, with the pinned PoC and a short incident-report excerpt as evaluation evidence. The original registered Solidity already covers minting and token movement; no detector source was added. The reference corrects the string parameter signature and describes unsupported public issuance followed by sale. It does not require an inferred cross-chain meaning for txId. The PoC was not executed and only logs a final balance without a profit assertion; historical bytecode/state and realized proceeds remain unverified in this revision.

The [NOVO revision](evaluation-reference-revisions/20261029-novo-r2/applied.json) corrects an overly broad disputed status: the registered source confirms the missing allowance check, while the historical proxy binding remains an explicit qualification. It adds the pinned original PoC and incident excerpt, uses the local INOVO interface documentation to support the allowance boundary, and replaces an incorrect function location with the actual transfer and balance-update paths. It changes no detector source, classification or frozen experiment; no PoC or model was run.

Source additions affect future detector inputs. Frozen experiment manifests, detector runs and prepared Judge packages keep their original source scopes; they are never retroactively expanded. A detector run that omitted the newly necessary files still fails the v7 scope gate for the revised reference.

Public exploit reproductions belong in `description/assets/`, outside `buggy/` and all detector source lists. A PoC is evaluation evidence, even when it is written in Solidity. To correct an already registered `public-reproduction` source, prepare a new sealed run under `poc-relocation-runs/` and use `relocate-poc --run <run> --reason <reason>`. This transaction requires parent manifest, classification, metadata, detail and reference hashes; preserves the PoC bytes and full provenance as an attachment; removes only that PoC from source registration; and updates HTML, compact metadata and the manifest together. Reference source scope and locations retain protocol code only; PoC quotations retain their evidence IDs, exact lines, hashes and support roles as `secondary` attachment evidence. The reference revision increments with an explicit unchanged finding ID mapping. Existing protocol code, classifications, detector runs and frozen evaluation inputs remain unchanged. The command rejects protocol/root-cause source relocation, conflicting destination bytes and overwritten runs, and rolls back failed validation.

The current command is restricted to the reviewed ALP case and `ALP_exp.sol`; it does not automatically classify or migrate other Solidity files.

```sh
uv run --offline --no-cache python misc/dataset-workbench/workbench.py relocate-poc \
  --run misc/dataset-workbench/poc-relocation-runs/<new-run> \
  --reason '将公开攻击复现与待测协议源码分开'
```

The v7 prompt adapter projects each stage independently. Matching sees canonical reference facts; calibration matching examples retain the educational decision and explanation while omitting reviewer and provenance hashes. Normalization sees only report text. Alignment may use prior match reference IDs and report quotations, not GT facts. Source screening sees the detector source and unmatched report claims, not GT. v1–v6 prepared inputs and judgments are frozen and are not automatically re-evaluated; v7 is a new experiment protocol.

Use `--status excluded` to move the case into `datasets/excluded_cases/`; excluded cases cannot have category IDs. A changed decision archives the prior manifest and category map under `misc/dataset-workbench/snapshots/`, increments `registry_version`, and appends the review note to the case HTML. Repeating the same decision is idempotent and creates no extra snapshot or history row. It never edits the frozen raw corpus or historical experiment inputs. Re-run `validate` and `build` after an update.

Python tests for this tool are under `misc/dataset-workbench/tests/` and can be run with `uv run --offline --no-sync pytest -q misc/dataset-workbench/tests`.

`revise-reconstructed-source --run <sealed source-reconstruction-runs/run> --reason <reason>` updates only an existing source marked `reconstructed` in both metadata and manifest. It requires explicit user acceptance, old/new source hashes, runtime evidence bound to chain/address/block, an unchanged finding ID mapping, and a new reference revision. The transaction archives the old source, updates source/index/snippet/evidence hashes and HTML atomically, and rolls back on validation failure. It never converts reconstructed provenance into original source or rewrites historical experiment inputs.

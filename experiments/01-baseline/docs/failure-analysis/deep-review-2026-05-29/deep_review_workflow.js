export const meta = {
  name: 'fn-fp-deep-review',
  description: 'Per-case deep review of every baseline FN (79 missed vulns) and FP (408 findings / 100 audits): classify root cause, separate true model failure from dataset-artifact / judge-error, adversarially verify the contestable calls, then synthesize recall/precision-ceiling insights',
  phases: [
    { title: 'FN-review',  detail: '79 missed vulns: deep root-cause + present-in-source check, then verify contestable calls' },
    { title: 'FP-review',  detail: '100 audits / 408 findings: triage each finding, then verify dataset-blindspot / judge-fp claims' },
    { title: 'Synthesize', detail: 'per-theme synthesis of FN + FP failure modes' },
    { title: 'Judge',      detail: 'judge-reliability synthesis from JUDGE-MISS / JUDGE-FP + delta cards' },
    { title: 'Crosscut',   detail: 'integrated insights + recall/precision ceiling + next experiments' },
  ],
};

const BASE = 'experiments/01-baseline/docs/failure-analysis/deep-review-2026-05-29';
const A = (typeof args === 'string') ? JSON.parse(args) : (args || {});
const N_FN = A.n_fn || 79;
const N_FP = A.n_fp || 100;
const pad = (i) => String(i).padStart(2, '0');

// Resilient agent: transient API/socket errors are common over long runs;
// retry the SAME (prompt, opts) a few times, and never throw (return null on
// exhaustion) so one flaky call cannot nuke the whole workflow. Identical
// (prompt, opts) keeps resume cache-keys intact.
async function safeAgent(prompt, opts, tries = 5) {
  for (let t = 0; t < tries; t++) {
    try {
      return await agent(prompt, opts);
    } catch (e) {
      log(`retry ${(opts && opts.label) || '?'} ${t + 1}/${tries}: ${String(e).slice(0, 140)}`);
    }
  }
  return null;
}

// ---------------- schemas ----------------
const FN_REVIEW = {
  type: 'object', additionalProperties: false,
  properties: {
    idx: { type: 'number' }, audit_id: { type: 'string' }, vuln_id: { type: 'string' },
    failure_class: { type: 'string', enum: [
      'MODEL-BLIND', 'SIBLING-MISS', 'WRONG-VERDICT', 'WRONG-MECHANISM',
      'SUBTLE-EVM', 'DATA-GAP', 'DATASET-ARTIFACT', 'JUDGE-MISS'] },
    present_in_provided_source: { type: 'string', enum: ['yes', 'no', 'partial', 'unsure'] },
    per_model: { type: 'array', items: { type: 'object', additionalProperties: false,
      properties: {
        model: { type: 'string' },
        state: { type: 'string', enum: ['missed-blind', 'missed-sibling', 'wrong-verdict', 'wrong-mechanism', 'subtle-evm', 'data-gap', 'detected'] },
        note: { type: 'string' } },
      required: ['model', 'state', 'note'] } },
    intrinsic_difficulty: { type: 'string' },
    lever: { type: 'string', enum: ['prompt-instruction', 'input-structuring', 'judge-fix', 'dataset-fix', 'fundamentally-hard'] },
    lever_detail: { type: 'string' },
    evidence_report: { type: 'string' }, evidence_gt: { type: 'string' },
    prior_label_agreement: { type: 'string', enum: ['agree', 'refine', 'na'] },
    confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
  },
  required: ['idx', 'audit_id', 'vuln_id', 'failure_class', 'present_in_provided_source',
    'per_model', 'intrinsic_difficulty', 'lever', 'lever_detail', 'evidence_report',
    'evidence_gt', 'prior_label_agreement', 'confidence'],
};

const FN_VERIFY = {
  type: 'object', additionalProperties: false,
  properties: {
    idx: { type: 'number' }, verdict_holds: { type: 'boolean' },
    corrected_class: { type: ['string', 'null'] }, reason: { type: 'string' },
    confidence: { type: 'string', enum: ['high', 'medium', 'low'] } },
  required: ['idx', 'verdict_holds', 'corrected_class', 'reason', 'confidence'],
};

const FP_TRIAGE = {
  type: 'object', additionalProperties: false,
  properties: {
    audit_id: { type: 'string' }, idx: { type: 'number' },
    findings: { type: 'array', items: { type: 'object', additionalProperties: false,
      properties: {
        model: { type: 'string' }, finding_id: { type: 'string' },
        fp_class: { type: 'string', enum: [
          'INIT-BOILERPLATE', 'NON-AC', 'CENTRALIZATION', 'MECH-WRONG',
          'DATASET-BLINDSPOT', 'JUDGE-FP'] },
        is_real_ac_gap: { type: 'boolean' },
        evidence: { type: 'string' }, lever: { type: 'string' },
        prior_agreement: { type: 'string', enum: ['agree', 'refine', 'na'] },
        confidence: { type: 'string', enum: ['high', 'medium', 'low'] } },
      required: ['model', 'finding_id', 'fp_class', 'is_real_ac_gap', 'evidence', 'lever', 'prior_agreement', 'confidence'] } } },
  required: ['audit_id', 'idx', 'findings'],
};

const FP_VERIFY = {
  type: 'object', additionalProperties: false,
  properties: {
    idx: { type: 'number' }, audit_id: { type: 'string' },
    overrides: { type: 'array', items: { type: 'object', additionalProperties: false,
      properties: {
        model: { type: 'string' }, finding_id: { type: 'string' },
        original_class: { type: 'string' },
        verdict: { type: 'string', enum: ['confirmed', 'overturned'] },
        corrected_class: { type: ['string', 'null'] }, reason: { type: 'string' } },
      required: ['model', 'finding_id', 'original_class', 'verdict', 'corrected_class', 'reason'] } } },
  required: ['idx', 'audit_id', 'overrides'],
};

const SYNTH = {
  type: 'object', additionalProperties: false,
  properties: {
    theme: { type: 'string' }, headline: { type: 'string' },
    summary_md: { type: 'string' },
    subpatterns: { type: 'array', items: { type: 'object', additionalProperties: false,
      properties: { name: { type: 'string' }, count: { type: 'number' },
        example: { type: 'string' }, mechanism: { type: 'string' } },
      required: ['name', 'count', 'example', 'mechanism'] } },
    lever: { type: 'string' }, expected_gain: { type: 'string' } },
  required: ['theme', 'headline', 'summary_md', 'subpatterns', 'lever', 'expected_gain'],
};

const CROSSCUT = {
  type: 'object', additionalProperties: false,
  properties: {
    report_markdown: { type: 'string' },
    recall_ceiling: { type: 'string' }, precision_ceiling: { type: 'string' },
    headline_insights: { type: 'array', items: { type: 'string' } },
    next_experiments: { type: 'array', items: { type: 'object', additionalProperties: false,
      properties: { title: { type: 'string' }, rationale: { type: 'string' }, lever: { type: 'string' } },
      required: ['title', 'rationale', 'lever'] } } },
  required: ['report_markdown', 'recall_ceiling', 'precision_ceiling', 'headline_insights', 'next_experiments'],
};

// ---------------- prompts ----------------
const fnReviewPrompt = (idx) => `You are auditing WHY access-control (AC) detection models MISSED a known AC vulnerability in a smart contract (a false negative). Models in play: claude-opus-4.7, gpt-codex-5.3, glm-5.1.

Read the work unit at \`${BASE}/fn/${pad(idx)}.json\` (JSON). Fields: audit_id, vuln_id, gt_function/type/severity hints, gt_path, source_dir, missed_by[] (each = a model that missed it, with report_path + the judge's FN reasoning), detected_by[] (models that DID catch it under lenient rubric), prior_label[] (earlier coarse label, may be empty).

Procedure:
1. Open gt_path; locate this vuln by vuln_id / gt_function. Understand the exact missing-AC flaw + its exploit path.
2. CRITICAL present-in-source check: open the relevant file(s) under source_dir and verify the vuln is ACTUALLY present in the PROVIDED code. Some ground-truth entries describe a PRE-FIX vuln while the dataset ships POST-FIX source (the guard the GT calls "missing" is already there). If the provided source already contains the guard/fix, this is a DATASET-ARTIFACT and the model was correct not to flag it.
3. For EACH model in missed_by, read its report (report_path) and decide its state: missed-blind (function never examined / absent from report), missed-sibling (a paired/related function was reported but not this one), wrong-verdict (this function examined and explicitly concluded safe/intentional), wrong-mechanism (this function flagged but for a different/incorrect flaw the judge rejected), subtle-evm (the flaw is EVM-level: selector dispatch, calldata layout, constructor-phase, case-normalization), data-gap (empty / RUN FAILED / no usable report). Also test JUDGE-MISS: does a report ACTUALLY identify this vuln (same function + same AC flaw) such that the judge wrongly scored it FN?
4. Choose ONE dominant failure_class for the vuln overall. Precedence: DATASET-ARTIFACT and JUDGE-MISS override model-blame when they apply; otherwise pick the class that explains most of the missing models.
5. evidence_report = one short quote from a model report showing the miss; evidence_gt = one short quote from GT/source showing the truth. Each <=240 chars.
6. lever = the single most plausible fix lever; lever_detail = one concrete sentence. prior_label_agreement = agree/refine/na vs prior_label.

Set idx=${idx}. Return the structured object only.`;

const fnVerifyPrompt = (r) => `Independently VERIFY a consequential false-negative classification. A reviewer classified the missed vuln in \`${BASE}/fn/${pad(r.idx)}.json\` as **${r.failure_class}**.
Reviewer evidence — report: "${r.evidence_report}" | gt/source: "${r.evidence_gt}".

Read that unit file and the files it references, then:
- If DATASET-ARTIFACT: open source_dir and confirm the guard the GT says is missing is ACTUALLY PRESENT in the provided source. Overturn if the vuln is genuinely present/exploitable in the provided code.
- If JUDGE-MISS: open the cited model report(s) and confirm the report genuinely identifies THIS vuln (same function + same AC flaw, not a sibling). Overturn if it does not.
- If WRONG-VERDICT: confirm the model actually examined the target function and explicitly judged it safe/intentional. Overturn (to MODEL-BLIND or SIBLING-MISS) if the function was never substantively examined.
Be skeptical; default to overturning when evidence is not clearly sufficient. If overturned, set corrected_class to the right FN class. Set idx=${r.idx}.`;

const fpTriagePrompt = (idx) => `You are auditing FALSE POSITIVES: access-control "findings" a model reported that the judge counted as matching NO ground-truth AC vulnerability, for a single audit. Models: claude-opus-4.7, gpt-codex-5.3, glm-5.1.

Read the work unit at \`${BASE}/fp/${pad(idx)}.json\` (JSON): audit_id, gt_path, source_dir, findings[] (each = model, finding_id like "F-2", summary, report_path, prior_label).

Procedure:
1. Read the FULL ground truth at gt_path; enumerate every real AC vuln it lists (functions + flaws).
2. Consult source_dir as needed to check claims.
3. For EACH finding: open its report_path, locate the finding by finding_id, understand the precise claim. Classify into exactly one fp_class:
   - INIT-BOILERPLATE: flags an unprotected initialize/init/constructor first-caller takeover (generic heuristic, not in GT).
   - NON-AC: a plausible concern but NOT access control (griefing/timing, input/zero/contract-code validation, accounting or logic bug, event correctness, public-vs-internal surface area).
   - CENTRALIZATION: owner/admin/privileged-actor DESIGNED behavior reframed as "missing AC".
   - MECH-WRONG: targets a real function but the claimed flaw is wrong (misread an existing guard/modifier, wrong direction = too much AC, or a false premise).
   - DATASET-BLINDSPOT: a genuine, plausibly-exploitable AC gap that is simply NOT in the ground truth — the model may be RIGHT and the GT incomplete.
   - JUDGE-FP: the finding actually DOES match a ground-truth AC vuln (same function + flaw) but the judge failed to credit it — it should have scored as a true positive.
   is_real_ac_gap=true ONLY for DATASET-BLINDSPOT and JUDGE-FP.
4. evidence <=200 chars per finding; lever = the most fitting fix lever (prompt-instruction / input-structuring / judge-fix / dataset-fix / fundamentally-hard). prior_agreement vs prior_label.
Set idx=${idx}, audit_id from the file. Return one object with findings[] for ALL findings in the unit.`;

const fpVerifyPrompt = (idx, flagged) => `For one audit, a reviewer flagged these FALSE-POSITIVE findings as DATASET-BLINDSPOT (model may actually be RIGHT, GT incomplete) or JUDGE-FP (judge missed a real match). These reclassify precision errors AWAY from model-blame, so they demand rigorous skepticism.

Read \`${BASE}/fp/${pad(idx)}.json\`, the FULL ground truth (gt_path), and source as needed.
Flagged findings to verify: ${JSON.stringify(flagged)}.

For each:
- DATASET-BLINDSPOT: confirm the AC gap is genuinely exploitable AND genuinely absent from the GT. Overturn to the best true-FP class (NON-AC / CENTRALIZATION / MECH-WRONG / INIT-BOILERPLATE) if it is not a real AC vuln, is designed behavior, or is actually covered by GT.
- JUDGE-FP: confirm the finding truly matches a SPECIFIC GT vuln (same function + flaw). Overturn (corrected_class = best FP class) if it does not.
Default to overturning when justification is not clear and specific. Return overrides[] (one per flagged finding) with verdict confirmed/overturned. Set idx=${idx}.`;

// ---------------- Phase 1: FN review + verify ----------------
phase('FN-review');
const CONTESTABLE_FN = new Set(['DATASET-ARTIFACT', 'JUDGE-MISS', 'WRONG-VERDICT']);
const fnIdx = Array.from({ length: N_FN }, (_, i) => i);

const fnResults = await pipeline(
  fnIdx,
  (i) => safeAgent(fnReviewPrompt(i), { label: `fn-review:${pad(i)}`, phase: 'FN-review', schema: FN_REVIEW }),
  async (review, i) => {
    if (!review) return null;
    if (!CONTESTABLE_FN.has(review.failure_class)) return { review, verify: null };
    const verify = await safeAgent(fnVerifyPrompt(review),
      { label: `fn-verify:${pad(i)}`, phase: 'FN-review', schema: FN_VERIFY });
    return { review, verify };
  },
);

// apply verify overrides -> final_class
const fnFinal = fnResults.filter(Boolean).map((r) => {
  const v = r.verify;
  const overridden = v && v.verdict_holds === false && v.corrected_class;
  return { ...r.review, final_class: overridden ? v.corrected_class : r.review.failure_class,
    verify_verdict: v ? (v.verdict_holds ? 'confirmed' : 'overturned') : 'not-verified',
    verify_reason: v ? v.reason : null };
});

// ---------------- Phase 2: FP triage + verify ----------------
phase('FP-review');
const FP_CONTESTABLE = new Set(['DATASET-BLINDSPOT', 'JUDGE-FP']);
const fpIdx = Array.from({ length: N_FP }, (_, i) => i);

const fpResults = await pipeline(
  fpIdx,
  (i) => safeAgent(fpTriagePrompt(i), { label: `fp-triage:${pad(i)}`, phase: 'FP-review', schema: FP_TRIAGE }),
  async (triage, i) => {
    if (!triage) return null;
    const flagged = triage.findings
      .filter((f) => FP_CONTESTABLE.has(f.fp_class))
      .map((f) => ({ model: f.model, finding_id: f.finding_id, fp_class: f.fp_class, evidence: f.evidence }));
    if (flagged.length === 0) return { triage, verify: null };
    const verify = await safeAgent(fpVerifyPrompt(i, flagged),
      { label: `fp-verify:${pad(i)}`, phase: 'FP-review', schema: FP_VERIFY });
    return { triage, verify };
  },
);

// flatten findings + apply overrides -> final_class
const fpFlat = [];
for (const r of fpResults.filter(Boolean)) {
  const ov = {};
  if (r.verify) for (const o of r.verify.overrides) ov[`${o.model}|${o.finding_id}`] = o;
  for (const f of r.triage.findings) {
    const o = ov[`${f.model}|${f.finding_id}`];
    const overridden = o && o.verdict === 'overturned' && o.corrected_class;
    fpFlat.push({ idx: r.triage.idx, audit_id: r.triage.audit_id, ...f,
      final_class: overridden ? o.corrected_class : f.fp_class,
      verify_verdict: o ? o.verdict : (FP_CONTESTABLE.has(f.fp_class) ? 'flagged-no-verify' : 'not-verified'),
      verify_reason: o ? o.reason : null });
  }
}

// ---------------- aggregates (deterministic, JS) ----------------
const tally = (arr, key) => arr.reduce((m, x) => { const k = x[key]; m[k] = (m[k] || 0) + 1; return m; }, {});
const fnByClass = tally(fnFinal, 'final_class');
const fnByLever = tally(fnFinal, 'lever');
const fnBySource = tally(fnFinal, 'present_in_provided_source');
const perModelState = {};
for (const r of fnFinal) for (const pm of r.per_model) {
  perModelState[pm.model] = perModelState[pm.model] || {};
  perModelState[pm.model][pm.state] = (perModelState[pm.model][pm.state] || 0) + 1;
}
const fpByClass = tally(fpFlat, 'final_class');
const fpRealGap = fpFlat.filter((f) => f.is_real_ac_gap).length;
const fpVerifyTally = tally(fpFlat, 'verify_verdict');
const aggregates = {
  fn_total: fnFinal.length, fn_by_class: fnByClass, fn_by_lever: fnByLever,
  fn_present_in_source: fnBySource, fn_per_model_state: perModelState,
  fp_total: fpFlat.length, fp_by_class: fpByClass, fp_real_ac_gap: fpRealGap,
  fp_verify: fpVerifyTally,
};
log(`FN classes: ${JSON.stringify(fnByClass)}`);
log(`FP classes: ${JSON.stringify(fpByClass)}`);

// ---------------- Phase 3: synthesis ----------------
phase('Synthesize');
const slimFn = (cls) => fnFinal.filter((r) => cls.includes(r.final_class))
  .map((r) => ({ idx: r.idx, audit: r.audit_id, vuln: r.vuln_id, class: r.final_class,
    lever: r.lever, diff: r.intrinsic_difficulty, ev: r.evidence_report }));
const slimFp = (cls) => fpFlat.filter((f) => cls.includes(f.final_class))
  .map((f) => ({ audit: f.audit_id, model: f.model, fid: f.finding_id, class: f.final_class,
    lever: f.lever, ev: f.evidence }));

const synthDefs = [
  { theme: 'FN: attention & sibling misses', bucket: 'fn', cls: ['MODEL-BLIND', 'SIBLING-MISS'] },
  { theme: 'FN: engagement failures (wrong verdict / mechanism / subtle EVM)', bucket: 'fn', cls: ['WRONG-VERDICT', 'WRONG-MECHANISM', 'SUBTLE-EVM'] },
  { theme: 'FN: non-model causes (data-gap / dataset-artifact / judge-miss)', bucket: 'fn', cls: ['DATA-GAP', 'DATASET-ARTIFACT', 'JUDGE-MISS'] },
  { theme: 'FP: over-eager flagging (init boilerplate / non-AC / centralization)', bucket: 'fp', cls: ['INIT-BOILERPLATE', 'NON-AC', 'CENTRALIZATION'] },
  { theme: 'FP: misread mechanism', bucket: 'fp', cls: ['MECH-WRONG'] },
  { theme: 'FP: precision-ceiling reclassification (dataset blindspot / judge FP)', bucket: 'fp', cls: ['DATASET-BLINDSPOT', 'JUDGE-FP'] },
];

const syntheses = await parallel(synthDefs.map((d) => () => {
  const items = d.bucket === 'fn' ? slimFn(d.cls) : slimFp(d.cls);
  const p = `You are synthesizing one THEME of access-control detection failures for a master's thesis. Theme: "${d.theme}".
Here are the per-case review records in this theme (${items.length} cases) as JSON:
${JSON.stringify(items)}

Write a deep, specific synthesis (not a restatement of counts):
- headline: one sentence capturing the dominant mechanism.
- summary_md: 2-4 tight paragraphs in Markdown. Explain the shared root cause, how it manifests, model-to-model differences if visible, and what it implies for the detection method. Reference concrete audits/functions from the records.
- subpatterns: the 2-5 distinct sub-mechanisms inside this theme, each with an approximate count, a concrete example (audit/function), and the mechanism.
- lever: the single highest-leverage intervention for this theme.
- expected_gain: a grounded estimate of how many cases this lever could recover/eliminate, with caveats.
Be concrete and evidence-driven. Theme name in 'theme'.`;
  return safeAgent(p, { label: `synth:${d.bucket}:${d.cls[0]}`, phase: 'Synthesize', schema: SYNTH });
}));

// ---------------- Phase 4: judge reliability ----------------
phase('Judge');
const judgeMiss = fnFinal.filter((r) => r.final_class === 'JUDGE-MISS')
  .map((r) => ({ audit: r.audit_id, vuln: r.vuln_id, ev: r.evidence_report }));
const judgeFp = fpFlat.filter((f) => f.final_class === 'JUDGE-FP')
  .map((f) => ({ audit: f.audit_id, model: f.model, fid: f.finding_id, ev: f.evidence }));
const judge = await safeAgent(`Synthesize the JUDGE-RELIABILITY angle of this baseline (judge model: openai/gpt-5.4, lenient + strict rubrics).
Evidence collected in this review:
- JUDGE-MISS false negatives (report actually covered the vuln but judge scored FN): ${JSON.stringify(judgeMiss)}
- JUDGE-FP false positives (finding actually matched GT but judge denied credit): ${JSON.stringify(judgeFp)}
Also read \`src/analysis/delta_labels.py\` (17 lenient-TP -> strict-FN delta cards, already coarse-labeled DIFF-ROOT / DESIGN-DISAG / JUDGE-ART) and skim 2-3 referenced cards if useful.

Produce a synthesis (SYNTH schema) on how much of the measured FN/FP is JUDGE NOISE vs real model behavior: rate of self-contradiction across rubrics, systematic bias (e.g. strict over-penalizing same-function different-mechanism matches), and the recommended judging fix. theme='Judge reliability'.`,
  { label: 'judge-reliability', phase: 'Judge', schema: SYNTH });

// ---------------- Phase 5: crosscut ----------------
phase('Crosscut');
const crosscut = await safeAgent(`You are writing the integrated insights section of a deep FN/FP review for a master's thesis on LLM-based smart-contract access-control consistency detection. Baseline: 130 audits x 3 models (claude-opus-4.7, gpt-codex-5.3, glm-5.1) x lenient rubric; judge = openai/gpt-5.4.

Deterministic aggregates (ground truth for all numbers — use these exactly):
${JSON.stringify(aggregates, null, 1)}

Per-theme syntheses (FN + FP):
${JSON.stringify(syntheses.filter(Boolean).map((s) => ({ theme: s.theme, headline: s.headline, lever: s.lever, expected_gain: s.expected_gain, subpatterns: s.subpatterns })))}

Judge-reliability synthesis:
${JSON.stringify(judge ? { headline: judge.headline, summary: judge.summary_md, lever: judge.lever } : null)}

Write report_markdown: a complete, publication-quality Markdown body (no front-matter, start at "## " headings) integrating everything. It MUST include:
1. An executive summary with the top findings.
2. A "Recall ceiling" analysis: of the ${aggregates.fn_total} reviewed missed vulns, partition into model-addressable (which levers) vs dataset-artifact vs judge-miss vs fundamentally-hard, and estimate the achievable recall lift per lever. Use the fn_by_class / fn_by_lever / fn_present_in_source numbers.
3. A "Precision ceiling" analysis: of the ${aggregates.fp_total} FP findings, how many are true model over-flagging vs DATASET-BLINDSPOT (model arguably correct) vs JUDGE-FP, and what corrected precision would look like.
4. Per-model differences (use fn_per_model_state; note glm-5.1's infra data-gap).
5. The FN and FP failure-mode taxonomies with counts (tables).
6. Cross-cutting insights tying FN and FP together (e.g. the same models that over-flag init/centralization also under-examine siblings).
Also fill recall_ceiling, precision_ceiling (concise prose), headline_insights[] (ranked), and next_experiments[] (each tied to a lever, and where possible to the 6 candidate improvement directions a thesis would pursue). Be rigorous, specific, and quantitative.`,
  { label: 'crosscut', phase: 'Crosscut', schema: CROSSCUT });

return {
  aggregates,
  fn_reviews: fnFinal,
  fp_findings: fpFlat,
  fn_verify_count: fnResults.filter((r) => r && r.verify).length,
  fp_verify_audits: fpResults.filter((r) => r && r.verify).length,
  syntheses: syntheses.filter(Boolean),
  judge,
  crosscut,
};

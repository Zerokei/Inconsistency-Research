export const meta = {
  name: 'translate-deep-review',
  description: 'Translate the 34 chunks of the FN/FP deep-review report into Simplified Chinese in parallel, preserving all code identifiers, IDs, numbers, taxonomy labels, and Markdown/table structure',
  phases: [{ title: 'Translate', detail: 'one agent per report chunk' }],
};

const BASE = 'experiments/01-baseline/docs/failure-analysis/deep-review-2026-05-29/zh_chunks';
const N = (typeof args === 'string' ? JSON.parse(args) : (args || {})).n || 34;
const pad = (i) => String(i).padStart(3, '0');

async function safeAgent(prompt, opts, tries = 5) {
  for (let t = 0; t < tries; t++) {
    try { return await agent(prompt, opts); }
    catch (e) { log(`retry ${(opts && opts.label) || '?'} ${t + 1}/${tries}: ${String(e).slice(0, 120)}`); }
  }
  return null;
}

const prompt = (i) => `Translate a Markdown fragment of a smart-contract security research report into **Simplified Chinese**.

Read the fragment at \`${BASE}/${pad(i)}.md\` and output its faithful Chinese translation.

ABSOLUTE RULES:
- Translate ONLY natural-language prose. Keep the EXACT Markdown structure: same headings (#/##/###/####), same tables (identical number of columns and rows, keep the \`|---|\` separator rows), same bold/italic/lists, same code fences.
- DO NOT translate or alter, keep verbatim: code identifiers and function names (e.g. \`addStrategy\`, \`unlockUnits\`, \`onlyManager\`); audit / project IDs (e.g. \`Code4rena/2021-04-vader\`, \`bsc@0x...\`); file paths and line numbers (e.g. \`Pools.sol:789-792\`, L9453); ALL numbers, percentages and fractions (79, 408, 63/79, 38.38%); model names (claude-opus-4.7, gpt-codex-5.3, glm-5.1); backtick field names (\`fn_by_class\`, \`fp_verify\`); UPPERCASE taxonomy class labels (MODEL-BLIND, SIBLING-MISS, WRONG-VERDICT, WRONG-MECHANISM, SUBTLE-EVM, DATA-GAP, DATASET-ARTIFACT, JUDGE-MISS, NON-AC, INIT-BOILERPLATE, MECH-WRONG, DATASET-BLINDSPOT, CENTRALIZATION, JUDGE-FP, DIFF-ROOT, DESIGN-DISAG, JUDGE-ART); lever names (prompt-instruction, input-structuring, judge-fix, dataset-fix, fundamentally-hard); any JSON inside code fences (leave the JSON block byte-for-byte unchanged).
- If a span is already in Chinese, keep it as-is.
- Keep inline English technical terms where there is no clean Chinese equivalent, but render the surrounding sentence in natural, fluent Chinese (the audience is a Chinese master's-thesis reader; aim for precise academic Chinese, not literal word-for-word).
- Preserve leading/trailing blank lines.

Output ONLY the translated Markdown fragment — no preamble, no code fence around the whole thing, no commentary.`;

phase('Translate');
const idx = Array.from({ length: N }, (_, i) => i);
const out = await parallel(idx.map((i) => () =>
  safeAgent(prompt(i), { label: `tr:${pad(i)}`, phase: 'Translate' }).then((t) => ({ i, t }))));

const translations = {};
for (const r of out) if (r && r.t != null) translations[r.i] = r.t;
const missing = idx.filter((i) => !(i in translations));
log(`translated ${Object.keys(translations).length}/${N}; missing: ${JSON.stringify(missing)}`);

return { translations, missing, n: N };

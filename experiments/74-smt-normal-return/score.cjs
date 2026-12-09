'use strict';

const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const { gunzipSync } = require('node:zlib');
const { ROOT, sha } = require('../73-smt-path-feasibility/ast.cjs');
const { bound, frozenInputs } = require('./sources.cjs');
const manifest = require('./manifest.json');
const parent = path.join(__dirname, '../73-smt-path-feasibility');
const readGz = (bytes) => JSON.parse(gunzipSync(bytes));
const tally = (items) => items.reduce((out, key) => { out[key] = (out[key] || 0) + 1; return out; }, {});
const byStatus = (paths) => tally(paths.map((r) => r.status));
const labels = { infeasible: '已排除', unknown: '未知', conditional: '条件相容', locally_consistent: '前缀相容' };
const json = (x) => JSON.stringify(x, null, 2) + '\n';

function score(dir) {
  const pinned = manifest.evaluation_only, { scope, rows } = frozenInputs();
  const raw = fs.readFileSync(path.join(dir, 'results.json.gz')), result = readGz(raw);
  assert.equal(result.registry_version, manifest.registry_version);
  for (const [name, digest] of Object.entries(result.code_sha256)) bound(path.join(__dirname, name), digest);
  const base = new Map(readGz(bound(path.join(parent, 'run-3/results.json.gz'), pinned.base_results_sha256)).paths.map((r) => [r.id, r]));
  const update = JSON.parse(bound(path.join(parent, 'centrifuge-imports/results.json'), pinned.supplement_results_sha256));
  for (const r of update.paths) { assert.ok(base.has(r.id)); base.set(r.id, r); }
  const oracle = JSON.parse(bound(path.join(parent, 'oracle.json'), pinned.oracle_sha256));
  const groups = { known_infeasible: oracle.known_infeasible.map((r) => r.id),
    compatible_siblings: oracle.compatible_siblings.map((r) => r.id), registered_branches: Object.values(oracle.registered_branches).flat() };
  assert.deepEqual(Object.values(groups).map((ids) => ids.length), pinned.cohorts);
  assert.equal(new Set(Object.values(groups).flat()).size, Object.values(groups).flat().length);
  const actualIds = result.paths.map((r) => r.id).sort();
  assert.deepEqual(actualIds, rows.map((r) => r.id).sort());
  assert.deepEqual(actualIds, [...base.keys()].sort());
  assert.deepEqual(result.projects.map((p) => p.project), scope.projects);
  const sourceRows = new Map(rows.map((r) => [r.id, r])), sourceBytes = new Map();
  function reference(at, literal) {
    const unit = scope.units.find((u) => u.sha === at.sha);
    assert.ok(unit);
    if (!sourceBytes.has(at.sha)) sourceBytes.set(at.sha, bound(path.join(ROOT, unit.paths[0]), at.sha));
    const raw = sourceBytes.get(at.sha);
    assert.ok(at.byte >= 0 && at.length > 0 && at.byte + at.length <= raw.length);
    assert.equal(raw.subarray(0, at.byte).toString().split('\n').length, at.line);
    if (literal !== undefined) assert.equal(raw.subarray(at.byte, at.byte + at.length).toString(), literal);
  }
  const matrix = [], sources = [];
  for (const r of result.paths) {
    const source = sourceRows.get(r.id), before = base.get(r.id);
    assert.equal(r.entry, source.entry.candidate_key);
    assert.equal(r.project, source.entry.project);
    assert.equal(r.depth, source.witness.call_path.length);
    assert.equal(r.base?.status || 'unknown', before.status);
    assert.equal(r.base?.reason || r.reason, before.reason);
    if (r.base) assert.equal(r.base.formula_sha256, before.harness_sha256);
    for (const g of r.guards || []) reference(g.at, g.expression);
    for (const e of r.events || []) reference(e.at, ['condition', 'abstract_condition'].includes(e.kind) ? e.expression : undefined);
    for (const f of r.frames || []) for (const m of f.modifiers) { reference(m.invocation); reference(m.definition); }
    if (r.complete) assert.ok(r.frames.length === r.depth && r.frames.every((f) => f.return_checked) && !r.gap);
    if (r.status === 'infeasible') assert.ok((r.base.queries && r.base.reason === 'explicit_assertion_proof') ||
      (r.enhanced_queries && r.verdict === 'explicit_assertion_proof'));
    if (r.status === 'conditional') assert.ok(r.complete && r.enhanced_queries && r.verdict === 'compatible_necessary_conditions');
    const group = Object.keys(groups).find((g) => groups[g].includes(r.id));
    matrix.push({ id: r.id, project: r.project, before: before.status, after: r.status, reason: r.reason,
      complete: r.complete, oracle: group || null });
    if (update.paths.some((s) => s.id === r.id)) {
      sources.push({ signature: r.signature, before: before.status, after: r.status, guards: (r.guards || []).map((g) => [g.expression, g.at.line]),
        helper: (r.events || []).filter((e) => e.kind === 'resolved_helper').map((e) => [e.expression, e.at.line]),
        condition: (r.events || []).filter((e) => e.kind === 'condition').map((e) => [e.expression, e.at.line]),
        assembly_abort: (r.events || []).filter((e) => e.kind === 'assembly_abort').map((e) => e.at.line),
        decode: (r.events || []).filter((e) => e.kind === 'abi_minimum_bytes').map((e) => [Number(e.expression), e.at.line]) });
    }
  }
  const projects = result.projects.map((p) => {
    const members = result.paths.filter((r) => r.project === p.project);
    assert.equal(p.paths, members.length);
    assert.equal(p.entries, new Set(members.map((r) => r.entry)).size);
    for (const k of ['frontend_ms', 'analysis_ms', 'z3_ms', 'total_ms']) assert.ok(p[k] >= 0);
    return { ...p, ...byStatus(members) };
  });
  const cohorts = Object.fromEntries(Object.entries(groups).map(([name, ids]) => {
    const members = result.paths.filter((r) => ids.includes(r.id));
    assert.equal(members.length, ids.length);
    return [name, byStatus(members)];
  }));
  const after = byStatus(result.paths), old = byStatus([...base.values()]);
  const semantic = result.paths.map(({ z3_ms, ...r }) => r);
  const summary = { registry_version: result.registry_version, result_sha256: sha(raw), semantic_sha256: sha(JSON.stringify(semantic)),
    paths: result.paths.length, projects: projects.length, active_projects: projects.filter((p) => p.paths).length,
    retained_entries: new Set(result.paths.filter((r) => r.status !== 'infeasible').map((r) => r.entry)).size,
    before: old, after, cohorts, root_checked: result.paths.filter((r) => r.complete).length,
    root_checked_status: byStatus(result.paths.filter((r) => r.complete)),
    new_exclusions: matrix.filter((r) => r.before !== 'infeasible' && r.after === 'infeasible').length,
    transitions: tally(matrix.map((r) => r.before + ' -> ' + r.after)),
    unknown_reasons: tally(result.paths.filter((r) => r.status === 'unknown').map((r) => r.reason)),
    wall_ms: result.wall_ms, projects_with_paths: projects.filter((p) => p.paths).map((p) => [p.project, p.total_ms]), centrifuge: sources };
  const lines = ['# 逐路径前后对照', '', '身份取自实验 71 v4 的冻结路径。完整哈希和源码位置在同目录结果包中。', '',
    '| 路径 SHA-256 前缀 | 项目 | 实验 73 前缀 | 实验 74 | 返回条件已组合至入口 | 理由 |',
    '|---|---|---|---|---|---|', ...matrix.map((r) => '| ' + [r.id.slice(0, 12), r.project, labels[r.before], labels[r.after],
      r.complete ? '是' : '否', r.reason].join(' | ') + ' |'), ''];
  assert.equal(new Set(matrix.map((r) => r.id.slice(0, 12))).size, matrix.length);
  const times = ['# 94 个项目的耗时', '', '单位为秒。无冻结候选的项目跳过编译和求解。分析时间含两次检查及其中的 Z3 时间。', '',
    '| 项目 | 入口 | 路径 | 排除 | 条件相容 | 未知 | 编译 | 分析 | 其中 Z3 | 项目合计 |', '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
    ...projects.map((p) => '| ' + [p.project, p.entries, p.paths, p.infeasible || 0, p.conditional || 0, p.unknown || 0,
      ...['frontend_ms','analysis_ms','z3_ms','total_ms'].map((k) => (p[k]/1000).toFixed(3))].join(' | ') + ' |'), ''];
  return { 'evaluation.json': json(summary), 'matrix.md': lines.join('\n'), 'project-times.md': times.join('\n') };
}
if (require.main === module) {
  const dir = process.argv[2] ? path.resolve(process.argv[2]) : path.join(__dirname, 'run-1');
  const mode = process.argv[3];
  if ((mode === '--compare' && process.argv.length !== 5) ||
      (mode !== '--compare' && (process.argv.length > 4 || (mode && mode !== '--write'))))
    throw Error('Usage: node score.cjs [DIRECTORY [--write | --compare OTHER_DIRECTORY]]');
  const files = score(dir), s = JSON.parse(files['evaluation.json']);
  if (mode === '--compare') {
    const other = JSON.parse(score(path.resolve(process.argv[4]))['evaluation.json']);
    assert.equal(other.semantic_sha256, s.semantic_sha256);
    console.log(JSON.stringify({ first_ms: s.wall_ms, repeat_ms: other.wall_ms, repeat_sha256: other.result_sha256 }));
  } else {
    for (const [name, data] of Object.entries(files)) {
      if (mode === '--write') fs.writeFileSync(path.join(dir, name), data, { flag: 'wx' });
      else assert.equal(fs.readFileSync(path.join(dir, name), 'utf8'), data);
    }
  }
  console.log(JSON.stringify({ paths: s.paths, after: s.after, cohorts: s.cohorts, semantic_sha256: s.semantic_sha256 }));
}
module.exports = { score };

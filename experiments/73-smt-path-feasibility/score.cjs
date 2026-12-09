'use strict';

const fs = require('node:fs'),
  path = require('node:path'),
  zlib = require('node:zlib'),
  assert = require('node:assert/strict');
const { sha } = require('./ast.cjs');
const { harness } = require('./check.cjs');
const { inputs } = require('./run.cjs');
const manifest = require('./manifest.json');
const dirname = __dirname;
const labels = { infeasible: '证明不可达', locally_consistent: '局部相容', unknown: '未知' };
function counts(rows) {
  const c = { infeasible: 0, locally_consistent: 0, unknown: 0 };
  for (const r of rows) {
    assert.ok(Object.hasOwn(c, r.status));
    c[r.status]++;
  }
  return c;
}
function freq(values) {
  const m = {};
  for (const v of values) m[v] = (m[v] || 0) + 1;
  return m;
}
const json = (value) => JSON.stringify(value, null, 2) + '\n';
function evaluate(directory, compare) {
  const { rows, scope } = inputs();
  const source = new Map(rows.map((r) => [r.id, r]));
  const raw = fs.readFileSync(path.join(directory, 'results.json.gz'));
  const results = JSON.parse(zlib.gunzipSync(raw));
  const oracleBytes = fs.readFileSync(path.join(dirname, manifest.evaluation.oracle));
  assert.equal(sha(oracleBytes), manifest.evaluation.sha256);
  assert.equal(results.manifest_sha256, sha(fs.readFileSync(path.join(dirname, 'manifest.json'))));
  const oracle = JSON.parse(oracleBytes);
  const groups = {
    known_infeasible: oracle.known_infeasible.map((x) => x.id),
    compatible_siblings: oracle.compatible_siblings.map((x) => x.id),
    registered_branches: Object.values(oracle.registered_branches).flat(),
  };
  const ids = Object.values(groups).flat();
  assert.equal(new Set(ids).size, ids.length);
  assert.deepEqual(
    Object.values(groups).map((a) => a.length),
    [
      manifest.evaluation.known_infeasible,
      manifest.evaluation.conditionally_compatible_siblings,
      manifest.evaluation.prior_registered_business_branches,
    ]
  );
  const ground = new Map(Object.entries(groups).flatMap(([name, list]) => list.map((id) => [id, name])));
  for (const record of [...oracle.known_infeasible, ...oracle.compatible_siblings]) {
    const r = source.get(record.id);
    assert.equal(record.project, r.entry.project);
    assert.deepEqual(
      record.lines,
      r.witness.call_path.map((f) => f.line)
    );
  }
  assert.deepEqual(results.paths.map((r) => r.id).sort(), [...source.keys()].sort());
  assert.deepEqual(
    results.projects.map((p) => p.project),
    scope.projects
  );
  for (const r of results.paths) {
    const parent = source.get(r.id);
    assert.equal(r.entry, parent.entry.candidate_key);
    assert.equal(r.project, parent.entry.project);
    if (r.slice) {
      assert.equal(r.harness_sha256, sha(harness(r.slice)));
      assert.deepEqual(
        r.slice.frames.map((f) => [f.sha, f.line]),
        parent.witness.call_path.map((f) => [f.source_sha256, f.line])
      );
    }
    if (r.status === 'infeasible')
      assert.ok(
        r.queries > 0 && r.reason === 'explicit_assertion_proof' && r.local_model === 'inconsistent'
      );
    if (r.status === 'locally_consistent')
      assert.ok(r.queries > 0 && r.slice.terms.length > 0 && r.local_model === 'consistent');
    if (!r.slice) assert.ok(r.status === 'unknown' && r.queries === 0);
  }
  const projects = results.projects.map((p) => {
    const members = results.paths.filter((r) => r.project === p.project);
    assert.equal(p.paths, members.length);
    assert.equal(p.entries, new Set(members.map((r) => r.entry)).size);
    for (const k of ['frontend_ms', 'extract_ms', 'check_ms', 'z3_ms', 'total_ms']) assert.ok(p[k] >= 0);
    assert.ok(p.total_ms + 0.02 >= p.frontend_ms + p.check_ms + p.extract_ms);
    assert.ok(p.check_ms + 0.02 >= p.z3_ms);
    const surviving = new Set(members.filter((r) => r.status !== 'infeasible').map((r) => r.entry));
    return { ...p, ...counts(members), surviving_entries: surviving.size };
  });
  const groupScores = Object.fromEntries(
    Object.entries(groups).map(([g, list]) => {
      const selected = results.paths.filter((r) => list.includes(r.id));
      assert.equal(selected.length, list.length);
      return [
        g,
        {
          total: list.length,
          ...counts(selected),
          by_project: Object.fromEntries(
            [...new Set(selected.map((r) => r.project))].map((p) => [
              p,
              counts(selected.filter((r) => r.project === p)),
            ])
          ),
        },
      ];
    })
  );
  const artifacts = {
    scope_sha256: manifest.scope_sha256,
    paths_sha256: manifest.paths_sha256,
    oracle_sha256: manifest.evaluation.sha256,
    results_sha256: sha(raw),
    runner: results.code_sha256,
  };
  const summary = {
    experiment: manifest.experiment,
    registry_version: manifest.registry_version,
    artifacts,
    total_paths: results.paths.length,
    ...counts(results.paths),
    projects: projects.length,
    projects_with_candidates: projects.filter((p) => p.paths).length,
    entries: projects.reduce((n, p) => n + p.entries, 0),
    surviving_entries: projects.reduce((n, p) => n + p.surviving_entries, 0),
    submitted_paths: results.paths.filter((r) => r.queries > 0).length,
    solver_queries: results.paths.reduce((n, r) => n + r.queries, 0),
    empty_projection_sat: results.paths.filter((r) => r.reason === 'no_represented_guard').length,
    unknown_reasons: freq(results.paths.filter((r) => r.status === 'unknown').map((r) => r.reason)),
    controls: groupScores,
    unlabelled: counts(results.paths.filter((r) => !ground.has(r.id))),
    unexpected_prunes: results.paths
      .filter((r) => r.status === 'infeasible' && ground.get(r.id) !== 'known_infeasible')
      .map((r) => r.id),
    startup_ms: results.startup_ms,
    wall_ms: results.wall_ms,
    active_projects_ms: projects.reduce((n, p) => n + p.total_ms, 0),
    project_results: projects,
  };
  const byName = {
    known_infeasible: '已知不可达',
    compatible_siblings: '相容兄弟分支',
    registered_branches: '登记业务分支',
  };
  const table = [
    '# 92 条冻结路径逐项对照',
    '',
    '位置沿用实验 71 冻结源码行号。局部相容表示必要条件在抽象中相容，部署和完整执行仍待确认。源码哈希、各帧、约束与实参绑定保存在同目录的 results.json.gz 中。',
    '',
    '| 项目 | 入口 | 调用点行号（按帧顺序） | SMT 筛选 | 事后对照 | 原因 | 路径 ID 前缀 |',
    '|---|---|---|---|---|---|---|',
  ];
  for (const r of results.paths) {
    const chain = source
      .get(r.id)
      .witness.call_path.map((f) => f.line)
      .join(' → ');
    table.push(
      '| ' +
        [
          r.project,
          '`' + r.signature + '`',
          chain,
          labels[r.status],
          byName[ground.get(r.id)] || '未标注',
          r.reason,
          '`' + r.id.slice(0, 16) + '`',
        ].join(' | ') +
        ' |'
    );
  }
  const times = [
    '# 94 个项目的实测用时',
    '',
    '单并发。前端包含合格源码的读取、版本选择及按需载入编译器。检查列包括局部 Solidity 的编译、SMTChecker 和 Z3，Z3 子进程用时是该列的子集。零候选项目未调度。时间单位为秒。',
    '',
    '| 项目 | 入口 | 路径 | 不可达 | 局部相容 | 未知 | 前端 | 条件提取 | 检查 | 其中 Z3 | 项目总计 |',
    '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
  ];
  for (const p of projects)
    times.push(
      '| ' +
        [
          p.project,
          p.entries,
          p.paths,
          p.infeasible,
          p.locally_consistent,
          p.unknown,
          ...['frontend_ms', 'extract_ms', 'check_ms', 'z3_ms', 'total_ms'].map((k) =>
            (p[k] / 1000).toFixed(3)
          ),
        ].join(' | ') +
        ' |'
    );
  const files = {
    'evaluation.json': json(summary),
    'matrix.md': table.join('\n') + '\n',
    'project-times.md': times.join('\n') + '\n',
  };
  for (const [name, bytes] of Object.entries(files)) {
    const target = path.join(directory, name);
    if (compare) assert.equal(fs.readFileSync(target, 'utf8'), bytes, 'Different ' + name);
    else fs.writeFileSync(target, bytes, { flag: 'wx' });
  }
  return summary;
}
if (require.main === module) {
  const [dir, flag] = process.argv.slice(2);
  if (!dir || (flag && flag !== '--check')) {
    console.error('Usage: node score.cjs RUN_DIRECTORY [--check]');
    process.exit(2);
  }
  const s = evaluate(path.resolve(dir), flag === '--check');
  console.log(
    JSON.stringify({
      paths: s.total_paths,
      infeasible: s.infeasible,
      locally_consistent: s.locally_consistent,
      unknown: s.unknown,
      submitted: s.submitted_paths,
      controls: Object.fromEntries(
        Object.entries(s.controls).map(([k, x]) => [k, [x.infeasible, x.locally_consistent, x.unknown]])
      ),
      unexpected_prunes: s.unexpected_prunes,
      unknown_reasons: s.unknown_reasons,
      wall_ms: s.wall_ms,
    })
  );
}
module.exports = { evaluate };

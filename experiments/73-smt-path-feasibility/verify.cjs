'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const { execFileSync } = require('node:child_process');
const { ROOT, sha } = require('./ast.cjs');
const { inputs } = require('./run.cjs');
const { evaluate } = require('./score.cjs');

const files = ['ast.cjs', 'slice.cjs', 'check.cjs', 'run.cjs'];
const finalDir = path.join(__dirname, 'run-3');
const read = (dir) => JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(dir, 'results.json.gz'))));

function semantics(row) {
  const { extract_ms, check_ms, z3_ms, ...record } = row;
  return record;
}

function verify(replayDir) {
  const { scope } = inputs();
  let sourcePaths = 0;
  for (const unit of scope.units) {
    for (const file of unit.paths) {
      assert.equal(sha(fs.readFileSync(path.join(ROOT, file))), unit.sha, file);
      sourcePaths++;
    }
  }
  for (const run of ['run-1', 'run-2', 'run-3']) {
    const dir = path.join(__dirname, run);
    const recorded = evaluate(dir, true);
    for (const file of files) {
      const code =
        dir === finalDir
          ? fs.readFileSync(path.join(__dirname, file))
          : execFileSync('tar', ['-xOzf', path.join(dir, 'implementation.tar.gz'), file]);
      assert.equal(sha(code), recorded.artifacts.runner[file], run + '/' + file);
    }
  }
  const baseline = read(finalDir);
  const digest = sha(JSON.stringify(baseline.paths.map(semantics)));
  console.log(
    scope.units.length + ' source units, ' + sourcePaths + ' source paths and three saved runs verified'
  );
  console.log('Final semantic SHA-256 ' + digest);
  if (!replayDir) return;
  const replay = read(replayDir);
  for (const field of [
    'manifest_sha256',
    'code_sha256',
    'registry_version',
    'policy',
    'solver_version',
    'backend_version',
  ])
    assert.deepEqual(replay[field], baseline[field], field);
  assert.deepEqual(
    replay.projects.map((p) => p.project),
    scope.projects
  );
  assert.deepEqual(replay.paths.map(semantics), baseline.paths.map(semantics));
  console.log(
    'Independent replay: all ' +
      replay.paths.length +
      ' records match, wall ' +
      (replay.wall_ms / 1000).toFixed(3) +
      ' s'
  );
}

if (process.argv.length > 3) throw Error('Usage: node verify.cjs [REPLAY_DIRECTORY]');
verify(process.argv[2] ? path.resolve(process.argv[2]) : null);

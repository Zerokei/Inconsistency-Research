'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {compiler, sha} = require('../73-smt-path-feasibility/ast.cjs');
const {root, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const manifest = require('./manifest.json');

function compileProject(target) {
  const directory = path.join(root, 'datasets/test_cases', target.case_id);
  const registered = fs.readFileSync(path.join(directory, target.source));
  assert.equal(sha(registered), target.source_sha256, target.source);
  const archive = fs.readFileSync(path.join(directory, target.archive));
  assert.equal(sha(archive), target.archive_sha256, target.archive);
  const saved = JSON.parse(archive);
  // Sourcify wraps its original Standard JSON input. Only pass compiler inputs to solc.
  const {language, sources, settings} = saved.stdJsonInput ?? saved;
  assert.equal(language, 'Solidity');
  assert(registered.equals(Buffer.from(sources[target.source_unit].content)), target.source_unit);
  const solc = compiler(manifest.compiler.split('+')[0]);
  assert.equal(solc.version().split('.Emscripten')[0], manifest.compiler);
  const input = {language, sources, settings: {...settings, outputSelection: {'*': {'': ['ast']}}}};
  const output = JSON.parse(solc.compile(JSON.stringify(input)));
  const errors = (output.errors || []).filter(error => error.severity === 'error');
  if (errors.length) throw Error(errors.map(error => error.formattedMessage).join('\n'));
  assert.deepEqual(Object.keys(output.sources).sort(), Object.keys(sources).sort());

  // Declaration IDs share one compilation, but src offsets are local to each file.
  const units = Object.entries(output.sources).map(([name, {ast}]) => {
    assert.equal(ast.nodeType, 'SourceUnit', name);
    const raw = Buffer.from(sources[name].content);
    return sourceUnit({
      project: target.case_id, cases: [target.case_id], revisions: [], sha: sha(raw),
      businessTargets: name === target.source_unit ? [target.contract] : [],
      added: name !== target.source_unit, dependency_only: [],
    }, raw, ast, 'typed');
  });
  return {sources: output.sources, units};
}

if (require.main === module) {
  const target = manifest.targets.find(t => t.contract === process.argv[2]);
  if (process.argv.length !== 3 || !target) {
    process.stderr.write('Usage: node compile.cjs GymVaultsBank|TokenERC20\n');
    process.exitCode = 1;
  } else {
    const {sources} = compileProject(target);
    process.stdout.write(JSON.stringify({sources}) + '\n');
  }
}

module.exports = {compileProject};

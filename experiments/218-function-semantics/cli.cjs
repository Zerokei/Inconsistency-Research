'use strict';

const fs = require('node:fs');
const { compiler, selectVersion, sha } = require('../73-smt-path-feasibility/ast.cjs');
const { compile, sourceUnit } = require('../75-authority-slot-writes/source.cjs');
const { extract } = require('./engine.cjs');

function analyze({ source, compiler_version, target, bounds }) {
  const raw = Buffer.from(source, 'utf8');
  const version = compiler_version || selectVersion(source);
  if (!version) throw Error('No compatible local solc; specify --compiler for a source without a pragma');
  const solc = version === '0.8.1'
    ? require('../17-generic-expansion-validation/environment/solcjs-exact/0.8.1')
    : compiler(version);
  const build = solc.version();
  const tree = compile(version, source);
  if (!tree) throw Error(`solc ${build} could not compile this self-contained source`);
  const unit = sourceUnit({ sha: sha(raw) }, raw, tree, 'typed');
  return { compiler: build, ir: extract([unit], { ...target, source_sha256: unit.sha }, bounds) };
}

try {
  const request = JSON.parse(fs.readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(analyze(request)) + '\n');
} catch (error) {
  process.stderr.write(error.message + '\n');
  process.exitCode = 1;
}

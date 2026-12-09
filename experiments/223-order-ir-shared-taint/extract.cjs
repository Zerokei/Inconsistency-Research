'use strict';
// Read-only replay of source identities enumerated in the frozen experiment.
const fs = require('node:fs');
const path = require('node:path');
const {compiler, selectVersion, sha} = require('../73-smt-path-feasibility/ast.cjs');
const {compile, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {index, signature} = require('../218-function-semantics/model.cjs');
const {extract} = require('../218-function-semantics/engine.cjs');
const cohort = require('./order-cohort.json');
const [, , hash, directory] = process.argv;
const entries = cohort.filter(entry => entry.sha256 === hash);
if (!entries.length) throw Error('Unknown archived source');
const raw = fs.readFileSync(path.resolve(__dirname, '../..', entries[0].source));
if (sha(raw) !== hash) throw Error('Changed archived source');
const source = raw.toString('utf8');
const version = selectVersion(source) || (/pragma\s+solidity\s+0\.8\.1\s*;/.test(source) ? '0.8.1' : null);
const tree = version && compile(version, source);
const unit = tree && sourceUnit({sha: hash}, raw, tree, 'typed');
const model = unit && index([unit]);
const bounds = require('../220-direct-debit/manifest.json').bounds;
for (const row of entries) {
  let result;
  if (!unit) result = {state: 'compile_unavailable', version};
  else {
    const host = model.contracts.find(c => c.name === row.host);
    const node = host?.nodes.find(n => n.nodeType === 'FunctionDefinition' &&
      n.name === row.function && unit.lineAt(n) === row.line && n.body);
    if (!node) throw Error('Archived declaration mismatch ' + row.host + '.' + row.function);
    const ir = extract([unit], {contract: row.host, function: row.function, signature: signature(node),
      declaring_contract: row.host, source_sha256: hash}, bounds);
    const solc = version === '0.8.1' ? require('../17-generic-expansion-validation/environment/solcjs-exact/0.8.1') : compiler(version);
    result = {state: 'compiled', compiler: solc.version(), ir};
  }
  fs.writeFileSync(path.join(directory, hash + '-' + row.line + '.json'), JSON.stringify(result));
}

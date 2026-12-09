'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {compiler, selectVersion, sha} = require('../73-smt-path-feasibility/ast.cjs');
const {compile, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {index, signature} = require('../218-function-semantics/model.cjs');
const {extract} = require('../218-function-semantics/engine.cjs');
const {addEncodedPulls} = require('./encoded-pull.cjs');
const cohort = require('./cohort.json');
const bounds = require('../220-direct-debit/manifest.json').bounds;
for (const hash of new Set(cohort.map(r => r.sha256))) {
  const rows = cohort.filter(r => r.sha256 === hash);
  const raw = fs.readFileSync(path.resolve(__dirname,'../..',rows[0].source));
  if (sha(raw) !== hash) throw Error('Archived input changed');
  const text = raw.toString('utf8'), version = selectVersion(text);
  const tree = compile(version,text);
  if (!tree) throw Error('Typed AST unavailable: ' + hash);
  const unit = sourceUnit({sha:hash},raw,tree,'typed'), model = index([unit]);
  for (const r of rows) {
    const host = model.contracts.find(c => c.name === r.host);
    const node = host?.nodes.find(n => n.nodeType === 'FunctionDefinition' && n.name === r.function && unit.lineAt(n) === r.line && n.body);
    if (!node) throw Error('Entry identity mismatch');
    const baseline = extract([unit], {contract:r.host, function:r.function, signature:signature(node),
      declaring_contract:r.host, source_sha256:hash}, bounds);
    const ir = addEncodedPulls(baseline,[unit]);
    fs.writeFileSync(path.join(process.argv[2],hash+'-'+r.line+'.json'), JSON.stringify({
      state:'compiled',compiler:compiler(version).version(),ir,baseline}));
  }
}

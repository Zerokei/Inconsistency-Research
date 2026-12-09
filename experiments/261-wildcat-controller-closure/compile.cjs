'use strict';
const fs = require('node:fs');
const {compiler, selectVersion} = require('../73-smt-path-feasibility/ast.cjs');
const {entry, sources} = JSON.parse(fs.readFileSync(0, 'utf8'));
const solc = compiler(selectVersion(sources[entry]));
const input = {
  language: 'Solidity',
  sources: {[entry]: {content: sources[entry]}},
  settings: {outputSelection: {'*': {'': ['ast']}}},
};
const result = JSON.parse(solc.compile(JSON.stringify(input), {
  import: path => Object.hasOwn(sources, path) ? {contents: sources[path]} : {error: 'Missing ' + path},
}));
const errors = (result.errors || []).filter(item => item.severity === 'error');
if (errors.length) throw Error(errors.map(item => item.formattedMessage).join('\n'));
process.stdout.write(JSON.stringify({compiler: solc.version(), sources: result.sources}));

'use strict';
const fs = require('node:fs');
const {compiler, selectVersion} = require('../73-smt-path-feasibility/ast.cjs');
const content = fs.readFileSync(0, 'utf8');
const solc = compiler(selectVersion(content));
const result = JSON.parse(solc.compile(JSON.stringify({
  language: 'Solidity', sources: {'Input.sol': {content}},
  settings: {outputSelection: {'*': {'': ['ast']}}}
})));
const errors = (result.errors || []).filter(e => e.severity === 'error');
if (errors.length) throw Error(errors.map(e => e.message).join('\n'));
process.stdout.write(JSON.stringify({compiler: solc.version(), ast: result.sources['Input.sol'].ast}));

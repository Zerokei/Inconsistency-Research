'use strict';
const fs = require('node:fs');
const {compiler, selectVersion} = require('../73-smt-path-feasibility/ast.cjs');
const source = fs.readFileSync(0, 'utf8');
const solc = compiler(selectVersion(source));
const compile = settings => JSON.parse(solc.compile(JSON.stringify({
  language: 'Solidity', sources: {'Unit.sol': {content: source}},
  settings: {...settings, outputSelection: {'*': {'': ['ast']}}}
}), {import: () => ({error: 'Unavailable in this independent unit'})}));
let result = compile({});
let mode = 'typed';
let missing = (result.errors || []).filter(e => e.severity === 'error').map(e => e.message);
if (!result.sources?.['Unit.sol']?.ast) {
  mode = 'syntax';
  const input = {language: 'Solidity', sources: {'Unit.sol': {content: source}},
    settings: {stopAfter: 'parsing', outputSelection: {'*': {'': ['ast']}}}};
  // Empty import units are used exclusively in parser-only mode; they provide no semantics.
  result = JSON.parse(solc.compile(JSON.stringify(input), {import: () => ({contents: ''})}));
}
if (!result.sources?.['Unit.sol']?.ast) throw Error(JSON.stringify(result.errors));
process.stdout.write(JSON.stringify({mode, missing, compiler: solc.version(), ast: result.sources['Unit.sol'].ast}));

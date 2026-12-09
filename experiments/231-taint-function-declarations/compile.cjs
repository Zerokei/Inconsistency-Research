'use strict';
const fs = require('node:fs');
const {compiler,sha} = require('../73-smt-path-feasibility/ast.cjs');
const {declarationIndex} = require('../_shared/src/detection/function_declarations.cjs');
const {path,hash,version} = JSON.parse(fs.readFileSync(0,'utf8'));
const raw = fs.readFileSync(path);
if (sha(raw) !== hash) throw Error('Source hash mismatch: '+path);
const short = version.split('+')[0];
const solc = short === '0.8.1' ? require('../17-generic-expansion-validation/environment/solcjs-exact/0.8.1') : compiler(short);
const build = solc.version();
if (build !== version && build.split('+')[0] !== version) throw Error('Compiler build mismatch');
const input = JSON.stringify({language:'Solidity', sources:{'unit.sol':{content:raw.toString('utf8')}},
  settings:{outputSelection:{'*':{'':['ast']}}}});
const compile = solc.compileStandardWrapper || solc.compile;
const output = JSON.parse(compile.call(solc,input));
if (output.errors?.some(e => e.severity === 'error')) throw Error('Cannot compile pinned source: '+path);
process.stdout.write(JSON.stringify(declarationIndex(output.sources['unit.sol'].ast,raw,build)));

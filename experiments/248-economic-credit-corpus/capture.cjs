'use strict';
// Observe the exact bytes, AST and compiler used by the frozen selector's frontend.
const fs = require('node:fs');
const path = require('node:path');
const ast = require('../73-smt-path-feasibility/ast.cjs');
const {declarationIndex} = require('../_shared/src/detection/function_declarations.cjs');
const compiler = ast.compiler;
let build;
ast.compiler = (...args) => {
  const solc = compiler(...args);
  if (solc) build = solc.version();
  return solc;
};
const source = require('../75-authority-slot-writes/source.cjs');
const compile = source.compile;
source.compile = (version, ...args) => {
  if (version === '0.8.1') build = require('../17-generic-expansion-validation/environment/solcjs-exact/0.8.1').version();
  return compile(version, ...args);
};
const sourceUnit = source.sourceUnit;
source.sourceUnit = (unit, raw, tree, mode) => {
  const index = declarationIndex(tree, raw, build);
  if (!index.compiler) throw Error('Missing actual compiler build');
  fs.writeFileSync(path.join(process.env.E3_CAPTURE,unit.sha+'.index'), JSON.stringify(index));
  fs.writeFileSync(path.join(process.env.E3_CAPTURE,unit.sha+'.sol'),raw);
  return sourceUnit(unit,raw,tree,mode);
};

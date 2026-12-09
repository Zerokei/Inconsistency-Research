'use strict';

// This process receives only source units, compiler settings and declarations
// to retain. It never opens a Scanner report or an evaluation file.
const fs = require('node:fs');
const {walk} = require('../../Scanner/scanner/rules/73-ast.cjs');
const wrap = require('../../Scanner/node_modules/solc/wrapper');
const {binary, version, sources, settings, retain, layout} = JSON.parse(fs.readFileSync(0, 'utf8'));
const solc = wrap(require(binary));
if (solc.version() !== version) throw Error('Compiler identity mismatch');
const outputSelection = {'*': {'': ['ast']}};
if (layout) outputSelection[layout.unit] = {[layout.contract]: ['storageLayout']};
const input = {language: 'Solidity', sources, settings: {...settings, outputSelection}};
const output = JSON.parse(solc.compile(JSON.stringify(input)));
const errors = (output.errors || []).filter(error => error.severity === 'error');
if (errors.length) throw Error(errors.map(error => error.formattedMessage).join('\n'));
if (Object.keys(output.sources).length !== Object.keys(sources).length) throw Error('Incomplete typed AST');
const declarations = {};
const bodies = {};
for (const [unit, {ast}] of Object.entries(output.sources)) {
  for (const contract of ast.nodes.filter(node => node.nodeType === 'ContractDefinition')) {
    declarations[contract.id] = [contract.name, 'contract'];
    for (const decl of contract.nodes) {
      if (!decl.name) continue;
      const key = contract.name + '.' + decl.name;
      declarations[decl.id] = [key, decl.stateVariable ? 'state' : decl.nodeType];
      if (!decl.body || !retain.includes(key)) continue;
      if (bodies[key]) throw Error('Ambiguous declaration ' + key);
      // Byte offsets refer to the original, unmodified UTF-8 source.
      bodies[key] = {unit, decl};
      for (const node of walk(decl)) {
        delete node.documentation;
      }
    }
  }
}
for (const key of retain) if (!bodies[key]) throw Error('Missing declaration ' + key);
const storage = layout ? output.contracts[layout.unit][layout.contract].storageLayout : null;
process.stdout.write(JSON.stringify({declarations, bodies, storage}));

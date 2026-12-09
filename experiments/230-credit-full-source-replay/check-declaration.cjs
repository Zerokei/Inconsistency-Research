'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {compiler, sha} = require('../73-smt-path-feasibility/ast.cjs');
const manifest = require('./manifest.json');
const [entry] = require('./inventory.json');
const raw = fs.readFileSync(path.join(__dirname, '../..', manifest.source));
assert.equal(sha(raw), manifest.source_sha256);
const solc = compiler('0.4.24');
const input = {language:'Solidity', sources:{'unit.sol':{content:raw.toString()}},
  settings:{outputSelection:{'*':{'':['ast'],'*':['abi']}}}};
const out = JSON.parse(solc.compileStandardWrapper(JSON.stringify(input)));
assert.ok(!out.errors?.some(e => e.severity === 'error'));
const host = out.sources['unit.sol'].ast.nodes.find(n => n.name === entry.host);
const fn = host.nodes.find(n => n.nodeType === 'FunctionDefinition' && n.name === entry.entry.split('(')[0]);
const item = out.contracts['unit.sol'][host.name].abi.find(x => x.name === fn.name);
assert.equal(fn.isConstructor, false);
assert.equal(fn.visibility, 'public');
assert.equal(item.type, 'function');
assert.equal(fn.name+'('+item.inputs.map(x => x.type).join(',')+')', entry.entry);
console.log(JSON.stringify({compiler:solc.version(), contract:host.name, function:entry.entry,
  visibility:fn.visibility, isConstructor:fn.isConstructor, abi_type:item.type},null,2));

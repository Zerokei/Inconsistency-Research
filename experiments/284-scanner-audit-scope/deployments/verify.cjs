'use strict';
const fs = require('node:fs');
const {keccak256} = require('../../../Scanner/node_modules/js-sha3');
const {load} = require('../../282-scanner-source-intake/compiler.cjs');

const job = JSON.parse(fs.readFileSync(0, 'utf8'));
const settings = {...job.settings, outputSelection: {'*': {'': ['ast'], '*': ['abi']}}};
const sources = Object.fromEntries(Object.entries(job.sources).map(([name, content]) => {
  const expected = job.keccak[name];
  if (expected && '0x' + keccak256(Buffer.from(content)) !== expected) {
    throw Error('Historical source hash differs: ' + name);
  }
  return [name, {content}];
}));
const solc = load(job.compiler.split('+')[0]);
if (!solc.version().startsWith(job.compiler.replace(/^v/, ''))) throw Error('Solidity build differs');
const [unit, target] = job.target;
let declarations, abi, result;
if (job.compiler.startsWith('0.4.10+')) {
  const legacy = Object.fromEntries(Object.entries(sources).map(([name, row]) => [name, row.content]));
  result = solc.compile({sources: legacy}, settings.optimizer?.enabled ? 1 : 0);
  const contract = result.contracts?.[unit + ':' + target];
  if (!contract) throw Error('Legacy compiler did not return the deployed contract');
  declarations = result.sources[unit].AST.children.filter(node => node.name === 'ContractDefinition')
    .map(node => ({name: node.attributes.name, contractKind: 'contract', src: node.src}));
  abi = JSON.parse(contract.interface);
} else {
  const input = JSON.stringify({language: 'Solidity', sources, settings});
  const compile = solc.compileStandardWrapper || solc.compile;
  result = JSON.parse(compile.call(solc, input));
  const errors = (result.errors || []).filter(row => row.severity === 'error');
  if (errors.length) throw Error(errors[0].formattedMessage || errors[0].message);
  declarations = result.sources[unit].ast.nodes.filter(node => node.nodeType === 'ContractDefinition');
  abi = result.contracts?.[unit]?.[target]?.abi;
}
if (Object.keys(result.sources).length !== Object.keys(sources).length) throw Error('Incomplete compiler source inventory');
const hosts = declarations.filter(node => node.name === target && node.contractKind === 'contract');
if (hosts.length !== 1 || hosts[0].abstract) throw Error('No unique concrete deployment target');
if (job.abi) {
  const stable = action => JSON.stringify(action, ['type', 'name', 'inputs', 'outputs', 'components', 'internalType',
    'indexed', 'constant', 'payable', 'stateMutability', 'anonymous']);
  const actual = abi.map(stable).sort();
  const expected = job.abi.map(stable).sort();
  if (JSON.stringify(actual) !== JSON.stringify(expected)) throw Error('Explorer ABI differs from the archived target');
}
const lines = offset => Buffer.from(sources[unit].content).subarray(0, offset).toString().split('\n').length;
console.log(JSON.stringify(declarations.map(node => {
  const [start, size] = node.src.split(':').map(Number);
  return {name: node.name, kind: node.contractKind, start_line: lines(start), end_line: lines(start + size - 1)};
})));

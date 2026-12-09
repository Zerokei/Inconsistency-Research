// Compile the selected-path reconstruction; never claim original-bytecode identity.
'use strict';
const fs = require('fs');
const path = require('path');
const solc = require(process.env.CARROT_SOLC_MODULE || '/private/tmp/benddao-solc/node_modules/solc');
const root = path.join(__dirname, '..');
const input = JSON.parse(fs.readFileSync(path.join(root, 'compiler-input.json'), 'utf8'));
const actualSource = fs.readFileSync(path.join(root, 'PoolOwner.reconstructed.sol'), 'utf8');
if (input.sources['PoolOwner.reconstructed.sol'].content !== actualSource) throw new Error('Compiler input source differs from source file');
const result = JSON.parse(solc.compile(JSON.stringify(input)));
fs.writeFileSync(path.join(root, 'compiler-output.json'), JSON.stringify(result, null, 2) + '\n');
const errors = (result.errors || []).filter(e => e.severity === 'error');
if (errors.length) throw new Error(errors.map(e => e.formattedMessage).join('\n'));
const contract = result.contracts['PoolOwner.reconstructed.sol'].CarrotPoolOwnerReconstruction;
const expected = {reservedSlot0:'0', authorizedCaller:'1', reservedSlot2:'2', contractOwnerMode:'3', reservedSlot4:'4', currentOwner:'5'};
for (const item of contract.storageLayout.storage) {
  if (expected[item.label] !== item.slot || item.offset !== 0) throw new Error('Storage layout mismatch: ' + item.label);
}
fs.writeFileSync(path.join(root, 'reconstruction-runtime.hex'), '0x' + contract.evm.deployedBytecode.object + '\n');
const summary = {compilerVersion:solc.version(), evmVersion:input.settings.evmVersion, errors:0,
  warnings:(result.errors || []).filter(e => e.severity === 'warning').length,
  runtimeBytes:contract.evm.deployedBytecode.object.length/2,
  methodIdentifiers:contract.evm.methodIdentifiers,
  storageLayout:contract.storageLayout.storage.map(v => ({label:v.label, slot:v.slot, offset:v.offset}))};
fs.writeFileSync(path.join(root, 'compile-validation.json'), JSON.stringify(summary, null, 2) + '\n');
console.log(JSON.stringify(summary));

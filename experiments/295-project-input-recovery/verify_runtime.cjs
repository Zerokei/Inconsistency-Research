'use strict';
const fs = require('node:fs');
const {keccak256} = require('../../Scanner/node_modules/js-sha3');
const {record, historicalCode, historicalCodeHash} = JSON.parse(fs.readFileSync(0, 'utf8'));
const solc = require(process.argv[2]);
const input = record.stdJsonInput, meta = record.metadata;
if (solc.version().split('.Emscripten')[0] !== record.compilation.compilerVersion)
  throw Error('Compiler build mismatch');
for (const [path, item] of Object.entries(input.sources)) {
  if (item.content !== record.sources[path].content || '0x' + keccak256(item.content) !== meta.sources[path].keccak256)
    throw Error('Source content or keccak mismatch: ' + path);
}
const target = Object.entries(meta.settings.compilationTarget);
if (target.length !== 1) throw Error('Ambiguous compilation target');
const [[unit, name]] = target;
input.settings.outputSelection = {'*': {'*': ['evm.deployedBytecode.object', 'evm.deployedBytecode.immutableReferences']}};
const output = JSON.parse(solc.compile(JSON.stringify(input)));
const errors = (output.errors || []).filter(e => e.severity === 'error');
if (errors.length) throw Error(errors[0].message);
const compiled = output.contracts[unit][name].evm.deployedBytecode;
const proof = record.runtimeBytecode;
if ('0x' + compiled.object !== proof.recompiledBytecode) throw Error('Local recompile differs from verifier');
const deployed = Buffer.from(proof.onchainBytecode.slice(2), 'hex');
const deployedHash = '0x' + keccak256(deployed);
if (!(historicalCode && historicalCode.toLowerCase() === proof.onchainBytecode.toLowerCase()) &&
    !(historicalCodeHash && deployedHash === historicalCodeHash)) throw Error('Historical bytecode identity missing');
const reproduced = Buffer.from(compiled.object, 'hex');
if (reproduced.length !== deployed.length) throw Error('Bytecode lengths differ');
// Mask only compiler-declared immutable fields and a correctly bounded, compiler-emitted CBOR trailer.
for (const [id, spans] of Object.entries(compiled.immutableReferences || {})) for (const {start,length} of spans) {
  if (start < 0 || length <= 0 || start + length > deployed.length) throw Error('Invalid immutable range ' + id);
  deployed.copy(reproduced, start, start, start + length);
}
if (record.runtimeMatch === 'match' && !reproduced.equals(deployed)) {
  const start = reproduced.length - 2 - reproduced.readUInt16BE(reproduced.length - 2);
  if (start < 0 || start !== deployed.length - 2 - deployed.readUInt16BE(deployed.length - 2)
      || (reproduced[start] & 0xe0) !== 0xa0 || (deployed[start] & 0xe0) !== 0xa0
      || !proof.transformations.some(t => t.reason === 'cborAuxdata' && t.offset === start))
    throw Error('Unverified metadata boundary');
  deployed.copy(reproduced, start, start);
}
if (!reproduced.equals(deployed)) throw Error('Executable bytes differ outside verified fields');
console.log(JSON.stringify({unit, name, version:record.compilation.compilerVersion,
  runtime_keccak256:deployedHash, runtime_bytes:deployed.length, match:record.runtimeMatch}));

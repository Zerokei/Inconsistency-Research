'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {compiler} = require('../73-smt-path-feasibility/ast.cjs');
const {declarationIndex,sourceView,withFunctionDeclarations} = require('../_shared/src/detection/function_declarations.cjs');

function artifact(version, source) {
  const solc = compiler(version), raw = Buffer.from(source);
  const data = JSON.stringify({language:'Solidity',sources:{'t.sol':{content:source}},
    settings:{outputSelection:{'*':{'':['ast'],'*':['abi']}}}});
  const output = JSON.parse((solc.compileStandardWrapper || solc.compile).call(solc,data));
  assert.ok(!output.errors?.some(e => e.severity === 'error'));
  return {index:declarationIndex(output.sources['t.sol'].ast,raw,solc.version()),view:sourceView(raw),
    abi:output.contracts['t.sol']};
}

test('legacy same-name constructor and near-match public function agree with the ABI', () => {
  const s = artifact('0.4.24','pragma solidity 0.4.24; contract Base { function Base() public {} function Base20() public {} }');
  const [ctor,ordinary] = s.index.functions;
  assert.deepEqual([ctor.isConstructor,ctor.visibility,ordinary.isConstructor,ordinary.visibility],[true,'public',false,'public']);
  assert.ok(s.abi.Base.abi.some(f => f.type==='constructor'));
  assert.ok(s.abi.Base.abi.some(f => f.type==='function' && f.name==='Base20'));
});

test('modern functions, free functions and special entries retain their compiler kinds', () => {
  const s = artifact('0.8.17',`pragma solidity 0.8.17;
function f(uint v) pure returns(uint) { return v; }
contract C {
  constructor() {}
  function h() private {}
  function g() internal {}
  function e() external {}
  receive() external payable {}
  fallback() external {}
}`);
  const fs = s.index.functions;
  assert.deepEqual(fs.map(x=>x.kind),['freeFunction','constructor','function','function','function','receive','fallback']);
  assert.deepEqual(fs.slice(2).map(x=>x.visibility),['private','internal','external','external','external']);
  assert.equal(fs[0].declaring_contract,null);
  assert.deepEqual(fs.filter(x=>x.isConstructor).map(x=>x.signature),['constructor()']);
});

test('a partial CRLF source line with UTF-8 and overloads binds to the exact declaration', () => {
  const code='function f(uint a) public {}';
  const s=artifact('0.8.17','pragma solidity 0.8.17;\r\ncontract C { /* 中文 */ '+code+' function f() external {} }\r\n');
  const file=s.index.source_sha256.slice(0,12);
  const packet={observations:{entry:[file,2,'f(uint256)']},documents:[{file,fragment:'excerpt',lines:['2 '+code]}]};
  const next=withFunctionDeclarations(packet,new Map([[file,s]]));
  const facts=next.observations.compiler_declarations;
  assert.equal(facts.files[0].functions.length,1);
  const [f] = facts.files[0].functions;
  assert.equal(s.view.raw.subarray(f.start_byte,f.end_byte).toString(),code);
  assert.equal(facts.entry.start_byte,f.start_byte);
  assert.equal(f.visibility,'public');
  assert.ok(!('compiler_declarations' in packet.observations));
  assert.throws(()=>withFunctionDeclarations(packet,new Map()),/unknown document/);
});

test('all frozen model packets preserve their exact inputs except for compiled facts', () => {
  const packets=require('./inputs.json');
  for (const r of require('./inventory.json')) {
    const original=require('../'+r.parent+'/inputs.json')[r.parent_task];
    const next=packets[r.task];
    const {compiler_declarations:facts,...rest}=next.observations;
    assert.deepEqual({...next,observations:rest},original);
    const unit=facts.files.find(f=>f.file===facts.entry.file);
    const entry=unit.functions.find(f=>f.start_byte===facts.entry.start_byte);
    assert.ok(entry);
    if(r.host==='EAI_TokenERC') {
      assert.deepEqual([entry.kind,entry.isConstructor,entry.visibility],['function',false,'public']);
      assert.equal(unit.compiler.split('+')[0],'0.4.24');
    }
  }
});

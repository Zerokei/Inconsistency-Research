'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {buildCertificates} = require('../159-receiver-storage-partition/partition.cjs');
const template = `pragma solidity ^0.8.20;
contract Registry {
    address public immutable issuer;
    mapping(address => mapping(address => bool)) public entries;
    constructor(address official) { issuer = official; }
    /// @notice The issuing office uses this operation to record its certifications.
    function record(address subject) external { entries[msg.sender][subject] = true; }
    /// @notice Whether the subject holds a certification issued by the office.
    function certified(address subject) external view returns (bool) { return entries[READ_KEY][subject]; }
}
contract IssuingOffice {
    Registry public immutable registry;
    address public immutable registrar;
    constructor() { registrar = msg.sender; registry = new Registry(address(this)); }
    function approve(address subject) external { require(msg.sender == registrar); registry.record(subject); }
}
`;
function control(key) {
  const text = template.replace('READ_KEY',key);
  const id = createHash('sha256').update(text).digest('hex');
  const sources = [{path:'unit.sol',text}];
  const view = parseSources(sources).views[0];
  const contract = view.tree.nodes.find(n => n.name === 'Registry');
  const entry = contract.nodes.find(n => n.name === 'record');
  const span = n => ({...view.location(n),path:'source-0001.sol'});
  const packet = {id,receiver:contract.name,signature:'record(address)',entry:span(entry),receiverDeclaration:span(contract),
    evidence:[{id:'evidence-0001',path:'source-0001.sol',start:0,end:text.length,source:text}]};
  const [proof] = buildCertificates(sources,[packet]);
  assert(proof.certificate);
  const primary = {task_id:id,effects:[{effect:'Recording an entry independently can make a subject appear certified by the issuing office.',
    obligation:'Official certification requires an approval by the registrar.',entry_difference:'Anyone can call the public record function.',
    conditions_or_gaps:'Identify which entry is authoritative for certification.',verdict:'confirmed',authority_basis:'designated_component'}]};
  return {source_sha256:id,packet,proof,primary};
}
const rows = ['issuer','subject'].map(control);
if (process.argv[2] === 'verify') assert.deepEqual(rows,require('./fixtures.json'));
else if (process.argv[2] === 'build') fs.writeFileSync(path.join(__dirname,'fixtures.json'),JSON.stringify(rows,null,2)+'\n',{flag:'wx'});
else throw Error('Use build or verify');

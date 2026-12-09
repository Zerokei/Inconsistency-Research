'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { sha } = require('../73-smt-path-feasibility/ast.cjs');
const { compile, sourceUnit, root } = require('../75-authority-slot-writes/source.cjs');
const { analyzeProject } = require('../75-authority-slot-writes/detector.cjs');
const { analyze } = require('./detector.cjs');

const fixture = `pragma solidity 0.8.25;
interface Price { function latestAnswer() external view returns (int); }
contract Book {
    Price feed; address owner; mapping(uint => Price) feeds;
    mapping(address => address payable) recipient;
    address payable treasury; Price unused;
    modifier manager(){ require(msg.sender == owner); _; }
    function replace(Price p) internal { feed = p; }
    function open(Price p) external { replace(p); }
    function gated(Price p) external manager { replace(p); }
    function post(Price p) external { replace(p); require(msg.sender == owner); }
    function optional(Price p, bool check) external { if (check) require(msg.sender == owner); replace(p); }
    function supplied(Price p, address who) external { require(msg.sender == who); replace(p); }
    function rollback(Price p) external { replace(p); revert(); }
    function sync() external { replace(Price(owner)); }
    function setUnused(Price p) external { unused = p; }
    function byKey(uint k, Price p) external { feeds[k] = p; }
    function unusedKey(Price p) external { feeds[2] = p; }
    function setMine(address payable p) external { recipient[msg.sender] = p; }
    function setOther(address who, address payable p) external { recipient[who] = p; }
    function global(address payable p) external { treasury = p; }
    function pay() external { recipient[msg.sender].transfer(1); treasury.transfer(1); }
    function price() external view returns(int) { Price local = feed; return local.latestAnswer(); }
    function readKey(uint k) internal view returns(int) { return feeds[k].latestAnswer(); }
    function market() external view returns(int) { return readKey(1); }
}
contract Other { Price feed; function open(Price p) external { feed=p; } }
`;

function unit(code, version, targets) {
  const tree = compile(version, code);
  assert.ok(tree, 'source must compile using its pinned compiler');
  return sourceUnit({sha: sha(code), businessTargets: targets, project: 'test', cases: [],
    revisions: [], added: false, dependency_only: []}, Buffer.from(code), tree, 'typed');
}

test('one storage host, caller-controlled value, same use and scoped caller guards', () => {
  const u = unit(fixture, '0.8.25', ['Book', 'Other']);
  const result = analyze([u]);
  const outcomes = Object.fromEntries(result.B.map(r => [r.entry, r.status]));
  assert.deepEqual(outcomes, {
    open: 'candidate', gated: 'caller_gate_review', post: 'caller_gate_review',
    optional: 'candidate', supplied: 'candidate', byKey: 'candidate',
    setMine: 'personal_payout_review', setOther: 'candidate', global: 'candidate',
  });
  assert.ok(result.B.every(r => r.instance === 'Book'));
  assert.deepEqual(result.B.find(r => r.entry === 'byKey').uses.map(u => u.keys), [['fixed1']]);
  assert.deepEqual(result.B.find(r => r.entry === 'open').uses.map(u => u.kind), ['price_source']);
  assert.deepEqual(result.A, analyzeProject([u]).hits);
});

test('independent output for each production instance and overloaded entry', () => {
  const code = `pragma solidity 0.8.25;
    interface Feed { function latestAnswer() external view returns (int); }
    contract Base { Feed feed; function set(Feed f) public virtual {feed=f;}
      function set(uint) public {} }
    contract Reader is Base { function price() external view returns(int){return feed.latestAnswer();} }
    contract NoWrite is Reader { function set(Feed f) public override {} }`;
  const {B} = analyze([unit(code, '0.8.25', ['Base', 'Reader', 'NoWrite'])]);
  assert.deepEqual(B.map(r => [r.instance, r.entry, r.writer]), [['Reader', 'set', 'set']]);
});

test('all development sources reproduce their entries, retain original A results and separate role-gated HPAY', () => {
  const inputs = require('./inputs.json');
  const frozen = require('./results.json');
  const manifest = require('./manifest.json');
  assert.equal(sha(fs.readFileSync(path.join(__dirname, 'results.json'))), manifest.results_sha256);
  for (const [i, row] of manifest.evaluation.entries()) {
    const input = inputs[i];
    const code = fs.readFileSync(path.resolve(root, input.source), 'utf8');
    assert.equal(sha(code), row.source_sha256);
    const u = unit(code, input.version, input.production);
    const result = analyze([u]);
    assert.deepEqual(result.A, analyzeProject([u]).hits);
    assert.equal(frozen[i].source, u.sha);
    assert.deepEqual(result.A.map(h => ({entry: h.entryName, contract: h.entryContract,
      entryLine: h.entryLine, status: h.status})), frozen[i].A);
    assert.deepEqual(result.B, frozen[i].B);
    assert.deepEqual([...new Set(result.B.filter(r => r.status === 'candidate').map(r => r.entry))], [row.entry]);
    if (row.id === 39) assert.deepEqual([...new Set(result.B.filter(r => r.status === 'caller_gate_review')
      .map(r => r.entry))], ['setTaxAddresses']);
  }
});

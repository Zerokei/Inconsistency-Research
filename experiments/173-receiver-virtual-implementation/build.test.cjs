'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {enrich} = require('./build.cjs');

const text = `pragma solidity ^0.8.20;
abstract contract Base {
    function use(uint256 a) public { change(a); }
    function change(uint256 a) internal virtual;
}
contract A is Base { function change(uint256 a) internal virtual override {} }
contract Child is A {}
contract B is A { function change(uint256 a) internal override { a + 1; } }
contract Unrelated { function change(uint256 a) internal {} }`;
const sources = [{path: 'Base.sol', text}];
const call = 'change(a)', start = text.indexOf(call);
const packet = {evidence: [{id: 'existing', path: 'source-0001.sol', start, end: start+call.length, source: call}],
  coverage: {evidenceChars: call.length, evidenceItems: 1, incomplete: false, truncated: false,
    limits: {maxEvidenceChars: 5000, maxEvidenceItems: 30, maxExcerptChars: 5000}}};

test('links only compiler-resolved overrides and keeps every alternative and its source span', () => {
  const [output] = enrich([packet], sources);
  const additions = output.evidence.slice(1);
  assert.equal(additions.filter(e => e.roles.includes('candidate_virtual_implementation')).length, 2);
  assert.ok(additions.some(e => e.source === 'contract Child is A {'));
  for (const e of additions) {
    assert.equal(e.source, text.slice(e.start, e.end));
    assert.ok(e.end <= text.indexOf('contract Unrelated'));
  }
  assert.deepEqual(enrich([output], sources)[0], output);
});

test('does not add a partial set of alternative implementations when constrained by the budget', () => {
  const tight = {...packet, coverage: {...packet.coverage, limits: {...packet.coverage.limits, maxEvidenceItems: 2}}};
  const [out] = enrich([tight], sources);
  assert.deepEqual(out.evidence, packet.evidence);
  assert.ok(out.coverage.incomplete && out.coverage.omittedVirtualEvidence > 0);
});

test('resolves imported declarations by source location and distinguishes overloads', () => {
  const parent = 'pragma solidity ^0.8.20; abstract contract Parent {' +
    'function f(bool x) public { record(x); } function record(bool x) internal virtual; ' +
    'function record(uint x) internal virtual; }';
  const child = 'pragma solidity ^0.8.20; import "./Parent.sol"; contract Writer is Parent {' +
    'function record(bool x) internal override {} function record(uint x) internal override {} }';
  const files = [{path: 'Parent.sol', text: parent}, {path: 'Writer.sol', text: child}];
  const expr = 'record(x)', offset = parent.indexOf(expr);
  const ref = {id: 'original', path: 'source-0001.sol', start: offset, end: offset + expr.length, source: expr};
  const [out] = enrich([{evidence: [ref], coverage: {...packet.coverage, evidenceChars: expr.length}}], files);
  const bodies = out.evidence.filter(e => e.roles?.includes('candidate_virtual_implementation'));
  assert.deepEqual(bodies.map(e => e.source), ['function record(bool x) internal override {}']);
  assert.equal(bodies[0].path, 'source-0002.sol');
});

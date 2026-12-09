'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const {enrich, preceding} = require('./build.cjs');

const source = [
  'pragma solidity ^0.8.0;',
  'interface I {',
  '    /// The configured component may submit this operation.',
  '    function act(uint n) external;',
  '    /// A different overload.',
  '    function act(address who) external;',
  '}',
  'contract C is I {',
  '    /// @inheritdoc I',
  '    function act(uint n) external override {}',
  '    function act(address who) external override {}',
  '}',
].join('\n');

function packet(limit) {
  const start = source.indexOf('function act(uint n) external override');
  return {entry: {path: 'source-0001.sol', start}, evidence: [],
    coverage: {evidenceItems: 0, evidenceChars: 0,
      limits: {maxEvidenceChars: 1024, maxExcerptChars: 1024, maxEvidenceItems: limit}}};
}

test('a direct call inherits only the matching referenced declaration', () => {
  const [result] = enrich([packet(8)], [{path: 'Example.sol', text: source}]);
  assert.deepEqual(result.evidence.map(e => e.roles[0]),
    ['receiver_documentation', 'inherited_receiver_documentation']);
  assert.match(result.evidence[1].source, /configured component/);
  for (const e of result.evidence) assert.equal(source.slice(e.start, e.end), e.source);
});

test('existing evidence budgets include the added material', () => {
  const [result] = enrich([packet(1)], [{path: 'Example.sol', text: source}]);
  assert.equal(result.coverage.evidenceItems, 1);
  assert.equal(result.coverage.omittedDocumentation, 1);
  assert.equal(result.coverage.incomplete, true);
});

test('only attached, standalone comment lines are taken', () => {
  for (const text of ['// distant\n\nfunction', 'uint x; // unrelated\nfunction'])
    assert.equal(preceding(text, text.indexOf('function')), null);
  const text = '/* 文档\r\n * next */\r\n  function';
  assert.equal(preceding(text, text.indexOf('function')).source, '/* 文档\r\n * next */');
});

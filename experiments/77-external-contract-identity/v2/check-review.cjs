'use strict';
const assert = require('node:assert/strict');
require('../check-review.cjs');
const result = require('./results.json'),
  baseline = require('../results.json');
function witness(entry, sha, line, expected) {
  const rows = result.evidence
    .filter((e) => e.entry === entry)
    .flatMap((e) => e.copies.filter((c) => c.sha === sha && c.line === line))
    .flatMap((c) => c.traces);
  assert(
    rows.some((trace) => {
      let n = 0;
      for (const step of trace)
        if (
          n < expected.length &&
          expected[n].every((v, i) => v === null || step[i] === v)
        )
          n++;
      return n === expected.length;
    }),
    entry +
      ' at ' +
      line +
      ' has no single trace matching all required bindings',
  );
}
const baby = '652bb51f4bc9f27537e0a264929752fd58abf0fb78368a7655dfc6fd9bbc3e82';
witness('swapExactTokensForTokens', baby, 2265, [
  ['source', 2269, 'factories'],
  ['call', 2274, 'getAggregationAmountsOut'],
  ['read-index', 1970, 'factories[i]'],
  ['call', 1970, 'getReserves'],
  ['call', 1906, 'pairFor'],
  ['query', 1899, 'getPair'],
  ['query', 1906, 'getReserves'],
  ['call', 1971, 'getAmountOutWithFee'],
  ['write-index', 1971, 'amounts[i + 1]'],
  ['return', 2274, 'getAggregationAmountsOut'],
  ['call', 2280, '_swap'],
  ['read-index', 2249, 'amounts[i + 1]'],
  ['external-argument', 2251, null, 3],
]);
const safe = '29bb5c691c87dd48209c0d2ff31592b4a67b0157b3f56f01a4428fcf8e6584cf';
for (const [entry, line, call] of [
  ['transferFrom', 922, 927],
  ['transfer', 908, 909],
])
  witness(entry, safe, line, [
    ['call', call, '_transfer'],
    ['source', 444, 'msg.sender'],
    ['modifier', 1348, 'isRouter'],
    ['try-success', 793, 'factory'],
    ['success-write', 794, '_accountsTier[_sender] = 1'],
  ]);
const ids = new Set(
  baseline.entries.filter((e) => e.links.length).map((e) => e.id),
);
assert.equal(ids.size, result.v1);
for (const e of result.evidence) ids.add(e.id);
assert.equal(ids.size, result.v2);
assert.equal(result.perProject.length, 94);
assert(result.perProject.every((p) => p.withExpansion >= p.v1));
console.log(
  '025 and both 043 entries have matching witnesses; six baseline mechanisms retained.',
);

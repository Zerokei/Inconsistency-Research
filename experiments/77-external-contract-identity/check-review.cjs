'use strict';
const fs = require('node:fs'),
  path = require('node:path'),
  assert = require('node:assert/strict');
const { sha } = require('../73-smt-path-feasibility/ast.cjs');
const data = require('./results.json'),
  reviews = require('./sample-review.json');
const corpus = require('../71-forwarding-census/v4/scope.json');
assert.deepEqual(
  reviews.map((r) => r.id),
  Object.values(data.sample).flat(),
);
for (const r of reviews) {
  const hit = data.entries.find((e) => e.id === r.id);
  assert(
    hit &&
      hit.name === r.entry &&
      hit.project === r.project &&
      hit.line === r.line,
  );
  assert.equal(hit.links.length > 0, r.group === 'focus');
}
const oracle = fs.readFileSync(
  path.join(
    __dirname,
    '../../misc/planning/external-contract-identity-gt-review.md',
  ),
  'utf8',
);
assert.equal(
  sha(oracle),
  '81cb7dec94d5f19eb3718650385a0a02f32506f0de9551ec535818772827647d',
);
// Each positive must reproduce the inspected source-to-effect edge(s), not just its entry name.
const anchors = {
  '017': [
    ['isLocked', 2503, 2507, 'value'],
    ['depositLockStart', 2504, 2507, 'value'],
  ],
  '056': [
    ['getRatio', 1151, 1162, 'value'],
    ['token', 1139, 1195, 'value'],
  ],
  '057': [['underlying', 275, 277, 'value']],
  '066': [
    ['stakedTokenAddress', 3660, 3691, 'condition'],
    ['scaledBalanceOf', 3667, 3691, 'value'],
  ],
  '069': [
    ['owner', 1627, 1628, 'condition'],
    ['delegatedTransferERC20', 1628, 1634, 'sequence'],
  ],
  '072': [['migrateWithdraw', 1134, 1135, 'sequence']],
};
for (const ordinal of [
  '017',
  '025',
  '043',
  '056',
  '057',
  '066',
  '069',
  '072',
  '098',
  '171',
]) {
  const row = oracle
    .split('\n')
    .find((l) => l.startsWith('| ' + ordinal + ' |'));
  const ref = row.match(/\[源码\]\(\.\.\/\.\.\/(.*?)#L(\d+)\)/);
  const unit = corpus.units.find((u) => u.paths.includes(ref[1]));
  assert(unit);
  const hits = data.entries.filter(
    (e) => e.copies.some((c) => c.sha === unit.sha) && e.links.length,
  );
  for (const [member, call, effect, link] of anchors[ordinal] || []) {
    assert(
      hits.some((e) =>
        e.calls.some(
          (w) =>
            !w.gated &&
            w.member === member &&
            w.line === call &&
            w.evidence.some((x) => x.line === effect && x.link === link),
        ),
      ),
      ordinal,
    );
  }
}
console.log(
  '32 sampled identities and six root-cause witness sets verified; four misses are reviewed in REPORT.md',
);

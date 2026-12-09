'use strict';
// Evaluation only. The detector and packet builder never import this file.
const assert = require('node:assert/strict');
const before = require('../184-external-call-target/inventory.json');
const after = require('./inventory.json');
const delta = require('./delta.json');
const queue = new Map(after.map(row => [row.key, row]));
for (const previous of before) {
  const now = queue.get(previous.key);
  assert.ok(now, previous.key);
  for (const oldEvidence of previous.evidence)
    assert.ok(now.evidence.some(e => JSON.stringify(e) === JSON.stringify(oldEvidence)), previous.key);
}
const expected = [
  {gt:19, host:'StableCoinVault', field:'vaults[]', form:'whole_array', write:4486, use:4232},
  {gt:40, host:'MintableAutoCompundRelockBonus', field:'configuration.rewardsToken',
    form:'whole_struct', write:2784, use:3207},
];
for (const t of expected) {
  const rows = after.filter(r => r.instance === t.host && r.entry === 'initialize' && delta.added.includes(r.key));
  assert.equal(rows.length,1);
  const relation = rows[0].evidence.find(e => e.field === t.field && e.writeForm === t.form &&
    e.write === t.write && e.uses.some(u => u.line === t.use && u.source === rows[0].source));
  assert.ok(relation, 'missing evidence for #' + t.gt);
  console.log('#%d %s.initialize %s → %d', t.gt,t.host,relation.field,t.use);
}
assert.equal(new Set(delta.added).size, after.length-before.length);
console.log('Retained all %d prior entries and their evidence.',before.length);

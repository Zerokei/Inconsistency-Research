'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { compile, sourceUnit } = require('../75-authority-slot-writes/source.cjs');
const { entryFacts } = require('./build.cjs');

test('solc distinguishes a legacy constructor and a similarly named callable function', () => {
  const code = 'pragma solidity 0.4.18;\ncontract Vault {\nfunction Vault() public {}\nfunction OldVault() public {}\n}';
  const u = sourceUnit({}, Buffer.from(code), compile('0.4.18',code), 'typed');
  assert.equal(entryFacts(u,'0.4.18','Vault',3,'Vault').kind, 'constructor');
  assert.equal(entryFacts(u,'0.4.18','Vault',4,'OldVault').is_constructor, false);
  assert.throws(() => entryFacts(u,'0.4.18','Vault',4,'Vault'));
});

test('all request pairs differ solely by independently typed entry metadata', () => {
  const before = require('../181-business-config-e2e/inputs.json');
  const after = require('./inputs.json');
  assert.deepEqual(Object.keys(after),Object.keys(before));
  for (const [key, {compiler_entry, ...packet}] of Object.entries(after)) {
    assert.deepEqual(packet,before[key]);
    assert.equal(compiler_entry.name,packet.observations.entry[2]);
    assert.equal(compiler_entry.is_constructor,false);
    assert.ok(['public','external'].includes(compiler_entry.visibility));
    assert.equal(compiler_entry.kind,'function');
  }
});

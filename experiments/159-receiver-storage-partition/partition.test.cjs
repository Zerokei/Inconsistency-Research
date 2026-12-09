'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {sourceAliases} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const {buildCertificates} = require('./partition.cjs');

const sample = `pragma solidity ^0.8.20;
library Book {
  struct Item {uint amount;}
  function update(Item storage item, uint n) internal {item.amount += n;}
}
contract Ledger {
  mapping(address => mapping(address => Book.Item)) private rows;
  mapping(address => address) private labels;
  uint shared;
  event Recorded(address owner, address user);
  function applyFor(address user) external {update(msg.sender, user);}
  function update(address owner, address user) internal {
    address partitionOwner = owner;
    Book.Item storage item = rows[partitionOwner][user];
    Book.update(item, 1);
    labels[owner] = user;
    emit Recorded(owner, user);
  }
}`;
function check(source) {
  const sources = [{path:'ledger.sol',text:source}];
  const [view] = parseSources(sources).views;
  const owner = view.tree.nodes.find(n => n.name === 'Ledger');
  const fn = owner.nodes.find(n => n.name === 'applyFor');
  const alias = Object.keys(sourceAliases(sources))[0];
  const span = n => ({...view.location(n),path:alias});
  const packet = {id:'one',receiver:'Ledger',receiverDeclaration:span(owner),entry:span(fn)};
  return buildCertificates(sources,[packet])[0].certificate;
}
test('all writes, including library references, and event attribution are witnessed',() => {
  const c = check(sample);
  assert.deepEqual(c.fields.map(f => f.name).sort(),['labels','rows']);
  assert.equal(c.writes.length,2);
  assert.deepEqual(c.events[0].caller_arguments_zero_based,[0]);
  assert(c.writes.every(w => w.path === c.entry.path && w.end > w.start));
});
for (const [title,before,after] of [
  ['mutable alias', 'Book.Item storage item', 'partitionOwner = user; Book.Item storage item'],
  ['stored address mistaken for caller','labels[owner] = user;', 'labels[labels[owner]] = user;'],
  ['unscoped write in internal library','labels[owner] = user;', 'labels[owner] = user; shared++;'],
  ['unattributed event','emit Recorded(owner, user);','emit Recorded(user, user);'],
  ['storage alias rebinding','Book.update(item, 1);','item = rows[user][owner]; Book.update(item, 1);'],
  ['assembly in nested library','item.amount += n;', 'assembly { sstore(7,n) } item.amount += n;'],
  ['external effect','labels[owner] = user;', '(bool ok,) = user.call(""); require(ok); labels[owner] = user;'],
  ['payable public entry','external {update', 'external payable {update'],
  ['return used by caller','external {update(msg.sender, user);}', 'external returns(uint) {update(msg.sender, user); return 1;}'],
  ['modifier side effect','function applyFor(address user) external', 'modifier extra(){shared++;_;} function applyFor(address user) external extra']
]) test(title, () => assert.equal(check(sample.replace(before,after)),null));
test('a caller-indexed self-assigned entitlement can receive a storage fact, never a verdict',() => {
  const c = check(sample.replace('mapping(address => address) private labels;','mapping(address => bool) private labels;')
    .replace('labels[owner] = user;', 'labels[owner] = true;'));
  assert(c && c.kind === 'all_writes_under_immediate_caller');
  assert.equal(Object.hasOwn(c,'verdict'),false);
});

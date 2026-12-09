'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {compile,sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {analyze} = require('./detector.cjs');

test('aggregate provenance and index scope', () => {
  const code = `pragma solidity 0.8.25;
    interface I { function run() external; }
    contract C {
      struct Config { I worker; address recipient; }
      I[] workers; I[] untouched; I[] fixedIndex; I trusted;
      Config cfg; Config stored;
      function write(Config calldata c) external { copy(c); }
      function copy(Config memory c) internal { cfg = c; }
      function constantCopy() external { copy(stored); }
      function controlled(I x) external { workers = [trusted, x]; }
      function fixedArray() external { workers = [trusted]; }
      function wholeParameter(I[] calldata a) external { workers = a; }
      function writeOther(I x) external { untouched = [x]; }
      function writeOne(I x) external { fixedIndex[0] = x; }
      function writeRight(I x) external { fixedIndex[1] = x; }
      function use() external {
        cfg.worker.run();
        for (uint i=0; i<workers.length; i++) workers[i].run();
        fixedIndex[1].run();
      }
    }`;
  const bytes = Buffer.from(code);
  const tree = compile('0.8.25',code);
  assert.ok(tree);
  const unit = sourceUnit({sha:sha(bytes), businessTargets:['C'], project:'test',
    cases:[], revisions:[], added:false, dependency_only:[]},bytes,tree,'typed');
  const rows = analyze([unit]).B;
  assert.deepEqual(rows.map(r=>[r.entry,r.field,r.writeForm]).sort(),[
    ['controlled','workers[]','whole_array'],['wholeParameter','workers[]','whole_array'],
    ['write','cfg.worker','whole_struct'],['writeRight','fixedIndex[]',undefined],
  ].sort());
});

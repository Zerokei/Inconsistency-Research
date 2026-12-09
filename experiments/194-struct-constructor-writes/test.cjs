'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {compile, root, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const legacy = require('../190-business-config-transfers/detector.cjs');
const {analyze} = require('./detector.cjs');
const {compileProject} = require('../192-business-config-project-ast/compile.cjs');

const fixture = `pragma solidity 0.8.25;
interface Service {
  function ping() external;
  function transfer(address to, uint256 amount) external returns (bool);
  function balanceOf(address a) external view returns (uint256);
}
contract Host {
  struct Settings { address first; uint rate; address second; address payee; }
  mapping(uint => Settings) private settings;
  function byName(address a, address b, address dest) external {
    settings[1] = Settings({second: a, payee: dest, rate: 4, first: b});
  }
  function positional(address a, address dest) external {
    settings[1] = Settings(address(1), 7, a, dest);
  }
  function differentKey(address a) external {
    settings[2] = Settings(a, 0, a, a);
  }
  function paymentOnly(address a) external {
    settings[1] = Settings(address(1), 0, address(2), a);
  }
  function use() external {
    Service(settings[1].first).transfer(settings[1].payee, 1);
    Service(settings[1].second).ping();
  }
}`;

test('bind positional and reordered named arguments to exact address members and call roles', () => {
  const raw = Buffer.from(fixture);
  const unit = sourceUnit({sha:sha(raw), businessTargets:['Host'], project:'fixture',
    cases:[], revisions:[], added:false, dependency_only:[]}, raw, compile('0.8.25', fixture), 'typed');
  const rows = analyze([unit]).B;
  assert.deepEqual(rows.map(r => [r.entry, r.field, r.origin]).sort(), [
    ['byName', 'settings[].first', 'p1'], ['byName', 'settings[].second', 'p0'],
    ['positional', 'settings[].second', 'p0'],
  ]);
  assert.ok(rows.every(r => r.writeForm === 'struct_constructor_member' && r.uses.some(u => u.kind === 'interface_call')));
});

test('GymVaultsBank initialization and its owner-gated setter use the same token as the ABI target', () => {
  const target = require('../192-business-config-project-ast/manifest.json').targets.find(t => t.contract === 'GymVaultsBank');
  const {units} = compileProject(target);
  const baseline = legacy.analyze(units);
  const result = analyze(units);
  assert.deepEqual(result.A, baseline.A);
  assert.deepEqual(result.B.filter(r => !r.writeForm), baseline.B);
  const added = result.B.filter(r => r.writeForm === 'struct_constructor_member');
  assert.deepEqual(added.map(r => [r.entry, r.writeLine, r.origin, r.status]), [
    ['initialize', 114, 'p1', 'candidate'], ['setRewardPoolInfo', 139, 'p0', 'caller_gate_review'],
  ]);
  for (const row of added) {
    assert.equal(row.field, 'rewardPoolInfo.rewardToken');
    assert.deepEqual(row.declaration, [target.source_sha256, 90]);
    assert.deepEqual(row.uses.map(u => [u.kind, u.line, u.source]), [
      ['interface_call', 381, target.source_sha256], ['interface_call', 700, target.source_sha256],
    ]);
  }
});

test('preserve the complete static results on all five 190 regression samples', () => {
  for (const sample of require('../190-business-config-transfers/manifest.json').samples) {
    const raw = fs.readFileSync(path.join(root, sample.path));
    assert.equal(sha(raw), sample.sha);
    const unit = sourceUnit({sha:sample.sha, project:sample.project, businessTargets:sample.production,
      cases:[], revisions:[], added:false, dependency_only:sample.target_scope?.dependency_only_sections || []},
    raw, compile(sample.version, raw.toString()), 'typed');
    assert.deepEqual(analyze([unit]), legacy.analyze([unit]), sample.path);
  }
});

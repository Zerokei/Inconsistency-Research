'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const {sha} = require('../73-smt-path-feasibility/ast.cjs');
const {compile, root, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {compileProject} = require('../192-business-config-project-ast/compile.cjs');
const previous = require('../194-struct-constructor-writes/detector.cjs');
const {analyze} = require('./detector.cjs');
const {replay} = require('./replay.cjs');

const fixture = `pragma solidity 0.8.25;
interface Service { function ping(address account) external; }
contract Reader {
  uint256 constant READ_KEY = 0x21;
  function readTarget() internal view returns (Service result) {
    assembly { result := sload(READ_KEY) }
  }
  function use() external { readTarget().ping(address(this)); }
}
contract Host is Reader {
  uint256 constant WRITE_KEY = 33;
  address owner;
  function configure(uint flag, bytes calldata packet) external {
    if (flag != 0) { store(packet); }
  }
  function store(bytes calldata packet) private {
    bytes memory payload = packet;
    (, address chosen, address unrelated) = abi.decode(payload, (uint, address, address));
    address target = chosen;
    assembly { sstore(WRITE_KEY, target) sstore(77, unrelated) }
  }
  function authorized(address value) external {
    require(msg.sender == owner); assembly { sstore(33, value) }
  }
  function overwritten(bytes memory packet) external {
    (address value,) = abi.decode(packet, (address, uint));
    value = address(17); assembly { sstore(33, value) }
  }
  function yulReassigned(address value) external {
    assembly { value := 17 } assembly { sstore(33, value) }
  }
  function overwrittenSlot(address value) external {
    assembly { sstore(33, value) sstore(33, 17) }
  }
  function dynamicSlot(uint key, address value) external { assembly { sstore(key, value) } }
  function fixedInput() external {
    bytes memory packet = abi.encode(address(5), uint(1));
    (address value,) = abi.decode(packet, (address, uint));
    assembly { sstore(33, value) }
  }
  function deadWriter(address value) private { assembly { sstore(33, value) } }
}
contract Payee {
  Service token;
  function set(address value) external { assembly { sstore(33, value) } }
  function payee() private view returns(address p) { assembly { p := sload(33) } }
  function use() external { token.ping(payee()); }
}
contract OtherInstance {
  function set(address value) external { assembly { sstore(33, value) } }
}
contract AmbiguousRead {
  function set(address value) external { assembly { sstore(33, value) } }
  function get(uint key) private view returns(Service s) { assembly { s := sload(key) } }
  function use(uint key) external { get(key).ping(address(this)); }
}
contract Indirect {
  function set(address value) external { assembly { sstore(33, value) } }
  function get() private view returns(Service s) { assembly { s := sload(33) } }
  function use() external { Service t = get(); assembly { t := 17 } t.ping(msg.sender); }
}
`;

let rows;
test.before(() => {
  const targets = ['Reader', 'Host', 'Payee', 'OtherInstance', 'AmbiguousRead', 'Indirect'];
  const tree = compile('0.8.25', fixture);
  assert.ok(tree);
  const unit = sourceUnit({sha:sha(fixture), project:'control', businessTargets:targets, cases:[], revisions:[]},
    Buffer.from(fixture), tree, 'typed');
  rows = analyze([unit]).B;
});

test('decoded component reaches an inherited ABI target through equal constant values and an internal writer', () => {
  const row = rows.find(r => r.entry === 'configure');
  assert.deepEqual([row.instance, row.writer, row.origin, row.decodeComponent, row.field, row.status],
    ['Host', 'store', 'p1', 2, 'WRITE_KEY', 'candidate']);
  assert.equal(BigInt(row.storageSlot), 33n);
  assert.deepEqual(row.uses.map(u => [u.kind, u.function, u.slotRead.getter]), [['interface_call', 'use', 'readTarget']]);
});

test('authorization is retained for a literal slot and a direct address parameter', () => {
  const row = rows.find(r => r.entry === 'authorized');
  assert.equal(row.status, 'caller_gate_review');
  assert.equal(row.origin, 'p0');
  assert.equal(row.decodeComponent, undefined);
});

test('no cross-host, wrong-slot, recipient-only, dynamic, killed or unreachable matches', () => {
  assert.deepEqual(rows.map(r => [r.instance, r.entry]).sort(), [['Host', 'authorized'], ['Host', 'configure']]);
});

test('archived #88 recovers the init entry and the registered receiver evidence', () => {
  const manifest = require('./manifest.json');
  for (const [file, digest] of Object.entries(manifest.sha256))
    assert.equal(sha(fs.readFileSync(path.resolve(__dirname, file))), digest, file);
  const snapshot = fs.readFileSync(path.resolve(__dirname, manifest.registry_snapshot));
  assert.equal(sha(require('node:zlib').gunzipSync(snapshot)), manifest.registry_sha256);
  const result = replay();
  assert.deepEqual(result, require('./static-results.json'));
  assert.equal(result.previousEntries, 0);
  const target = result.rows.filter(r => r.instance === 'HolographOperator' && r.entryLine === 6576
    && r.field === '_utilityTokenSlot');
  assert.equal(target.length, 1);
  const [row] = target;
  assert.deepEqual([row.status, row.origin, row.decodeComponent, row.decodeLine, row.writeLine],
    ['candidate', 'p0', 5, 6578, 6588]);
  for (const line of [7175, 7225]) {
    const use = row.uses.find(u => u.line === line);
    assert.equal(use.kind, 'interface_call');
    assert.deepEqual(use.slotRead, {getter:'_utilityToken', source:result.source, line:7441});
  }
});

test('the normal static front delivers the recovered entry with cited source lines', () => {
  const {execFileSync} = require('node:child_process');
  const units = require('../183-business-config-corpus/units.json');
  const index = units.findIndex(u => u.path === require('./manifest.json').sample.path);
  const output = execFileSync(process.execPath, [path.join(__dirname, 'front.cjs'), String(index), String(index+1)],
    {maxBuffer:32 * 1024 * 1024});
  const entries = JSON.parse(output);
  assert.equal(entries.length, require('./static-results.json').currentEntries);
  const {record, packet} = entries.find(x => x.record.instance === 'HolographOperator' && x.record.entry === 'init');
  assert.deepEqual(packet.observations.fields, record.evidence);
  const field = record.evidence.find(e => e.field === '_utilityTokenSlot');
  assert.equal(field.decodeComponent, 5);
  const lines = new Set(packet.documents.flatMap(doc => doc.lines.map(line => parseInt(line, 10))));
  for (const line of [field.declaration[1], field.decodeLine, field.write, ...field.uses.flatMap(u => [u.line, u.slotRead.line])])
    assert.ok(lines.has(line), 'missing source line ' + line);
});

test('previous output is retained on GymVaultsBank and the five transfer regression samples', () => {
  const gym = require('../192-business-config-project-ast/manifest.json').targets.find(t => t.contract === 'GymVaultsBank');
  const batches = [compileProject(gym).units];
  for (const sample of require('../190-business-config-transfers/manifest.json').samples) {
    const raw = fs.readFileSync(path.join(root, sample.path));
    assert.equal(sha(raw), sample.sha);
    batches.push([sourceUnit({...sample, businessTargets:sample.production, cases:[], revisions:[]},
      raw, compile(sample.version, raw.toString()), 'typed')]);
  }
  for (const units of batches) assert.deepEqual(analyze(units), previous.analyze(units));
});

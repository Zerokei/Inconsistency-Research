'use strict';
const test = require('node:test'),
  assert = require('node:assert/strict');
const { compile, sourceUnit } = require('./source.cjs');
const { sha } = require('../73-smt-path-feasibility/ast.cjs');
const { analyzeProject } = require('./detector.cjs');
function check(source, version = '0.8.25') {
  const code = 'pragma solidity ' + version + ';\n' + source,
    ast = compile(version, code);
  assert.ok(ast, 'fixture did not compile');
  return analyzeProject([
    sourceUnit(
      {
        sha: sha(code),
        project: 'fixture',
        cases: ['fixture'],
        revisions: [],
        added: false,
        dependency_only: [],
      },
      Buffer.from(code),
      ast,
      'typed'
    ),
  ]);
}
const rows = (result, name, role) =>
  result.hits.filter((h) => h.entryName === name && (!role || h.roleName === role));
const states = (result, name, role) =>
  [...new Set(rows(result, name, role).map((h) => h.status))].sort();
test('a conversion has no callee; a new expression has its own storage and sender', () => {
  const res = check(
    'contract Child {address key;uint total;constructor(address k){key=k;}function use() public {require(msg.sender==key);++total;}} contract Factory {address key;uint total;constructor(address k){key=k;}function use() public {require(msg.sender==key);++total;}function convert(uint160 a) external pure returns(address){return address(a);}function make(address a) external {new Child(a);}function clear() external {key=address(0);} }'
  );
  assert.deepEqual(rows(res, 'convert'), []);
  assert.deepEqual(rows(res, 'clear'), []);
  assert.deepEqual(states(res, 'make'), ['initial_configuration']);
  assert.equal(rows(res, 'make')[0].roleContract, 'Child');
  assert.equal(res.edges.filter((e) => e.kind === 'create').length, 1);
});
test('a constructor can write into an existing receiver; the constructor caller is the factory', () => {
  const res = check(
    'contract Existing {address gate;uint n;function set(address a) public {gate=a;}function use() public {require(msg.sender==gate);++n;}} contract Child {address own;uint n;constructor(Existing e,address a){own=msg.sender;e.set(a);}function use() public {require(msg.sender==own);++n;}} contract Factory {function make(Existing e,address a) external {new Child(e,a);}}'
  );
  assert.deepEqual(states(res, 'make', 'own'), []);
  const [h] = rows(res, 'make', 'gate');
  assert.equal(h.status, 'conditional_receiver');
  assert.equal(h.instance, 'input0');
  assert.equal(h.valueSource, 'input1');
  assert.deepEqual(
    h.trace.map((x) => x.kind),
    ['create', 'external']
  );
  assert.notEqual(h.trace[0].storage, h.instance);
});
test('inherited constructor argument and same-instance external calls preserve the input', () => {
  const res = check(
    'contract Base {address key;uint n;constructor(address x){key=x;}function act() public {require(key==msg.sender);n++;}} contract Sub is Base{constructor(address y) Base(y){}} contract Factory {function make(address y) public {new Sub(y);}}'
  );
  assert.deepEqual(states(res, 'make', 'key'), ['initial_configuration']);
  const self = check(
    'contract Local {address q;uint n;function use() public {require(msg.sender==q);n++;} function bridge(address a) public {this.set(a);} function set(address a) public {q=a;}}'
  );
  assert.deepEqual(states(self, 'bridge', 'q'), ['review']);
});
test('view must revert to gate the caller; an optional or ignored check does not', () => {
  const res = check(
    'contract A {address k;uint n;modifier gate(){check();_;}function check() internal view {require(msg.sender==k);}function ok() internal view returns(bool){return msg.sender==k;}function good(address a) public gate {k=a;}function bad(address a) public {ok();k=a;}function sometimes(bool enable,address a) public {if(enable)check();k=a;}function post(address a) public {k=a;check();}}'
  );
  assert.deepEqual(states(res, 'good'), ['incumbent']);
  for (const n of ['bad', 'sometimes', 'post']) assert.deepEqual(states(res, n), ['review']);
});
test('closed nomination and writable nomination produce different evidence; names carry no weight', () => {
  for (const [a, b] of [
    ['n', 'r'],
    ['sky', 'sea'],
  ]) {
    const body =
      'contract A {address ' +
      a +
      ';address ' +
      b +
      ';uint v;function use() public {require(msg.sender==' +
      a +
      ');v++;}function propose(address v_) public {require(msg.sender==' +
      a +
      ');' +
      b +
      '=v_;}function take() public {require(msg.sender==' +
      b +
      ');delete ' +
      b +
      ';' +
      a +
      '=msg.sender;} }';
    const res = check(body);
    assert.deepEqual(states(res, 'propose'), ['nominate']);
    assert.deepEqual(states(res, 'take'), ['accept']);
    const open = check(body.replace('require(msg.sender==' + a + ');' + b + '=v_;', b + '=v_;'));
    assert.deepEqual(states(open, 'take'), ['open_upstream_gate']);
  }
});
test('once per instance and originally vacant are distinct properties', () => {
  const make = (ctor) =>
    check(
      'contract A {address key;bool used;uint n;' +
        ctor +
        'function setup(address a) external {require(!used);used=true;key=a;}function act() public {require(msg.sender==key);n++;}}'
    );
  const first = make('');
  assert.deepEqual(states(first, 'setup'), ['initial_configuration']);
  const previouslyLive = make('constructor(){key=msg.sender;}');
  assert.deepEqual(states(previouslyLive, 'setup'), ['review']);
  assert.equal(rows(previouslyLive, 'setup')[0].phase.kind, 'one_shot_prior_unknown');
});
test('legacy compiler distinguishes the real constructor and ordinary named public function', () => {
  const res = check(
    'contract Legacy {address public key;uint n;function Legacy() public {key=msg.sender;}function LegaCy() public {key=msg.sender;}function use() public {require(msg.sender==key);n++;}}',
    '0.4.24'
  );
  assert.deepEqual(states(res, 'LegaCy'), ['review']);
  assert.deepEqual(states(res, 'Legacy'), []);
});
test('membership checked on the caller and fixed-slot assembly are recognized', () => {
  const res = check(
    'contract A{address k;mapping(address=>uint) auth;uint n;function use() public {require(msg.sender==k);n++;}function grant(address v) public {require(auth[msg.sender]==1);k=v;}function guarded(address v) public {assembly {if iszero(eq(caller(),sload(13))) {revert(0,0)}}k=v;}function conditional(bool b,address v) public {if(b){assembly {if iszero(eq(caller(),sload(13))){revert(0,0)}}}k=v;}}'
  );
  assert.deepEqual(states(res, 'grant'), ['membership_gate']);
  assert.deepEqual(states(res, 'guarded'), ['fixed_slot_gate']);
  assert.deepEqual(states(res, 'conditional'), ['review']);
});
test('same slot declaration across sibling contracts requires a realizable common storage instance', () => {
  const res = check(
    'contract B {address internal gate;} contract Left is B {uint n;function use() public {require(msg.sender==gate);n++;}} contract Right is B {function set(address a) public {gate=a;}}'
  );
  assert.deepEqual(rows(res, 'set'), []);
});
test('runtime writes after creation still qualify when the role was established during construction', () => {
  const res = check(
    'contract Child{address k;uint n;constructor(){k=msg.sender;}function change(address x) public {k=x;}function use() public {require(k==msg.sender);n++;}}contract F{function make(address a) public {Child c=new Child();c.change(a);}}'
  );
  const [write] = rows(res, 'make', 'k');
  assert.equal(write.status, 'review');
  assert.equal(write.trace.at(-1).kind, 'external');
});
test('runtime bytecode on a contract under construction is unavailable via an external self-call', () => {
  const res = check(
    'contract C {address key;uint n;constructor(address a){this.accept(a);}function accept(address a) public {key=a;}function use() public {require(msg.sender==key);n++;}} contract F {function make(address a) public {new C(a);}}'
  );
  assert.deepEqual(rows(res, 'make'), []);
  assert.deepEqual(states(res, 'accept'), ['review']);
});
test('writing a credential before testing it cannot establish prior authority', () => {
  const res = check(
    'contract A{address key;uint n;mapping(address=>uint) s;function use() public{require(msg.sender==key);n++;}function gate(address a) internal {require(s[msg.sender]==1);key=a;}function change(address a) public {s[msg.sender]=1;gate(a);}function direct(address a) public {s[msg.sender]=1;require(s[msg.sender]==1);key=a;}}'
  );
  for (const n of ['direct', 'change']) assert.deepEqual(states(res, n, 'key'), ['review']);
});
test('a caller-selected membership class or one-shot flag with another writer keeps a review path', () => {
  const res = check(
    'contract A{address k;uint n;bool flag;mapping(uint=>mapping(address=>bool)) m;function use() public {require(msg.sender==k);n++;}function select(uint class_,address a) external {require(m[class_][msg.sender]);k=a;}function seed(address a,address b) external {(k,k)=(a,b);}function single(address a) public {require(!flag);flag=true;k=a;}}'
  );
  assert.deepEqual(states(res, 'select'), ['review']);
  assert.deepEqual(states(res, 'single'), ['review']);
});

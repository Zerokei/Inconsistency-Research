'use strict';

const test = require('node:test'),
  assert = require('node:assert/strict');
const { Source, sha, compiler } = require('./ast.cjs');
const { Projection } = require('./slice.cjs');
const { check } = require('./check.cjs');
const budget = require('./manifest.json').budget;

const contents = `// SPDX-License-Identifier: MIT
pragma solidity 0.8.25;
// Non-ASCII source coordinates: 测试 📖
contract Checks {
  struct Pair { address left; address right; address picked; bytes note; }
  function fixedRoute(address x,address y) external { /*f*/route(Pair(x,y,y,"")); }
  function supplied(Pair memory p) external { /*s*/route(p); }
  function route(Pair memory p) internal {
    if(p.picked==p.left) {
      if(p.note.length>0) address(this)./*left*/call("");
    } else if(p.picked==p.right) {
      address(this)./*right*/call("");
    } else { address(this)./*third*/call(""); }
  }
  function input(bool keep) external { /*start*/step(0,keep); }
  function step(uint n,bool keep) internal {
    if(keep) { address(this)./*early*/call(""); return; }
    if(n>0) address(this)./*constant*/call("");
    if(keep) address(this)./*pastReturn*/call("");
  }
  function joined(bool choice) external {
    uint x=0;
    if(choice) x=1;
    if(x!=0) address(this)./*join*/call("");
  }
  function advance(Pair memory p) internal pure {p.picked=p.left;}
  function mutation(address x,address y) external {
    Pair memory p=Pair(x,y,y,"");
    advance(p);
    if(p.picked!=y) address(this)./*afterMutation*/call("");
  }
  function choose(uint8 x) external {
    uint256 wide=uint256(x)+256;
    if(uint8(wide)==x) address(this)./*cast*/call("");
  }
  function named(address x,address y) external { /*swap*/eq({b:x,a:y}); }
  function eq(address a,address b) internal {
    if(a!=b) address(this)./*namedLeaf*/call("");
  }
  function repeat(bool change) external {
    uint n;
    for(uint i=0;i<2;i++){ if(n>0) address(this)./*loop*/call(""); if(change) n=1; }
  }
  function pick(Pair memory p) internal view returns(Checks) { p.picked=p.right; return this; }
  function computed(address x,address y) external {
    Pair memory p=Pair(x,y,x,"");
    pick(p)./*computed*/observe(p.picked,x);
  }
  function observe(address observed,address initial) external {
    if(observed!=initial) address(this)./*possible*/call("");
  }
}`;
const comp = compiler('0.8.25');
const res = JSON.parse(
  comp.compile(
    JSON.stringify({
      language: 'Solidity',
      sources: { 'Test.sol': { content: contents } },
      settings: { outputSelection: { '*': { '': ['ast'] } } },
    })
  )
);
assert.ok(!res.errors?.some((e) => e.severity === 'error'), JSON.stringify(res.errors));
const ctx = new Source(contents, res.sources['Test.sol'].ast, sha(contents), '0.8.25');
function run(list) {
  const spots = list.map(([fn, label], i) => {
    const comment = '/*' + label + '*/',
      index = contents.indexOf(comment) + comment.length;
    assert.ok(index >= comment.length);
    const prefix = contents.slice(0, index);
    const frame = {
      source_sha256: ctx.sha,
      declaration: 'Checks',
      function: fn + '()',
      start_offset: Array.from(prefix).length,
      line: prefix.split('\n').length,
    };
    return ctx.locate(frame, i === list.length - 1);
  });
  const slice = new Projection().path(spots);
  return { slice, answer: check(slice, budget) };
}
test('fixed member bindings close impossible alternatives but keep compatible branches', () => {
  for (const [label, expected] of [
    ['left', 'infeasible'],
    ['third', 'infeasible'],
    ['right', 'locally_consistent'],
  ]) {
    assert.equal(
      run([
        ['fixedRoute', 'f'],
        ['route', label],
      ]).answer.status,
      expected
    );
  }
  assert.equal(
    run([
      ['supplied', 's'],
      ['route', 'third'],
    ]).answer.status,
    'locally_consistent'
  );
});
test('constant forwarding and preceding returns constrain only the chosen path', () => {
  for (const [label, expected] of [
    ['constant', 'infeasible'],
    ['pastReturn', 'infeasible'],
    ['early', 'locally_consistent'],
  ]) {
    assert.equal(
      run([
        ['input', 'start'],
        ['step', label],
      ]).answer.status,
      expected
    );
  }
});
test('joins, memory mutations, narrowing casts and loops conservatively retain paths', () => {
  for (const [fn, label] of [
    ['joined', 'join'],
    ['mutation', 'afterMutation'],
    ['choose', 'cast'],
    ['repeat', 'loop'],
  ])
    assert.notEqual(run([[fn, label]]).answer.status, 'infeasible');
});
test('named calls follow the declaration order and exact byte offsets after Unicode', () => {
  const { slice, answer } = run([
    ['named', 'swap'],
    ['eq', 'namedLeaf'],
  ]);
  assert.deepEqual(
    slice.frames[0].arguments.map((a) => [a.formal, a.actual]),
    [
      ['a', 'y'],
      ['b', 'x'],
    ]
  );
  assert.equal(answer.status, 'locally_consistent');
});
test('a computed receiver may change memory before arguments are evaluated', () => {
  const { slice, answer } = run([
    ['computed', 'computed'],
    ['observe', 'possible'],
  ]);
  assert.notEqual(answer.status, 'infeasible');
  assert.ok(slice.frames[0].arguments.every((a) => !a.bound));
});
test('conditional dispatch ties the precise caller site to one implementation and early return', () => {
  const a =
    'pragma solidity 0.8.25;\ninterface I {function forward(bool b,uint n) external;}\ncontract A {function run(I r,bool b) external {if(b){r./*edge*/forward(b,0);}}}';
  const b =
    'pragma solidity 0.8.25;\ncontract B {function forward(bool flag,uint size) external {if(flag){address(this)./*ok*/call("");return;} if(size==0) address(this)./*no*/call("");}}';
  const units = { 'A.sol': { content: a }, 'B.sol': { content: b } };
  const compiled = JSON.parse(
    comp.compile(
      JSON.stringify({
        language: 'Solidity',
        sources: units,
        settings: { outputSelection: { '*': { '': ['ast'] } } },
      })
    )
  );
  const ca = new Source(a, compiled.sources['A.sol'].ast, sha(a), '0.8.25'),
    cb = new Source(b, compiled.sources['B.sol'].ast, sha(b), '0.8.25');
  const loc = (c, owner, fn, label, terminal, extra = {}) => {
    const marker = '/*' + label + '*/',
      start = c.text.indexOf(marker) + marker.length;
    return c.locate(
      {
        source_sha256: c.sha,
        declaration: owner,
        function: fn + '()',
        line: 2,
        start_offset: start,
        ...extra,
      },
      terminal
    );
  };
  const dispatch = {
    binding: 'conditional_abi_match',
    implementation_declaration: 'B',
    implementation_line: 2,
    implementation_source: cb.sha,
  };
  const edge = loc(ca, 'A', 'run', 'edge', false, { dispatch });
  for (const [label, verdict] of [
    ['ok', 'locally_consistent'],
    ['no', 'infeasible'],
  ]) {
    const target = loc(cb, 'B', 'forward', label, true);
    assert.equal(check(new Projection().path([edge, target]), budget).status, verdict);
    const wrong = loc(ca, 'A', 'run', 'edge', false, {
      dispatch: { ...dispatch, implementation_source: 'other' },
    });
    assert.throws(() => new Projection().path([wrong, target]), /unresolved_interface_binding/);
  }
});
test('NatSpec hyperlinks do not split a flattened source unit', () => {
  const { segments } = require('./ast.cjs');
  const text =
    '// lib/pkg/src/One.sol\n/// @author X (https://example.org/src/One.sol)\ncontract One {}\n// src/Next.sol\ncontract Next {}';
  const parts = segments(text);
  assert.deepEqual(
    parts.map((p) => p.name),
    ['lib/pkg/src/One.sol', 'src/Next.sol']
  );
  assert.ok(parts[0].content.includes('contract One'));
});

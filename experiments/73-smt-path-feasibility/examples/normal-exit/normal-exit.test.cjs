'use strict';

// From the repository root: node --test experiments/73-smt-path-feasibility/examples/normal-exit/normal-exit.test.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { test } = require('node:test');
const { compiler, walk, span } = require('../../ast.cjs');
const { runtime, budget } = require('../../manifest.json');

test('observe the selected path on normal return from A', async (t) => {
  const filename = 'NormalExit.sol';
  const source = fs.readFileSync(path.join(__dirname, filename), 'utf8');
  const observer = 'ObserveNormalExit';
  const input = {
    language: 'Solidity',
    sources: { [filename]: { content: source } },
    settings: {
      modelChecker: {
        engine: 'chc',
        solvers: ['smtlib2'],
        contracts: { [filename]: [observer] },
        targets: ['assert'],
        extCalls: 'trusted', // The two concrete receivers are created by these constructors.
        timeout: budget.smt_timeout_ms,
        showProvedSafe: true,
        showUnproved: true,
        showUnsupported: true,
      },
      outputSelection: { '*': { '': ['ast'], '*': ['abi'] } },
    },
  };
  const z3 = spawnSync('z3', ['-version'], { encoding: 'utf8' });
  assert.equal(z3.stdout?.split(' ')[2], runtime.z3);
  let queries = 0;
  const output = JSON.parse(
    compiler(runtime.backend_solc).compile(JSON.stringify(input), {
      smtSolver(query) {
        queries++;
        const result = spawnSync('z3', ['-in', '-smt2', '-T:' + Math.ceil(budget.smt_timeout_ms / 1000)], {
          input: query,
          encoding: 'utf8',
          timeout: budget.z3_process_timeout_ms,
          maxBuffer: 8 * 1024 * 1024,
        });
        assert.ifError(result.error);
        assert.equal(result.status, 0);
        assert.match(result.stdout, /^(sat|unsat)(\s|$)/);
        assert.doesNotMatch(result.stdout, /\(error/);
        return { contents: result.stdout };
      },
    })
  );
  const diagnostics = output.errors || [];
  assert.ok(queries > 0);
  assert.deepEqual(
    diagnostics.filter(
      (e) => e.severity === 'error' || /unsupported|not (yet )?supported|only supported/i.test(e.message)
    ),
    []
  );
  const observerAST = output.sources[filename].ast.nodes.find((n) => n.name === observer);
  const methods = observerAST.nodes.filter(
    (n) => n.nodeType === 'FunctionDefinition' && n.kind === 'function'
  );
  const expected = {
    completePath: 'counterexample',
    aRevertsAfterItsReturnStatement: 'proved',
    bRevertsAfterC: 'proved',
    caughtCDoesNotCompleteThePath: 'proved',
    aCanReturnDespiteCaughtC: 'counterexample',
    anotherCallsite: 'proved',
    anotherBranchInsideC: 'proved',
  };
  assert.deepEqual(methods.map((n) => n.name).sort(), Object.keys(expected).sort());
  for (const method of methods) {
    await t.test(method.name, () => {
      const assertions = [...walk(method.body)].filter(
        (n) => n.nodeType === 'FunctionCall' && n.expression.name === 'assert'
      );
      assert.equal(assertions.length, 1);
      const [start] = span(assertions[0]);
      const atSite = diagnostics.filter(
        (e) => e.sourceLocation?.file === filename && e.sourceLocation.start === start
      );
      assert.equal(atSite.length, 1);
      const message = atSite[0].message.split('\n')[0];
      assert.equal(
        message,
        expected[method.name] === 'proved'
          ? 'CHC: Assertion violation check is safe!'
          : 'CHC: Assertion violation happens here.'
      );
    });
  }
});

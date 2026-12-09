'use strict';

const { spawnSync } = require('node:child_process');
const { compiler, sha } = require('./73-ast.cjs');

function harness(slice) {
  const args = slice.symbols.map((s) => s.type + ' ' + s.name).join(', ');
  return [
    '// SPDX-License-Identifier: MIT',
    'pragma solidity 0.8.25;',
    'contract PathCondition {',
    '  function check(' + args + ') external pure {',
    ...slice.terms.map((t) => '    require(' + t + ');'),
    '    assert(false);',
    '  }',
    '}',
  ].join('\n');
}
function check(slice, budget) {
  const source = harness(slice),
    target = source.indexOf('assert(false)');
  const result = {
    status: 'unknown',
    reason: null,
    local_model: null,
    harness_sha256: sha(source),
    queries: 0,
    z3_ms: 0,
  };
  if (slice.symbols.length > budget.max_symbols_per_query) return { ...result, reason: 'symbol_budget' };
  const input = {
    language: 'Solidity',
    sources: { 'Slice.sol': { content: source } },
    settings: {
      modelChecker: {
        engine: 'chc',
        solvers: ['smtlib2'],
        targets: ['assert'],
        timeout: budget.smt_timeout_ms,
        contracts: { 'Slice.sol': ['PathCondition'] },
        showProvedSafe: true,
        showUnproved: true,
        showUnsupported: true,
      },
      outputSelection: { '*': { '*': ['abi'] } },
    },
  };
  let failure = null;
  const backend = compiler('0.8.25');
  let out;
  try {
    out = JSON.parse(
      backend.compile(JSON.stringify(input), {
        smtSolver(query) {
          result.queries++;
          const start = performance.now();
          const p = spawnSync('z3', ['-in', '-smt2', '-T:' + Math.ceil(budget.smt_timeout_ms / 1000)], {
            input: query,
            encoding: 'utf8',
            maxBuffer: 8 * 1024 * 1024,
            timeout: budget.z3_process_timeout_ms,
          });
          result.z3_ms += performance.now() - start;
          const answer = p.stdout?.trim() || '';
          if (
            p.error ||
            p.status !== 0 ||
            !/^(sat|unsat)(\s|$)/.test(answer) ||
            answer.includes('(error')
          ) {
            failure =
              !p.error && answer.startsWith('unknown')
                ? 'solver_unknown'
                : p.error?.code === 'ETIMEDOUT' || answer === 'timeout'
                  ? 'solver_timeout'
                  : 'solver_error';
            return { error: failure };
          }
          // Do not retain models, calldata or example executions.
          return { contents: p.stdout };
        },
      })
    );
  } catch (e) {
    return { ...result, reason: 'checker_exception', detail: String(e.message).slice(0, 240) };
  }
  const errors = out.errors || [];
  if (
    failure ||
    !result.queries ||
    errors.some((e) => e.severity === 'error' || /not (yet )?supported|not implemented/i.test(e.message))
  ) {
    return { ...result, reason: failure || 'checker_diagnostic' };
  }
  const diagnostics = errors.filter(
    (e) => e.sourceLocation?.file === 'Slice.sol' && e.sourceLocation.start === target
  );
  const safe = diagnostics.some((e) => /^CHC: Assertion violation check is safe!/.test(e.message));
  const possible = diagnostics.some((e) => /^CHC: Assertion violation happens here\./.test(e.message));
  if (diagnostics.length !== 1 || safe === possible) return { ...result, reason: 'checker_inconclusive' };
  if (safe)
    return {
      ...result,
      status: 'infeasible',
      local_model: 'inconsistent',
      reason: 'explicit_assertion_proof',
    };
  if (!slice.terms.length) return { ...result, local_model: 'consistent', reason: 'no_represented_guard' };
  return {
    ...result,
    status: 'locally_consistent',
    local_model: 'consistent',
    reason: 'compatible_necessary_conditions',
  };
}
module.exports = { harness, check };

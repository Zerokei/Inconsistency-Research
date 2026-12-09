// Run the same observation on two source-bound eligibility models, entirely offline.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync, spawnSync } = require('node:child_process');
const { gunzipSync } = require('node:zlib');

const root = path.resolve(__dirname, '../..');
const plan = JSON.parse(fs.readFileSync(path.join(__dirname, 'manifest.json')));
const refinement = JSON.parse(fs.readFileSync(path.join(__dirname, 'refinement.json')));
const compilerPath = process.env.PAIR_SOLCJS || path.join(root,
  'experiments/17-generic-expansion-validation/environment/solcjs/node_modules/solc-0-8-25');
const solc = require(path.resolve(compilerPath));
const hash = value => crypto.createHash('sha256').update(value).digest('hex');
const read = relative => fs.readFileSync(path.join(root, relative));
const timeout = plan.budget.solver_timeout_seconds_each * 1000;

function frozenSource(sample, queue) {
  const pair = queue[sample.pair - 1];
  assert.ok(pair.cases.includes(sample.id));
  for (const key of ['contract', 'a', 'b']) assert.equal(pair[key], sample[key]);
  assert.equal(pair.locations.a[0], sample.source);
  const data = read(sample.source);
  assert.equal(hash(data), sample.sha256);
  const lines = data.toString().split('\n');
  return (first, last = first) => lines.slice(first - 1, last).join('\n');
}

// One distinguished market. Enrollment is monotone and an expiry write
// requires membership. Dropping unrelated restrictions overapproximates writes.
function wildcat(lines, arm) {
  const constructor = arm === 'arbitrary-state'
    ? 'constructor(bool p, uint128 expiry) { controlled = p; tmp.expiry = expiry; }' : '';
  return `
    ${lines(13, 16)}
    TemporaryReserveRatio private tmp;
    bool private controlled;
    ${constructor}
    function enroll() external { controlled = true; } // source 357, EnumerableSet.add
    function record() external {
      require(controlled); // source 87–92, 471
      ${lines(484)}
    }
    function clear() external { delete tmp; } // source 500, relaxed preconditions
    function observe(address) external view {
      ${lines(492)} return; }
      ${lines(495)} return; }
      assert(${arm === 'eligible-control' ? '!controlled' : 'controlled'});
    }`;
}

// Use the production governance writer bodies, including router checks and
// bookkeeping. The observer reads the two original predicates for a single token.
function maia(lines, arm) {
  const declarations = [994, 995, 997, 998, 1010, 1012, 1016, 1110, 1144, 1147,
    1150, 1156, 1161, 1164, 1167, 1176, 1181].map(n => lines(n)).join('\n');
  const constructor = arm === 'arbitrary-state'
    ? `constructor(address token, bool p, bool q) {
         coreBranchRouterAddress = msg.sender;
         isStrategyToken[token] = p;
         isPortStrategy[msg.sender][token] = q;
       }` : 'constructor() { coreBranchRouterAddress = msg.sender; }';
  return `
    ${declarations}
    ${constructor}
    ${lines(1487, 1490)}
    ${lines(1421, 1429)}
    ${lines(1432, 1436)}
    ${lines(1439, 1450)}
    ${arm === 'registered-only' ? '' : lines(1453, 1457)}
    function observe(address _token) external view {
      if (!isPortStrategy[msg.sender][_token]) return;
      assert(${arm === 'eligible-control' ? '!' : ''}isStrategyToken[_token]);
    }`;
}

// For a fixed key, changes to any other key are stuttering steps. Each
// function below denotes a projected update by an eligible writer. Caller
// identities, bookkeeping and expiry arithmetic are outside this abstraction.
function eligibilityProjection(sample, arm) {
  const market = sample.contract === 'WildcatMarketController';
  const updates = [
    'function enroll() external { eligible = true; }',
    'function create() external { require(eligible); prerequisite = true; }',
  ];
  if (market) {
    updates.push('function clear() external { prerequisite = false; }');
  } else {
    updates.push('function toggleEligibility() external { eligible = !eligible; }');
    if (arm !== 'registered-only') {
      updates.push('function toggleRegistration() external { prerequisite = !prerequisite; }');
    }
  }
  const constructor = arm === 'arbitrary-state'
    ? 'constructor(bool p, bool q) { eligible = p; prerequisite = q; }' : '';
  return `
    bool private eligible;
    bool private prerequisite;
    ${constructor}
    ${updates.join('\n')}
    function observe() external view {
      if (!prerequisite) return;
      assert(${arm === 'eligible-control' ? '!' : ''}eligible);
    }`;
}

function check(source) {
  const settings = {
    modelChecker: { engine: 'chc', solvers: ['smtlib2'], targets: ['assert'], timeout,
      showProvedSafe: true, showUnproved: true, showUnsupported: true },
    outputSelection: { '*': { '*': ['abi'] } }
  };
  const input = { language: 'Solidity', sources: { 'Projection.sol': { content: source } }, settings };
  const compile = () => {
    const output = JSON.parse(solc.compile(JSON.stringify(input)));
    for (const d of output.errors || []) {
      if (d.severity === 'error') throw new Error(d.formattedMessage);
    }
    return output;
  };
  const queries = Object.entries(compile().auxiliaryInputRequested?.smtlib2queries || {});
  assert.equal(queries.length, 1, 'expected one solver query for one assertion');
  const [[id, query]] = queries;
  const reply = spawnSync('z3', ['-in', '-smt2'], { input: query, encoding: 'utf8', timeout });
  if (reply.error && reply.error.code !== 'ETIMEDOUT') throw reply.error;
  let answer = reply.stdout?.trim();
  if (reply.error?.code === 'ETIMEDOUT' || answer === 'timeout') answer = 'unknown';
  else {
    assert.equal(reply.status, 0, reply.stderr);
    assert.match(answer, /^(sat|unsat|unknown)$/);
  }
  // Solidity generates a Horn satisfiability problem. Its diagnostic gives the
  // assertion meaning; raw SMT-LIB "sat" alone does not mean a reachable state.
  input.auxiliaryInput = { smtlib2responses: { [id]: answer + '\n' } };
  const output = compile();
  const diagnostics = (output.errors || []).map(d => ({ code: d.errorCode, message: d.message }));
  // solc 0.8.25 assigns 6328 both to "happens" and to "might happen".
  const proved = answer === 'sat' && diagnostics.some(d => d.code === '9576');
  const violated = answer === 'unsat' && diagnostics.some(
    d => d.code === '6328' && d.message === 'CHC: Assertion violation happens here.');
  const outcome = proved ? 'unreachable' : violated ? 'reachable' : 'unknown';
  return { outcome, diagnostics, query_sha256: hash(query), solver_reply: answer };
}

function run(stage) {
  assert.equal(hash(gunzipSync(read(plan.registry))), plan.registry_sha256_uncompressed);
  const queue = read(plan.queue);
  assert.equal(hash(queue), plan.queue_sha256);
  assert.equal(hash(fs.readFileSync(path.join(compilerPath, 'soljson.js'))), plan.soljson_sha256);
  const z3 = execFileSync('z3', ['--version'], { encoding: 'utf8' }).trim();
  assert.match(z3, /^Z3 version 4\.15\.1\b/);
  const outputs = [];
  for (const sample of plan.cases) {
    const lines = frozenSource(sample, JSON.parse(queue));
    const project = sample.contract === 'BranchPort' ? maia : wildcat;
    const arms = ['arbitrary-state', 'source-history', 'eligible-control'];
    if (sample.contract === 'BranchPort') arms.push('registered-only');
    for (const arm of arms) {
      const body = stage === 'eligibility' ? eligibilityProjection(sample, arm) : project(lines, arm);
      const source = '// SPDX-License-Identifier: UNLICENSED\npragma solidity 0.8.25;\ncontract Projection {\n'
        + body + '\n}\n';
      const result = check(source);
      outputs.push({ pair: sample.pair, arm, model_sha256: hash(source), ...result });
      console.error(`pair ${sample.pair}, ${arm}: ${result.outcome}`);
    }
  }
  assert.equal(outputs.length, stage === 'eligibility' ? refinement.budget.assertions : plan.budget.assertions);
  return { manifest_sha256: hash(fs.readFileSync(path.join(__dirname, 'manifest.json'))),
    refinement_sha256: hash(fs.readFileSync(path.join(__dirname, 'refinement.json'))),
    runner_sha256: hash(fs.readFileSync(__filename)), stage, solc: solc.version(), z3, outputs };
}

const mode = process.argv[2];
assert.ok(['run', 'verify'].includes(mode), 'use run (JSON to stdout) or verify (read-only replay)');
const stage = process.argv[3];
assert.ok(['source', 'eligibility'].includes(stage), 'choose source or eligibility');
const result = run(stage);
if (mode === 'verify') {
  assert.deepEqual(result, JSON.parse(fs.readFileSync(path.join(__dirname, 'results-' + stage + '.json'))));
  console.log('Frozen solver results verified.');
} else {
  console.log(JSON.stringify(result, null, 2));
}

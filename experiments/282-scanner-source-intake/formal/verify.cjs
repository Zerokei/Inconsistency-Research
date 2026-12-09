'use strict';

const fs = require('node:fs');
const {compile} = require('../../../Scanner/scanner/compiler.cjs');
const {compiler} = require('../../73-smt-path-feasibility/ast.cjs');

const requests = JSON.parse(fs.readFileSync(0, 'utf8'));
const results = requests.map(plan => {
  const {case_id, bundle_id} = plan;
  const solc = compiler(plan.compiler.split('+')[0]);
  const version = solc.version();
  if (plan.compiler.includes('+') && version !== plan.compiler) {
    throw new Error(`Compiler version changed for ${case_id}: ${version}`);
  }
  const result = compile(plan.units, plan.settings, solc);
  if (result.errors) return {case_id, bundle_id, compiler: version, errors: result.errors};
  const production = Object.fromEntries(result.units.filter(u => u.businessTargets.length)
    .map(u => [u.path, u.businessTargets]));
  return {case_id, bundle_id, compiler: version, typed_ast_count: result.units.length, production};
});
process.stdout.write(JSON.stringify(results));

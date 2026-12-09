'use strict';

const fs = require('node:fs');
const {compiler, selectVersion, sha, walk} = require('../73-smt-path-feasibility/ast.cjs');
const {compile, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {extract} = require('../218-function-semantics/engine.cjs');
const {index, type, signature, formals, outputs} = require('../218-function-semantics/model.cjs');

// Identify only mappings actually returned by this host's balance getter. A unit
// conversion is recorded separately so reflected units cannot discharge a token allowance.
function ledgerProfile(unit, hostName) {
  const m = index([unit]);
  const host = m.contracts.find(c => c.name === hostName);
  const members = m.bases(host).flatMap(c => c.nodes);
  const api = new Set(members.filter(n => n.nodeType === 'FunctionDefinition' &&
    ['public', 'external'].includes(n.visibility)).map(signature));
  const scalar = name => members.some(n => n.stateVariable && n.visibility === 'public' &&
    n.name === name && /^uint\d+$/.test(type(n)));
  const mapping = n => n?.stateVariable && n.typeName?.nodeType === 'Mapping' &&
    type(n.typeName.keyType) === 'address' && /^uint\d+$/.test(type(n.typeName.valueType));
  const getter = m.method(host, 'balanceOf(address)');
  const implicit = members.find(n => mapping(n) && n.name === 'balanceOf' && n.visibility === 'public');
  const publicUint = fn => fn && ['public', 'external'].includes(fn.visibility) &&
    outputs(fn).length === 1 && /^uint\d+$/.test(type(outputs(fn)[0]));
  const fungible = !!(publicUint(getter) || implicit) && (publicUint(m.method(host, 'totalSupply()')) || scalar('totalSupply')) &&
    api.has('transfer(address,uint256)') && !api.has('ownerOf(uint256)');
  const ledgers = {};
  const add = (n, basis, evidence, units) => {
    ledgers[n.id] = {role: 'balance', basis, evidence: m.evidence(evidence), units};
  };
  if (implicit) add(implicit, 'public_balance_getter', implicit, 'token');
  for (const ret of walk(getter?.body || {})) {
    if (ret.nodeType !== 'Return') continue;
    let value = ret.expression, units = 'token';
    if (value?.nodeType === 'FunctionCall' && value.arguments.length === 1) {
      const fn = m.declarations.get(value.expression.referencedDeclaration);
      if (!fn?.body || fn.nodeType !== 'FunctionDefinition' || !['view', 'pure'].includes(fn.stateMutability) ||
          formals(fn).length !== 1 || !/^uint\d+$/.test(type(formals(fn)[0]))) continue;
      // Require the conversion result to read the formal, not merely accept it as input.
      const returns = [...walk(fn.body)].filter(n => n.nodeType === 'Return');
      if (!returns.length || returns.some(r => ![...walk(r.expression || {})].some(n =>
          n.nodeType === 'Identifier' && n.referencedDeclaration === formals(fn)[0].id))) continue;
      units = 'getter_conversion_input';
      value = value.arguments[0];
    }
    const slot = m.declarations.get(value?.baseExpression?.referencedDeclaration);
    if (value?.nodeType === 'IndexAccess' && mapping(slot) && value.indexExpression?.referencedDeclaration === formals(getter)[0].id)
      add(slot, units === 'token' ? 'balance_getter_return' : 'converted_balance_getter_return', ret, units);
  }
  // An allowance certificate must use the mapping exposed to token holders.
  const allowance = m.method(host, 'allowance(address,address)');
  const nestedMapping = n => n?.stateVariable && n.typeName?.nodeType === 'Mapping' &&
    type(n.typeName.keyType) === 'address' && n.typeName.valueType?.nodeType === 'Mapping' &&
    type(n.typeName.valueType.keyType) === 'address' && /^uint\d+$/.test(type(n.typeName.valueType.valueType));
  const implicitAllowance = members.find(n => nestedMapping(n) && n.name === 'allowance' && n.visibility === 'public');
  const allowances = {};
  if (implicitAllowance) allowances[implicitAllowance.id] = m.evidence(implicitAllowance);
  if (publicUint(allowance) && !allowance.modifiers?.length && allowance.body?.statements.length === 1) {
    const ret = allowance.body.statements[0], outer = ret.expression, inner = outer?.baseExpression;
    const slot = m.declarations.get(inner?.baseExpression?.referencedDeclaration);
    if (ret.nodeType === 'Return' && nestedMapping(slot) && inner.indexExpression?.referencedDeclaration === formals(allowance)[0].id &&
        outer.indexExpression?.referencedDeclaration === formals(allowance)[1].id) allowances[slot.id] = m.evidence(ret);
  }
  return {fungible, ledgers, allowances};
}

function analyze(req) {
  const raw = Buffer.from(req.source), version = req.compiler_version || selectVersion(req.source);
  const solc = version === '0.8.1' ? require('../17-generic-expansion-validation/environment/solcjs-exact/0.8.1') : compiler(version);
  const tree = compile(version, req.source);
  if (!tree) throw Error('Cannot compile the registered unit with ' + version);
  const unit = sourceUnit({sha: sha(raw)}, raw, tree, 'typed');
  const ir = extract([unit], {...req.target, source_sha256: unit.sha}, req.bounds);
  ir.debit_profile = ledgerProfile(unit, ir.entry.host);
  return {compiler: solc.version(), ir};
}
try {
  process.stdout.write(JSON.stringify(analyze(JSON.parse(fs.readFileSync(0, 'utf8')))) + '\n');
} catch (err) {
  process.stderr.write(err.message + '\n');
  process.exitCode = 1;
}

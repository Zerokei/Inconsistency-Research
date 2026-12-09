'use strict';

const fs = require('node:fs');
const path = require('node:path');
const {gzipSync} = require('node:zlib');
const assert = require('node:assert/strict');
const {sha, walk, span, callable, selectVersion} = require('../73-smt-path-feasibility/ast.cjs');
const {frontend} = require('../215-entitlement-credit/frontend.cjs');
const {index, signature} = require('../218-function-semantics/model.cjs');
const {extract} = require('../218-function-semantics/engine.cjs');
const old = require('../224-encoded-payment-ir/encoded-pull.cjs');
const revised = require('../250-inline-encoded-order/encoded-pull.cjs');
const bounds = require('../220-direct-debit/manifest.json').bounds;
const {unit, supplements, dir} = JSON.parse(fs.readFileSync(0, 'utf8'));
const raw = fs.readFileSync(unit.path);
assert.equal(sha(raw), unit.sha);
const units = unit.production.length ? frontend(unit,raw,unit.version || selectVersion(raw.toString())) : [];
assert.deepEqual(units.map(u=>u.sha).sort(), unit.compilation_sources || []);
const primary = units.find(u=>u.sha===unit.sha);
const rows = [], functions = {};
if (primary) {
  const model = index(units);
  for (const u of units) {
    functions[u.sha] = [];
    for (const c of u.tree.nodes.filter(n=>n.nodeType==='ContractDefinition')) {
      for (const fn of c.nodes.filter(n=>['FunctionDefinition','ModifierDefinition'].includes(n.nodeType) && n.body)) {
        const refs = new Set();
        for (const n of walk(fn)) {
          const ref = n.nodeType==='FunctionCall' ? callable(n) : n.nodeType==='ModifierInvocation' ? n.modifierName : null;
          if (ref?.referencedDeclaration>0) refs.add(ref.referencedDeclaration);
        }
        functions[u.sha].push({id:fn.id, header:u.lineAt(c), line:u.lineAt(fn),
          end:u.lineAt({src:(span(fn)[1]-1)+':0:0'}),refs:[...refs]});
      }
    }
  }
  function replay(host, fn, group) {
    const loc = model.evidence(fn);
    const row = {group, host:host.name, entry:signature(fn), declaring_source:loc.source_sha256,
      line:loc.start_line, start:loc.start_byte};
    const seq = rows.length;
    rows.push(row);
    let ir;
    try {
      ir = extract(units, {contract:host.name, function:fn.name, signature:signature(fn),
        declaring_contract:model.owners.get(fn.id).name, source_sha256:unit.sha}, bounds);
      assert.equal(ir.entry.declaration_id,fn.id);
      row.truncated = ir.bounds.truncated;
      const applicable = ir.effects.some(e=>e.kind==='low_level_call' && e.method==='call') ||
        ir.unresolved.some(u=>u.reason==='inline_assembly_not_fully_modeled');
      const original = applicable ? old.addEncodedPulls(ir,units) : ir;
      const extended = applicable ? revised.addEncodedPulls(ir,units) : ir;
      // Necessary conditions shared by both arms of the unchanged E2 selector.
      const possible = data => data.effects.some(e => e.kind==='asset_transfer_intent' && e.family==='erc20' &&
        e.from?.origins?.some(s=>s.startsWith('parameter:')));
      const put = (name,data) => fs.writeFileSync(path.join(dir,seq+'-'+name+'.gz'),gzipSync(JSON.stringify(data)));
      if (possible(original)) { row.old = true; put('old',original); }
      if (possible(extended)) {
        row.new = true;
        if (row.old && JSON.stringify(original.effects)===JSON.stringify(extended.effects)) row.shared = true;
        else put('new',extended);
      }
    } catch (err) {
      row.error = err.message;
    }
  }
  const hosts = primary.tree.nodes.filter(c=>c.nodeType==='ContractDefinition');
  for (const name of unit.production) {
    const host = hosts.find(c=>c.name===name);
    const methods = new Map();
    for (const c of model.bases(host)) for (const f of c.nodes) {
      if (f.nodeType !== 'FunctionDefinition' || !f.body || f.isConstructor || f.kind==='constructor' || !f.name) continue;
      const sig = f.name + '(' + f.parameters.parameters.map(p=>p.typeDescriptions.typeString.replace(/ (memory|storage|calldata)( ref| pointer)?/g,'')).join(',') + ')';
      if (!methods.has(sig)) methods.set(sig,f);
    }
    for (const fn of methods.values()) if (['public','external'].includes(fn.visibility) &&
      !['pure','view'].includes(fn.stateMutability)) replay(host,fn,'production');
  }
  assert.equal(rows.length,unit.public_entries);
  for (const r of supplements) {
    const host = hosts.find(c=>c.name === r.host);
    const fn = host?.nodes.find(n=>n.nodeType==='FunctionDefinition' && n.name === r.function && primary.lineAt(n)===r.line && n.body);
    assert.ok(fn && !unit.target_scope?.dependency_only_sections?.some(s=>s.contracts.includes(host.name)));
    replay(host,fn,'legacy_panel');
  }
}
fs.writeFileSync(path.join(dir,'functions.json.gz'),gzipSync(JSON.stringify(functions)));
fs.writeFileSync(path.join(dir,'entries.tmp'),JSON.stringify(rows));
fs.renameSync(path.join(dir,'entries.tmp'),path.join(dir,'entries.json'));

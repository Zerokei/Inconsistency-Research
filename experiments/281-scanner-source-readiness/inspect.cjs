'use strict';
// Inspect compiler inputs only. No detector, receipt cache or model is invoked.
const fs = require('node:fs');
const path = require('node:path');
const {createRequire} = require('node:module');
const scanner = createRequire(path.resolve(__dirname, '../../Scanner/package.json'));
const semver = scanner('semver');
const {compile} = scanner('./scanner/compiler.cjs');
const {pairViews} = scanner('./scanner/rules/116-source-ast.cjs');
const plan = JSON.parse(fs.readFileSync(0, 'utf8'));
const modules = new Map(Object.entries(plan.compilers));
const versions = [...modules.keys()].sort(semver.rcompare);
const clean = s => s.replace(/\/\*[\s\S]*?\*\/|\/\/[^\n]*/g, ' ');
const ranges = s => [...clean(s).matchAll(/\bpragma\s+solidity\s+([^;]+);/g)].map(m=>m[1].trim());
const usable = (v, targets) => targets.every(r=>semver.satisfies(v, r));
function inspect(c) {
  const files = c.sources.map(s=>({...s, text: fs.readFileSync(s.path,'utf8'), role:'production',
    target_scope:s.target_scope || {dependency_only_sections:[]}}));
  if (!files.length) return {case_id:c.case_id, files:[]};
  const units = new Map(files.map(s=>[s.unit,s]));
  const results = new Map(files.map(s=>[s.path, {path:s.path}]));
  const compilations = new Map();
  function inspectGroup(component, useDefault) {
    const group = component.map(n=>units.get(n));
    const constraints = group.flatMap(s=>ranges(s.text));
    const pins = [...new Set(group.map(s=>s.historical_version).filter(Boolean))];
    const version = useDefault ? '0.8.25' :
      [...pins, '0.8.25', ...versions].find(v=>modules.has(v) && usable(v,constraints));
    let errors=[], status='no_compatible_local_solc';
    if (version) {
      try {
        const solc = require(modules.get(version));
        if (solc.version().split('+')[0] !== version) throw Error('compiler package version mismatch');
        const cacheKey = JSON.stringify([component, version]);
        if (!compilations.has(cacheKey)) compilations.set(cacheKey, compile(group, {}, solc).errors || []);
        errors = compilations.get(cacheKey);
        status = errors.length ? 'compile_error' : 'typed';
      } catch (e) { status='compiler_or_frontend_error'; errors=[String(e.message)]; }
    }
    for (const s of group) {
      if (useDefault) results.get(s.path).default_primary = status;
      else Object.assign(results.get(s.path), {primary:status, primary_version:version||null,
        pragmas:ranges(s.text), component, errors:errors.slice(0,6).map(t=>t.split('\n').slice(0,2).join(' ').slice(0,360))});
    }
    return status;
  }
  for (const useDefault of [true, false]) {
    const wholeStatus = inspectGroup([...units.keys()].sort(), useDefault);
    if (wholeStatus !== 'typed' && c.components.length > 1) {
      for (const component of c.components) inspectGroup(component, useDefault);
    }
  }
  // Scanner's relation frontend chooses the highest compatible supplied compiler
  // for each source unit. Add a few syntax fallbacks just as on a normal scan.
  const wanted = new Set(['0.7.6','0.8.25']);
  for (const s of files) {
    const r=ranges(s.text);
    const v=r.length ? versions.find(v=>usable(v,r)) : '0.8.25';
    if(v) wanted.add(v);
  }
  const result=pairViews(files,[...wanted].map(v=>modules.get(v)),{});
  for(const view of result.views){
    const defs=view.tree.nodes.filter(n=>n.nodeType==='ContractDefinition' && view.production(n));
    Object.assign(results.get(view.path),{relation:view.mode, relation_version:view.version||null,
      parser_version:view.parserVersion, declared_contracts:defs.length,
      concrete_contracts:defs.filter(n=>n.contractKind==='contract'&&!n.abstract&&n.fullyImplemented!==false).length});
  }
  for (const u of result.unresolved) Object.assign(results.get(u.path),{relation:'unavailable',relation_reason:u.reason});
  return {case_id:c.case_id, files:[...results.values()]};
}
process.stdout.write(JSON.stringify(plan.cases.map(inspect)));

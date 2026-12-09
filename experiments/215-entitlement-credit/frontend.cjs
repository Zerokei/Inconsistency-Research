'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {sha,compiler} = require('../73-smt-path-feasibility/ast.cjs');
const {compile,sourceUnit,root} = require('../75-authority-slot-writes/source.cjs');
const archive = require('../192-business-config-project-ast/manifest.json');
const {compileProject} = require('../192-business-config-project-ast/compile.cjs');
const batch = require('../11-actaint-buggy-batch/plan.complete-v2.json');

function frontend(unit,bytes,version) {
  const tree = version && compile(version,bytes.toString());
  const pack=(raw,ast)=>sourceUnit({sha:sha(raw)},raw,ast,'typed');
  if(tree) return [pack(bytes,tree)];
  const saved=archive.targets.find(t=>t.source_sha256===unit.sha);
  if(saved) return compileProject(saved).units;
  const prior=batch.entries.find(p=>p.entrypoint_sha256===unit.sha && p.source_dir && p.compiler_version);
  if(!prior) return [];
  const dir=path.resolve(root,'experiments/11-actaint-buggy-batch',prior.source_dir);
  const files=new Map([[prior.entrypoint,bytes]]);
  const input={language:'Solidity',sources:{[prior.entrypoint]:{content:bytes.toString()}},
    settings:{remappings:prior.remappings||[],outputSelection:{'*':{'':['ast']}}}};
  const load=name=>{
    const target=path.resolve(dir,name);
    if(!target.startsWith(dir+path.sep) || !fs.existsSync(target)) return {error:'Missing registered import'};
    const raw=fs.readFileSync(target);
    files.set(name,raw);
    return {contents:raw.toString()};
  };
  assert.equal(sha(fs.readFileSync(path.join(dir,prior.entrypoint))),unit.sha);
  const solc=compiler(prior.compiler_version);
  if(!solc) return [];
  const output=JSON.parse(solc.compileStandardWrapper ?
    solc.compileStandardWrapper(JSON.stringify(input),load) : solc.compile(JSON.stringify(input),{import:load}));
  if(output.errors?.some(e=>e.severity==='error')) return [];
  return Object.entries(output.sources).map(([name,v])=>pack(files.get(name),v.ast));
}
module.exports={frontend};

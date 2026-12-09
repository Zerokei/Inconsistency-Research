'use strict';
const fs = require('node:fs');
const {compiler, selectVersion} = require('../73-smt-path-feasibility/ast.cjs');
const spec = JSON.parse(fs.readFileSync(0,'utf8'));
const choices = [...new Set([selectVersion(spec.sources[spec.entry]),spec.version].filter(Boolean))];
const reasons = [];
let answer;
for (const choice of choices) {
  try {
    const solc = compiler(choice);
    const settings = {outputSelection:{'*':{'':['ast'],'*':['evm.methodIdentifiers']}}};
    if (spec.remappings.length) settings.remappings = spec.remappings;
    const stdin = JSON.stringify({language:'Solidity', sources:{[spec.entry]:{content:spec.sources[spec.entry]}},settings});
    const load = name => {
      const key = name.replace(/\/{2,}/g, '/');
      return Object.hasOwn(spec.sources,key) ? {contents:spec.sources[key]} : {error:'Missing ' + name};
    };
    const output = JSON.parse(solc.compileStandardWrapper ? solc.compileStandardWrapper(stdin,load)
                                                          : solc.compile(stdin,{import:load}));
    const errors = (output.errors || []).filter(e => typeof e === 'string' ? e.includes('Error:') : e.severity==='error');
    if (errors.length) throw Error(errors.slice(0,6).map(e=>e.message || e).join('; '));
    if (!output.sources?.[spec.entry]?.ast?.nodes) throw Error('compiler did not emit compact typed AST');
    for (const [file, unit] of Object.entries(output.sources)) {
      for (const decl of unit.ast.nodes) {
        if (decl.nodeType !== 'ContractDefinition') continue;
        const selectors = output.contracts?.[file]?.[decl.name]?.evm?.methodIdentifiers || {};
        for (const f of decl.nodes.filter(n=>n.nodeType==='FunctionDefinition')) {
          if (!f.kind && typeof f.isConstructor==='boolean')
            f.kind=f.isConstructor?'constructor':f.name?'function':'fallback';
          if (!f.functionSelector && ['public','external'].includes(f.visibility) && f.kind==='function') {
            const matching=Object.entries(selectors).filter(([name])=>name.startsWith(f.name+'('));
            if (matching.length===1) f.functionSelector=matching[0][1];
          }
        }
      }
    }
    answer = {compiler:solc.version(),sources:output.sources};
    break;
  } catch (e) { reasons.push(choice+' '+e.message); }
}
process.stdout.write(JSON.stringify(answer || {error:reasons.join(' | ') || 'no matching compiler'}));

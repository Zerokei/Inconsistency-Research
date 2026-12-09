'use strict';
const {span, walk, sha} = require('./rules/73-ast.cjs');
const {compiledSources} = require('./rules/116-source-ast.cjs');
const {usesLegacyInterface, compileLegacy} = require('./legacy-compiler.cjs');

function compile(sources, settings, solc, selectors = false) {
  if (usesLegacyInterface(solc)) {
    const output = compileLegacy(sources, settings, solc);
    return output.errors ? output : project(sources, output, solc, 'legacy_ast');
  }
  const input = {language:'Solidity', sources:Object.fromEntries(sources.map(s=>[s.unit,{content:s.text}])),
    settings:{...settings,outputSelection:{'*':{'':['ast'],...(selectors && {'*':['evm.methodIdentifiers']})}}}};
  const output = JSON.parse(solc.compileStandardWrapper ? solc.compileStandardWrapper(JSON.stringify(input)) : solc.compile(JSON.stringify(input)));
  const errors = (output.errors || []).filter(e=>e.severity==='error').map(e=>e.formattedMessage || e.message);
  if (selectors && errors.length) return compile(sources,settings,solc);
  if (errors.length || sources.some(s=>!output.sources?.[s.unit]?.ast))
    return {errors:errors.length ? errors : ['编译器未返回类型 AST']};
  return {...project(sources,output,solc,'typed'), evmVersion:settings?.evmVersion || 'compiler-default',
    methodTables:output.contracts || {}};
}

function syntax(source,solc){
  const modules=[solc,require('solc')];
  for(const parser of new Set(modules)){
    if (usesLegacyInterface(parser)) continue;
    const mask=parser!==solc;
    const content=mask?source.text.replace(/^\s*pragma\s+solidity\s+[^;]+;/gm,
      s=>s.replace(/[^\r\n]/gu,x=>' '.repeat(Buffer.byteLength(x)))):source.text;
    const req=JSON.stringify({language:'Solidity',sources:{[source.unit]:{content}},
      settings:{stopAfter:'parsing',outputSelection:{'*':{'':['ast']}}}});
    const imports=()=>({contents:''});
    const output=JSON.parse(parser.compileStandardWrapper?parser.compileStandardWrapper(req,imports):parser.compile(req,{import:imports}));
    if(output.sources?.[source.unit]?.ast&&!(output.errors||[]).some(e=>e.severity==='error'))
      return project([source],output,parser,mask?'syntax_compatible':'syntax');
  }
}

function project(sources,output,solc,mode){
  const {views} = compiledSources(sources,output,solc.version());
  const units = views.map((view,i)=>{
    view.mode=mode;
    const source=sources[i], contracts=view.tree.nodes.filter(c=>c.nodeType==='ContractDefinition');
    if (source.contracts && source.contracts.some(name=>!contracts.some(c=>c.name===name)))
      throw Error('指定生产合约不在源码中 '+source.path);
    const selected = node=>!source.contracts || contracts.some(c=>source.contracts.includes(c.name) &&
        span(c)[0]<=span(node)[0] && span(c)[1]>=span(node)[1]);
    const inScope=view.production;
    view.production = node=>inScope(node) && selected(node);
    const dep=[...source.target_scope.dependency_only_sections, ...contracts.filter(c=>!view.production(c)).map(c=>{
      const loc=view.location(c);
      return {start_line:loc.startLine,end_line:loc.endLine,contracts:[c.name]};
    })];
    const targets=contracts.filter(c=>c.contractKind==='contract' && !c.abstract && c.fullyImplemented!==false && view.production(c));
    return {...view,text:n=>view.raw.subarray(...span(n)).toString(),lineAt:n=>view.location(n).startLine,
      file:view.path,typed:mode==='typed',target_scope:source.target_scope,paths:[view.path],dependency_only:dep, businessTargets:targets.map(c=>c.name),
      cases:[],revisions:[],project:'local',ids:new Map([...walk(view.tree)].map(n=>[n.id,n]))};
  });
  return {views,units,sources,project:sha(JSON.stringify(sources.map(s=>[s.path,s.sha256]))),version:solc.version()};
}
module.exports={compile,syntax};

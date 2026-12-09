const path=require('node:path').posix;
const {walk,span}=require('./73-ast.cjs');
function sourceUnit(source) {
  const raw = Buffer.from(source.text);
  const byteToChar = raw.length === source.text.length ? null : new Uint32Array(raw.length + 1);
  if (byteToChar) {
    let byte = 0, char = 0;
    for (const point of source.text) {
      byte += Buffer.byteLength(point);
      char += point.length;
      byteToChar[byte] = char;
    }
  }
  const lines = [0];
  for (let offset = 0; offset < source.text.length; offset++)
    if (source.text.charCodeAt(offset) === 10) lines.push(offset + 1);
  function lineAt(offset) {
    let first = 0, last = lines.length;
    while (first < last) {
      const middle = (first + last) >>> 1;
      if (lines[middle] <= offset) first = middle + 1;
      else last = middle;
    }
    return first;
  }
  function location(node, base = 0) {
    const [first, last] = span(node).map((offset) => offset + base);
    const start = byteToChar ? byteToChar[first] : first;
    const end = byteToChar ? byteToChar[last] : last;
    const startLine = lineAt(start), endLine = lineAt(Math.max(start, end - 1));
    return { path: source.path, start, end, startLine, endLine, lineStart: startLine, lineEnd: endLine,
      start_line: startLine, end_line: endLine };
  }
  const sections = source.target_scope?.dependency_only_sections || source.dependency_only || [];
  const dependencyOnly = ['dependency', 'dependency_only', 'test', 'mock'].includes(source.role);
  function production(node) {
    const { startLine, endLine } = location(node);
    return !dependencyOnly && !sections.some((section) =>
      section.start_line <= startLine && endLine <= section.end_line);
  }
  const name = path.normalize(source.unit || source.path.replace(/^.*\/(?:buggy|fixed)\//, ''));
  return { name, raw, text: source.text, location, production, path: source.path };
}


function canonical(name) {
  return path.normalize(name)
    .replace(/^(?:\.\/|node_modules\/|lib\/)/, '')
    .replace(/^([^/]+)\/src\//, '$1/');
}

function registeredImports(units) {
  const files = [];
  const sourceUnits = new Map();
  for (const unit of units) {
    const file = { name: unit.name, content: unit.text, unit, base: 0 };
    files.push(file);
    sourceUnits.set(unit.name, sourceUnits.has(unit.name) ? null : file);
    // Flattened sources may also be archived as explicitly named original sections.
    const markers = [...unit.text.matchAll(
      /^[ \t]*\/\/(?!\/)[ \t]*(?:File:[ \t]*)?([\w@.+~-][\w@./+~-]*\.sol)[ \t]*\r?$|^[ \t]*\/\/(?!\/)[^\n]*\(([\w@.+~-][\w@./+~-]*\.sol)\)[ \t]*\r?$/gm
    )];
    for (const [index, marker] of markers.entries()) {
      const start = marker.index + marker[0].length;
      files.push({
        name: marker[1] || marker[2],
        content: unit.text.slice(start, markers[index + 1]?.index),
        unit,
        base: Buffer.byteLength(unit.text.slice(0, start)),
      });
    }
  }
  return (name) => {
    // Solidity source-unit names precede aliases reconstructed from flattened files.
    if (sourceUnits.has(name)) return sourceUnits.get(name);
    const requested = canonical(name);
    const exact = files.filter((f) => canonical(f.name) === requested);
    const matches = exact.length ? exact : files.filter((f) =>
      canonical(f.name).endsWith('/' + requested) || requested.endsWith('/' + canonical(f.name)));
    // Distinct source identities are ambiguous even if their contents happen to agree.
    return matches.length === 1 ? matches[0] : null;
  };
}


function standaloneViews(sources,solc,settings) {
  const units=sources.map(sourceUnit), resolve=registeredImports(units), views=[], unresolved=[];
  for(const [i,unit] of units.entries()){
    const imported=new Map();
    function provide(name){
      const file=resolve(name);
      if(!file) return {error:'Missing or ambiguous local import '+name};
      imported.set(name,file);
      return {contents:file.content};
    }
    const input={language:'Solidity',sources:{[unit.name]:{content:unit.text}},settings:{...settings,outputSelection:{'*':{'':['ast']}}}};
    const result=JSON.parse(solc.compileStandardWrapper?solc.compileStandardWrapper(JSON.stringify(input),provide):
      solc.compile(JSON.stringify(input),{import:provide}));
    const tree=result.sources?.[unit.name]?.ast;
    if(!tree || (result.errors||[]).some(e=>e.severity==='error')){
      unresolved.push({path:unit.path,reason:'typed_ast_unavailable'});continue;
    }
    const references=new Map();
    for(const [name,src] of Object.entries(result.sources)){
      const origin=name===unit.name?{unit,base:0}:imported.get(name);
      if(!origin||!src.ast) continue;
      for(const n of walk(src.ast)) if(Number.isInteger(n.id)) references.set(n.id,origin.unit.location(n,origin.base));
    }
    const names=sources[i].contracts, original=unit.production;
    const hosts=tree.nodes.filter(c=>c.nodeType==='ContractDefinition'&&(!names||names.includes(c.name)));
    views.push({...unit,production:n=>original(n)&&(!names||hosts.some(c=>span(c)[0]<=span(n)[0]&&span(n)[1]<=span(c)[1])),
      tree,sha:sources[i].sha256,references,mode:'typed',version:solc.version()});
  }
  const result={views,unresolved};
  compiled.set(sources,result);
  return result;
}

function pairViews(sources, compilers, settings, preferred, projectDeclarations=false) {
  const units = sources.map(sourceUnit).sort((a,b)=>a.path.localeCompare(b.path));
  const byPath = new Map(sources.map(s=>[s.path,s]));
  const resolve = registeredImports(units);
  const versions = new Map(compilers.map(c=>{
    if (typeof c!=='string') return [c.version().split('+')[0],c];
    const manifest = require('node:path').join(c,'package.json');
    if (require('node:fs').existsSync(manifest)) return [require(manifest).version.split('-')[0],c];
    // Custom wrappers around an official soljson build may not have npm metadata.
    const compiler = require(c);
    return [compiler.version().split('+')[0],compiler];
  }));
  const semver = require('semver');
  const ordered = [...versions.keys()].sort(semver.rcompare);
  const typedVersions = preferred ? [preferred] : ordered;
  const views = [], unresolved = [];
  function getCompiler(version) {
    const available = versions.get(version);
    const compiler = typeof available==='string' ? require(available) : available;
    if (compiler.version().split('+')[0]!==version) throw Error('Compiler version mismatch for '+version);
    return compiler;
  }
  function compile(version, unit, content, provide, syntax = false) {
    const compiler = getCompiler(version);
    const request = JSON.stringify({language:'Solidity', sources:{[unit.name]:{content}},
      settings:{...settings, ...(syntax && {stopAfter:'parsing'}), outputSelection:{'*':{'':['ast']}}}});
    // These older compiler modules predate the standard JSON interface.
    if (!compiler.compileStandardWrapper && semver.lt(version,'0.4.11')) return {};
    const result = JSON.parse(compiler.compileStandardWrapper
      ? compiler.compileStandardWrapper(request, provide)
      : compiler.compile(request,{import:provide}));
    return (result.errors || []).some(e=>e.severity==='error') ? {} : result.sources || {};
  }
  for (const unit of units) {
    const uncommented = unit.text.replace(/\/\*[\s\S]*?\*\/|\/\/[^\n]*/g,part=>part.replace(/[^\r\n]/g,' '));
    const ranges = [...uncommented.matchAll(/\bpragma\s+solidity\s+([^;]+);/g)].map(x=>x[1].trim());
    const version = ranges.length ? typedVersions.find(v=>ranges.every(r=>semver.satisfies(v,r))) :
      preferred || (versions.has('0.8.25') ? '0.8.25' : ordered[0]);
    const references = new Map(), imports = new Map();
    const declarations = projectDeclarations ? new Map() : null;
    const typed = version ? compile(version, unit, unit.text, name=>{
      const file = resolve(name);
      if (!file) return {error:'Missing or ambiguous local import '+name};
      imports.set(name,file);
      return {contents:file.content};
    }) : {};
    let tree = typed[unit.name]?.ast, mode = 'typed', parserVersion = version;
    if (tree) {
      for (const [name,entry] of Object.entries(typed)) {
        const origin = name===unit.name ? {unit,base:0} : imports.get(name);
        if (!origin || !entry.ast) continue;
        for (const node of walk(entry.ast)) if (Number.isInteger(node.id)) {
          references.set(node.id,origin.unit.location(node,origin.base));
          if (declarations && node.nodeType==='VariableDeclaration') declarations.set(node.id,node);
        }
      }
    } else {
      mode = 'syntax';
      for (const parser of new Set([version,'0.7.6','0.8.25',...ordered].filter(v=>versions.has(v)))) {
        const content = parser===version ? unit.text : unit.text.replace(/\bpragma\s+solidity\s+[^;]+;/g,
          part=>part.replace(/[^\r\n]/gu,point=>' '.repeat(Buffer.byteLength(point))));
        tree = compile(parser,unit,content,()=>({contents:''}),true)[unit.name]?.ast;
        if (tree) {
          parserVersion = parser;
          break;
        }
      }
    }
    if (!tree) {
      unresolved.push({kind:'source_frontend',path:unit.path,reason:'syntax_tree_unavailable'});
      continue;
    }
    const {contracts,sha256} = byPath.get(unit.path);
    if(contracts?.some(name=>!tree.nodes.some(c=>c.nodeType==='ContractDefinition'&&c.name===name)))
      throw Error('指定生产合约不在源码中 '+unit.path);
    const original = unit.production;
    const hosts = tree.nodes.filter(c=>c.nodeType==='ContractDefinition' &&
      (!contracts || contracts.includes(c.name)));
    views.push({...unit, tree, references, declarations, mode, version, parserVersion, sha:sha256, compilerSettings:settings,
      resolveCompiler:()=>getCompiler(version),
      production:n=>original(n) && (!contracts || hosts.some(c=>span(c)[0]<=span(n)[0] && span(n)[1]<=span(c)[1]))});
  }
  const result = {views,unresolved};
  compiled.set(sources,result);
  return result;
}

function aliasViews(sources, aliases) {
  const parsed = parseSources(sources);
  const names = new Map(sources.map((source,i)=>[source.path,aliases[i].path]));
  const references = new Map();
  const location = p=>({...p,path:names.get(p.path)});
  const views = parsed.views.map(view=>{
    if (!references.has(view.references)) {
      references.set(view.references,new Map([...view.references].map(([id,pos])=>[id,location(pos)])));
    }
    return {...view,path:names.get(view.path), references:references.get(view.references),
      location:(node,base)=>location(view.location(node,base))};
  });
  compiled.set(aliases,{views,unresolved:parsed.unresolved.map(location)});
  return views;
}
function compiledSources(sources, output, version) {
  const units = sources.map(source => ({...sourceUnit(source), sha:source.sha256}));
  const references = new Map();
  const views = units.map(unit => {
    const tree = output.sources[unit.name].ast;
    for (const node of walk(tree)) if (typeof node.id === 'number') references.set(node.id,unit.location(node));
    return {...unit, tree, references, mode:'typed', version};
  });
  const result = {views, unresolved:[]};
  compiled.set(sources, result);
  return result;
}
const compiled = new WeakMap();
function parseSources(sources) {
  const result = compiled.get(sources);
  if (!result) throw Error('No compiler output for the supplied project.');
  return {views:result.views.map(v=>({...v})),unresolved:[...result.unresolved]};
}
module.exports = {parseSources, compiledSources, standaloneViews, pairViews, aliasViews};

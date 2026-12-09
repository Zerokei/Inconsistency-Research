'use strict';
const path = require('node:path').posix;
const {compiler, walk} = require('./73-ast.cjs');

function canonical(name) {
  return path.normalize(name).replace(/^(?:lib|node_modules)\//,'').replace(/^([^/]+)\/src\//,'$1/');
}

// Some registered bundles contain both an original file and a named section of a
// flattened file. Accept duplicate providers only if their actual bytes agree.
function importIndex(views) {
  const files = [];
  for (const view of views) {
    files.push({name:canonical(view.name),text:view.text,view,base:0});
    const markers = [...view.text.matchAll(/^[ \t]*\/\/(?!\/)[ \t]*(?:File:[ \t]*|File[ \t]+)?([\w@.+~-][\w@./+~-]*\.sol)[ \t]*\r?$/gm)];
    for (const [i,m] of markers.entries()) {
      const start = m.index + m[0].length;
      files.push({name:canonical(m[1]),text:view.text.slice(start,markers[i+1]?.index),
        view,base:Buffer.byteLength(view.text.slice(0,start))});
    }
  }
  return requested => {
    const key = canonical(requested);
    const exact = files.filter(f=>f.name===key);
    const choices = exact.length ? exact : files.filter(f=>f.name.endsWith('/'+key) || key.endsWith('/'+f.name));
    if (choices.length && choices.every(f=>f.text===choices[0].text)) return choices[0];
  };
}

function compileRegistered(view,lookup) {
  if (!view.version) return;
  const sources = new Map([[view.name,{view,base:0}]]);
  const imports = name => {
    const file = lookup(name);
    if (!file) return {error:'Unavailable or ambiguous registered import'};
    sources.set(name,file);
    return {contents:file.text};
  };
  const input = JSON.stringify({language:'Solidity',sources:{[view.name]:{content:view.text}},
    settings:{...view.compilerSettings,outputSelection:{'*':{'':['ast']}}}});
  const solc = view.resolveCompiler ? view.resolveCompiler() : compiler(view.version);
  const out = JSON.parse(solc.compileStandardWrapper ? solc.compileStandardWrapper(input,imports) : solc.compile(input,{import:imports}));
  if (out.errors?.some(e=>e.severity==='error')) return;
  const units = [];
  for (const [name,output] of Object.entries(out.sources)) {
    const f = sources.get(name);
    if (!f || !output.ast) return;
    units.push({tree:output.ast,location:n=>f.view.location(n,f.base)});
  }
  return units;
}

function index(units) {
  const byId = new Map(), owner = new Map(), locations = new Map();
  for (const unit of units) {
    for (const node of walk(unit.tree)) {
      byId.set(node.id,node);
      locations.set(node,unit.location);
    }
    for (const c of unit.tree.nodes) for (const n of c.nodes||[]) owner.set(n,c);
  }
  return {byId,owner,loc:n=>locations.get(n)(n)};
}

function receiverResolver(views) {
  const byPath = new Map(views.map(v=>[v.path,v])), compiled = new Map(), local = new Map();
  let lookup;
  return row => {
    const v = byPath.get(row.receiverDeclaration.path);
    if (!v) return;
    function find(idx) {
      if (!idx) return;
      const rc = [...idx.byId.values()].find(n=>n.nodeType==='ContractDefinition' && n.contractKind==='contract' &&
        n.name===row.receiver && idx.loc(n).path===v.path && idx.loc(n).start===row.receiverDeclaration.start);
      if (!rc || rc.abstract) return;
      const original=v.tree.nodes.find(n=>n.name===rc.name && v.location(n).start===row.receiverDeclaration.start);
      if (!original || !v.production(original)) return;
      const chain = rc.linearizedBaseContracts?.map(id=>idx.byId.get(id));
      if (!chain?.length || chain.some(c=>!c)) return;
      const members = chain.flatMap(c=>c.nodes);
      const fn = members.find(n=>n.nodeType==='FunctionDefinition' && n.kind==='function' && n.body &&
        ['public','external'].includes(n.visibility) && idx.loc(n).path===row.entry.path &&
        idx.loc(n).start===row.entry.start && idx.loc(n).end===row.entry.end);
      if (!fn || chain.slice(0,chain.indexOf(idx.owner.get(fn))).some(c=>c.nodes.some(n=>n.nodeType==='FunctionDefinition'&&n.name===fn.name))) return;
      // The upstream detector owns production/dependency filtering. Also check
      // the exact physical interval when an inherited body comes from an import.
      const entryView=byPath.get(row.entry.path);
      if (!entryView || ![...walk(entryView.tree)].some(n=>n.nodeType==='FunctionDefinition' &&
          entryView.location(n).start===row.entry.start && entryView.location(n).end===row.entry.end && entryView.production(n))) return;
      function dispatch(head) {
        if (!['Identifier','IdentifierPath'].includes(head?.nodeType)) return;
        const target=idx.byId.get(head.referencedDeclaration);
        if (!target?.body || !members.includes(target)) return;
        if (target.visibility==='private') return target;
        // Conservative for overloads, explicit super dispatch and overrides.
        if (members.filter(n=>n.nodeType===target.nodeType && n.name===target.name && n.body).length===1) return target;
      }
      return {...idx,rc,chain,members,fn,dispatch,version:v.version};
    }
    if (v.mode==='typed' && row.entry.path===v.path) {
      if (!local.has(v)) local.set(v,index([{tree:v.tree,location:v.location}]));
      const result=find(local.get(v));
      if (result) return result;
      if (!v.tree.nodes.some(n=>n.nodeType==='ImportDirective')) return;
    }
    if (!compiled.has(v)) {
      lookup ||= importIndex(views);
      const units=compileRegistered(v,lookup);
      compiled.set(v,units && index(units));
    }
    return find(compiled.get(v));
  };
}
module.exports={receiverResolver,importIndex};

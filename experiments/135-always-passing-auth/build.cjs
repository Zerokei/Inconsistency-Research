'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {execFileSync} = require('node:child_process');
const {gzipSync} = require('node:zlib');
const {walk} = require('../73-smt-path-feasibility/ast.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const {detect,helperMatches,callName} = require('./detector.cjs');
const cfg = require('./manifest.json');
const raw = fs.readFileSync(path.join(__dirname,cfg.inventory));
const sha = v=>crypto.createHash('sha256').update(v).digest('hex');
if (sha(raw)!==cfg.inventory_sha256) throw Error('Inventory mismatch');
const inventory = JSON.parse(raw);
function packet(candidate,all,views,project) {
  const {site,checks} = candidate, snippets = [], seen = new Set();
  let remaining = 38000;
  const omitted = {};
  function piece(item,node,role) {
    const {view,contract} = item, loc = view.location(node);
    const file = views.indexOf(view)+1, key = file+':'+node.src;
    if (seen.has(key)) return;
    const text = view.text.slice(loc.start,loc.end);
    if (text.length>remaining && snippets.length) {omitted[role]=(omitted[role]||0)+1;return;}
    seen.add(key); remaining -= text.length;
    snippets.push({id:'s'+(snippets.length+1),file:'unit'+file,contract:contract.name,
      lines:[loc.startLine,loc.endLine],role,source:text});
  }
  const boundUses = [];
  if (site.fn.nodeType==='ModifierDefinition') {
    for (const d of all.defs) for (const m of d.fn.modifiers || []) {
      const ref = d.view.references.get(m.modifierName.referencedDeclaration);
      const target = site.view.location(site.fn);
      const matches = ref ? ref.path===target.path && ref.start===target.start :
        (m.modifierName.name || m.modifierName.namePath)===site.fn.name;
      if (matches && d.fn.body && d.view.production(d.fn)) boundUses.push(d);
    }
  }
  // Primary source, role query implementations, then the declaration's uses.
  piece(site,site.fn,'declaration');
  const calls = [...walk(site.fn.body)].filter(n=>n.nodeType==='FunctionCall' && !['require','revert','assert'].includes(callName(n)));
  const items = [];
  for (const expr of calls) {
    for (const d of helperMatches(expr,all.defs)) if (d.fn.body && !items.includes(d)) items.push(d);
  }
  for (const d of items.slice(0,10)) piece(d,d.fn,'possible_helper');
  for (const d of boundUses.slice(0,12)) piece(d,d.fn,'modifier_use');
  const names = new Set([...walk(site.fn)].filter(n=>n.nodeType==='Identifier').map(n=>n.name));
  for (const c of all.contexts) for (const v of c.contract.nodes) {
    if (v.nodeType==='VariableDeclaration' && names.has(v.name)) piece(c,v,'related_declaration');
  }
  // Supply assignments and deployment bindings for storage read at the guard.
  for (const d of all.defs) {
    if (!d.fn.body || !d.view.production(d.fn)) continue;
    for (const a of walk(d.fn.body)) if(a.nodeType==='Assignment' && [...walk(a.leftHandSide)].some(n=>n.nodeType==='Identifier'&&names.has(n.name))) {
      piece(d,a,'related_assignment'); break;
    }
  }
  const loc = site.view.location(site.fn);
  const lines = checks.map(c=>site.view.location(c.node).startLine);
  const key = sha([project.project_id,site.view.path,site.fn.src,...lines].join('|'));
  return {key,origin:{project:project.project_id,path:site.view.path,contract:site.contract.name,
    declaration:site.fn.name,start:loc.startLine,end:loc.endLine,lines,reasons:checks.map(c=>c.reason)},
    packet:{task_id:key,check_lines:lines,source:snippets,omitted:{...omitted,
      additional_helpers:Math.max(0,items.length-10),additional_uses:Math.max(0,boundUses.length-12)}}};
}
function projectResult(p) {
  const {views,unresolved} = parseSources(loadSources(p));
  const all = detect(views);
  return {project:p.project_id,files:views.length,unresolved:unresolved.map(r=>r.path),
    counts:all.counts,tasks:all.candidates.map(c=>packet(c,all,views,p))};
}
if (require.main===module) {
  if (process.argv[2]==='--batch') {
    const start = Number(process.argv[3]);
    process.stdout.write(JSON.stringify(inventory.projects.slice(start,start+4).map(projectResult)));
  } else if (process.argv[2]==='--out') {
    const dest = process.argv[3];
    const projects=[];
    for (let start=0; start<inventory.projects.length; start+=4) {
      const rows=JSON.parse(execFileSync(process.execPath,[__filename,'--batch',String(start)],{maxBuffer:200*1024*1024}));
      projects.push(...rows);
      console.error('Bundles processed',projects.length,'/',inventory.projects.length);
    }
    fs.writeFileSync(dest,gzipSync(JSON.stringify(projects)),{flag:'wx'});
  } else throw Error('Expected --out <new file>');
}
module.exports={projectResult,packet};

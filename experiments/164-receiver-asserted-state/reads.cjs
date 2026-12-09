'use strict';
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const assert = require('node:assert/strict');
const acorn = require(process.env.ACORN_PATH || 'acorn');
assert.equal(acorn.version,'8.15.0');
const {sourceAliases} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {receiverResolver} = require('../128-receiver-exclusion-proofs/context.cjs');
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const sha = x => crypto.createHash('sha256').update(x).digest('hex');
function *walk(n) {
  if (!n || typeof n !== 'object' || typeof n.type !== 'string') return;
  yield n;
  for (const c of Object.values(n)) {
    if (Array.isArray(c)) {for (const a of c) yield *walk(a);}
    else if (c && typeof c.type === 'string') yield *walk(c);
  }
}
const id = n => n?.type === 'Identifier' ? n.name : null;
const member = n => n?.type === 'MemberExpression' && !n.computed ? id(n.property) : null;
const loader = (n,method) => n?.type === 'CallExpression' && n.arguments.length === 1 &&
  (method === 'require' ? id(n.callee) === 'require' : member(n.callee) === 'require' && id(n.callee.object) === 'artifacts') &&
  n.arguments[0].type === 'Literal' && typeof n.arguments[0].value === 'string' ? n.arguments[0].value : null;

// Recognize a small Truffle / Chai assertion fragment. Reads from expected values,
// arbitrary formatting functions, comments, and assertion-free calls are excluded.
function assertionReads(source) {
  const tree = acorn.parse(source,{ecmaVersion:2022,locations:true});
  const nodes = [...walk(tree)];
  const assigned = new Map(), declarations = new Map();
  function add(map,name,n) {
    if (!name) return;
    if (!map.has(name)) map.set(name,[]);
    map.get(name).push(n);
  }
  for (const n of nodes) {
    if (n.type === 'VariableDeclarator') {
      add(declarations,id(n.id),n);
      if (n.init) add(assigned,id(n.id),n.init);
    }
    if (n.type === 'AssignmentExpression') add(assigned,id(n.left),n.operator === '=' ? n.right : n);
    if (n.type === 'UpdateExpression') add(assigned,id(n.argument),n);
    if (['FunctionExpression','FunctionDeclaration','ArrowFunctionExpression'].includes(n.type)) {
      add(declarations,id(n.id),n);
      for (const p of n.params) add(declarations,id(p),p);
    }
  }
  const top = tree.body.filter(n => n.type === 'VariableDeclaration').flatMap(n => n.declarations);
  const chai = top.filter(d => loader(d.init,'require') === 'chai' && d.id.type === 'ObjectPattern')
    .flatMap(d => d.id.properties.filter(p => id(p.key) === 'expect').map(p => id(p.value)));
  const stable = name => (declarations.get(name)?.length || 0) <= 1 && assigned.get(name)?.length === 1;
  const normalizers = new Set();
  for (const n of tree.body.filter(n => n.type === 'FunctionDeclaration' && n.params.length === 1 && n.body.body.length === 1)) {
    const ret=n.body.body[0],call=ret.argument;
    if (ret.type !== 'ReturnStatement' || call?.type !== 'CallExpression' || call.arguments.length || member(call.callee) !== 'toFixed') continue;
    const cons=call.callee.object;
    if (cons.type !== 'NewExpression' || cons.arguments.length !== 1 || id(cons.arguments[0]) !== id(n.params[0])) continue;
    const ctor=id(cons.callee), name=id(n.id);
    if (stable(ctor) && loader(assigned.get(ctor)[0],'require') === 'bignumber.js' &&
        declarations.get(name)?.length === 1 && !assigned.has(name)) normalizers.add(name);
  }
  const bindings = new Map();
  for (const [name,[value]] of assigned) {
    if (!stable(name) || value.type !== 'AwaitExpression') continue;
    const call=value.argument;
    if (call.type !== 'CallExpression' || member(call.callee) !== 'new') continue;
    const ctor = id(call.callee.object);
    if (!stable(ctor)) continue;
    const artifact = loader(assigned.get(ctor)[0],'artifact');
    if (artifact) bindings.set(name,path.posix.basename(artifact).replace(/\.sol$/,''));
  }
  const facts = [];
  for (const n of nodes) {
    if (n.type !== 'CallExpression' || member(n.callee) !== 'equal' || n.arguments.length !== 1) continue;
    const chain=n.callee.object;
    if (member(chain) !== 'to') continue;
    const expect=chain.object, name=id(expect.callee);
    if (expect.type !== 'CallExpression' || !chai.includes(name) || declarations.has(name) || assigned.has(name) || expect.arguments.length !== 1) continue;
    let actual=expect.arguments[0];
    if (actual.type === 'CallExpression' && normalizers.has(id(actual.callee)) && actual.arguments.length === 1) actual=actual.arguments[0];
    if (actual.type !== 'AwaitExpression' || actual.argument.type !== 'CallExpression') continue;
    const read=actual.argument,method=member(read.callee),contract=bindings.get(id(read.callee.object));
    if (contract && method) facts.push({contract,method,arity:read.arguments.length,first:n.loc.start.line,last:n.loc.end.line});
  }
  return facts;
}

// Public mapping getters and unique one-statement getters returning exactly the
// storage field indexed in formal-argument order. Derived quantities are separate.
function accessor(ctx, name, arity) {
  const matches=ctx.members.filter(n => n.name === name && (n.stateVariable || n.body));
  if (matches.length !== 1) return;
  const f=matches[0];
  if (f.stateVariable && f.visibility === 'public') {
    let t=f.typeName,keys=0;
    while (t?.nodeType === 'Mapping') {keys++;t=t.valueType;}
    if (keys === arity && t?.nodeType === 'ElementaryTypeName') return f;
  }
  if (f.nodeType !== 'FunctionDefinition' || !['view','pure'].includes(f.stateMutability) ||
      !['external','public'].includes(f.visibility) || f.modifiers.length || f.parameters.parameters.length !== arity ||
      f.body?.statements.length !== 1 || f.body.statements[0].nodeType !== 'Return') return;
  let e=f.body.statements[0].expression;
  for (const p of [...f.parameters.parameters].reverse()) {
    if (e?.nodeType !== 'IndexAccess' || e.indexExpression?.nodeType !== 'Identifier' || e.indexExpression.referencedDeclaration !== p.id) return;
    e=e.baseExpression;
  }
  const field=ctx.byId.get(e?.referencedDeclaration);
  if (e?.nodeType === 'Identifier' && field?.stateVariable && ctx.members.includes(field)) return field;
}

function rebuild() {
  const frozen = require('../163-receiver-normal-tests/evidence.json');
  const projects = require('../119-source-authorization-workload/inventory.json').projects;
  const packets = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,'../149-receiver-declaration-evidence/packets.json.gz'))));
  const files = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,'test-files.json.gz'))));
  const cached = new Map(), rows={};
  for(const p of packets) {
    const bindings=frozen.bindings[p.id];
    if (!bindings) continue;
    const examples=bindings.test_suites.flatMap(suite => frozen.passages[suite].map(e=>[e,frozen.metadata[e.id]]));
    const docs=examples.map(([e,m],i)=>({m,id:'test-'+String(i+1).padStart(2,'0'),text:e.source})).filter(d=>d.m.path.endsWith('.js'));
    if (!docs.length) {rows[p.id]={};continue;}
    if (!cached.has(bindings.project)) {
      const sources=loadSources(projects.find(v=>v.project_id===bindings.project));
      cached.set(bindings.project,{resolver:receiverResolver(parseSources(sources).views),aliases:sourceAliases(sources)});
    }
    const {resolver,aliases}=cached.get(bindings.project);
    const real=loc=>({...loc,path:aliases[loc.path]});
    const ctx=resolver({receiver:p.receiver,entry:real(p.entry),receiverDeclaration:real(p.receiverDeclaration)});
    const facts={};
    for (const {m,id,text} of docs) {
      const full=files[m.sha256];
      assert.equal(sha(full),m.sha256);
      const lines=full.match(/[^\n]*\n|[^\n]+$/g);
      assert.equal(lines.slice(m.start_line-1,m.end_line).join(''),text);
      facts[id]=[];
      if (!ctx) continue;
      for (const r of assertionReads(full)) {
        if (r.first < m.start_line || r.last > m.end_line || r.contract !== p.receiver) continue;
        const field=accessor(ctx,r.method,r.arity);
        if (field) facts[id].push({field:field.name,getter:r.method,relative_line:r.first-m.start_line+1});
      }
    }
    rows[p.id]=facts;
  }
  return rows;
}
module.exports = {assertionReads,accessor};
if(require.main===module) {
  const rows=rebuild();
  if (process.argv[2]==='build') fs.writeFileSync(path.join(__dirname,'reads.json'),JSON.stringify(rows,null,2)+'\n',{flag:'wx'});
  else if (process.argv[2]==='verify') assert.deepEqual(rows,require('./reads.json'));
  else throw Error('Use build or verify');
}

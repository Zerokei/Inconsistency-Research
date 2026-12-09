'use strict';

const {walk, sha} = require('./73-ast.cjs');
const {analyze} = require('./204-detector.cjs');
const {ownerProof} = require('./193-owner.cjs');
const {documents} = require('./183-packet.cjs');
const {enrich} = require('./187-stage.cjs');
const {firstInitialization} = require('./first-initialization.cjs');
const {atomicCreationProofs, atomicCreationProof} = require('./atomic-creation.cjs');

const question = '公开入口是否允许无相应权限的调用者配置所列外部调用目标？根据给定代码核对实际调用及业务影响。';
const keyFor = (h, instance, line, name) => sha(JSON.stringify([h, instance, line, name]));

function field(row, project) {
  return {
    field:row.field, declaration:row.declaration, writer:row.writer, write:row.writeLine,
    ...(row.writeForm && {writeForm:row.writeForm}),
    ...(!project && row.writeForm && {writtenField:row.writtenField}),
    ...(row.storageSlot && {storageSlot:row.storageSlot}),
    ...(row.decodeComponent && (project ? {decodeLine:row.decodeLine, decodeComponent:row.decodeComponent} :
      {decodeComponent:row.decodeComponent, decodeLine:row.decodeLine})),
    origin:row.origin, keys:row.keys, status:row.status, uses:row.uses,
  };
}

function reviewView(primary, units) {
  if (units.length === 1) {
    return {unit:primary, docs:host => documents(primary, host, primary.raw.toString())};
  }
  const rest = units.filter(u => u !== primary).sort((a,b) => a.fileId-b.fileId);
  const nodes = [], chunks = [], ranges = [];
  const byId = new Map();
  let firstLine = 1;
  for (const u of [primary, ...rest]) {
    const code = u.raw.toString();
    const count = code.split('\n').length;
    ranges.push({path:u.path, sha256:u.sha, first_line:firstLine, last_line:firstLine+count-1});
    byId.set(u.fileId, {source:u, firstLine});
    nodes.push(...u.tree.nodes);
    chunks.push(code);
    firstLine += count;
  }
  const code = chunks.join('\n');
  function lineAt(node) {
    const {source,firstLine} = byId.get(Number(node.src.split(':')[2]));
    return firstLine+source.lineAt(node)-1;
  }
  const unit = {sha:primary.sha, tree:{nodeType:'SourceUnit',nodes}, lineAt};
  return {unit, ranges, docs(host) {
    const lines = documents(unit, host, code)[0].lines;
    return ranges.map(r => ({file:r.sha256.slice(0,12), lines:lines.filter(text => {
      const n = Number.parseInt(text,10);
      return n>=r.first_line && n<=r.last_line;
    })})).filter(d => d.lines.length);
  }};
}

function pipeline({units, sources, version, auditConfigSha, replayFrozen=true}) {
  const scope = new Map(sources.map(u => [u.path,u]));
  // Host selection and declaration availability are separate. A public method
  // declared by an unselected base can still be an entry on a selected host.
  const scoped = units.map(u => {
    const spec = scope.get(u.path);
    const businessTargets = spec.contracts ? u.tree.nodes.filter(c => c.nodeType==='ContractDefinition' &&
      c.contractKind==='contract' && spec.contracts.includes(c.name) && u.production(c)).map(c => c.name) : u.businessTargets;
    return {...u, businessTargets, fileId:Number(u.tree.src.split(':')[2]),
      cases:['compiled-together'], added:spec.role!=='production', dependency_only:u.target_scope.dependency_only_sections};
  });
  const groups = new Map();
  // The rule indexes contract records in place. Keep the source-local node
  // tables for the review packet distinct from the compiler-wide resolver.
  for (const hit of analyze(scoped.map(u=>({...u,runtimeScope:!replayFrozen}))).B) {
    const key = keyFor(hit.source,hit.instance,hit.entryLine,hit.entry);
    if (!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(hit);
  }
  const ids = new Map(scoped.flatMap(u => [...walk(u.tree)].map(n => [n.id,n])));
  const files = new Map(scoped.map(u => [u.fileId,u]));
  const unitFor = n => files.get(Number(n.src.split(':')[2]));
  const views = new Map();
  const results = [];
  const helpers = [];
  for (const [key, hits] of groups) {
    const {source,instance,entry,entryLine} = hits[0];
    const primary = scoped.find(u => u.sha===source);
    const hosts = scoped.flatMap(u => u.tree.nodes.filter(c =>
      c.nodeType==='ContractDefinition' && c.name===instance && u.businessTargets.includes(c.name)));
    const chains = hosts.map(host => host.linearizedBaseContracts.map(id => ids.get(id)));
    const matches = chains.flatMap(chain => chain.flatMap(decl => decl.nodes.filter(fn =>
      fn.nodeType==='FunctionDefinition' && fn.name===entry && primary.ids.has(fn.id) && primary.lineAt(fn)===entryLine)
      .map(fn => ({chain, decl, fn}))));
    if (matches.length !== 1) {
      results.push({key, result:{path:primary.path, contract:instance, entry, line:entryLine, evidence:hits,
        disposition:'incomplete_task_context', context_error:'业务入口声明或生产实例不唯一'}});
      continue;
    }
    const {chain,decl,fn} = matches[0];
    const result = {path:primary.path, contract:instance, entry, line:entryLine, evidence:hits};
    const owner = hits.every(h => h.status==='caller_gate_review') && ownerProof(fn,chain,ids);
    if (owner) {
      const u = scoped.find(u => u.ids.has(owner.id));
      results.push({key, result:{...result, disposition:'filtered_owner',
        owner_proof:{path:u.path, line:u.lineAt(owner)}}});
      continue;
    }
    const kind = fn.kind || (fn.isConstructor ? 'constructor' : fn.isFallback ? 'fallback' : 'function');
    const compiler_entry = {solc:version.split('+')[0], production_contract:instance, declaring_contract:decl.name,
      name:entry, kind, visibility:fn.visibility, is_constructor:kind==='constructor'};
    if (!views.has(primary)) views.set(primary, reviewView(primary,scoped));
    const view = views.get(primary);
    const fields = hits.map(h => field(h,Boolean(view.ranges)));
    const position = [source.slice(0,12),entryLine,entry];
    const docs = view.docs(chain[0]);
    const relations = fields.map(({status,...f}) => f);
    const state = {compiler_entry, entry:position, relations, source_documents:docs};
    const task = {question, compiler_entry, observations:{instance, entry:position, fields}, documents:docs};
    const record = {key, result, state, task, view, fn, chain};
    results.push(record);
    if ((fn.modifiers||[]).some(m => (m.modifierName.name||m.modifierName.namePath)==='onlyInitializing'))
      helpers.push(record);
  }
  for (const r of helpers.sort((a,b) => a.key.localeCompare(b.key))) {
    const {contract,path} = r.result;
    const outer = results.filter(p => p.result.contract===contract && p.result.path===path &&
      p.result.entry==='initialize' && p.state && p!==r);
    if (outer.length===1) {
      (outer[0].state.initialization_context||=[]).push({entry:r.state.entry, relations:r.state.relations});
      r.result.disposition = 'folded_initialization';
    }
  }
  const creationProofs = replayFrozen ? new Map() : atomicCreationProofs({units,sources,version,auditConfigSha});
  return results.map(({result,state,task,view,fn,chain}) => {
    if (!state) return result;
    const lineMap = view.ranges ? {document_line_map:view.ranges} : {};
    if (result.disposition) return {...result, ...lineMap};
    if (!replayFrozen && !state.initialization_context) {
      const proof = firstInitialization(fn,chain,ids,unitFor);
      if (proof) return {...result, ...lineMap, disposition:'filtered_first_initialization', initialization_proof:proof};
      const creation = atomicCreationProof(creationProofs,result);
      if (creation) {
        result.atomic_initialization_proof = creation;
        if (creation.coverage === 'canonical_instances') {
          return {...result, ...lineMap, disposition:'filtered_atomic_initialization'};
        }
      }
    }
    const decision = enrich(state,view.unit);
    const proofs = decision.source_proofs;
    const proved = proofs.some(p => p.status==='proved');
    return {...result, ...lineMap, task:{...task, source_proofs:proofs,
      ...(state.initialization_context && {initialization_context:state.initialization_context})},
      decision, proofs, route:proved ? 'taint' : 'decider'};
  });
}

module.exports = {pipeline};

'use strict';

const {callable, Source, sha, span, walk} = require('./rules/73-ast.cjs');
const {publicFunctions, selector} = require('./runtime-scope.cjs');
const {origin, frame, enter, internal, signature, addressType} = require('./call-origins.cjs');

function* calls(method) {
  for (const root of [method.node.body,...(method.node.modifiers || [])])
    for (const call of walk(root))
      if (['FunctionCall','ModifierInvocation'].includes(call.nodeType)) yield call;
}

function site(method, node, receiver, details) {
  const via=[];
  for (let f=method;f.caller;f=f.caller) via.unshift({source:f.caller.view.path,byte:span(f.call)[0]});
  return {source:method.view.path, sha256:method.view.sha, line:method.view.location(node).startLine,
    byte:span(node)[0], via, receiver, ...details};
}

function substepSites(index, row, host) {
  const chain=index.lineage(host), entries=publicFunctions(chain);
  const child=entries.find(m=>m.view.path===row.path && m.node.name===row.entry &&
    m.view.location(m.node).startLine===row.line && sha(m.view.raw.subarray(...span(m.node)))===row.evidence.body_sha256);
  if (!child) throw Error('entry_declaration_unavailable');
  const params=child.node.parameters.parameters.filter(addressType);
  if (!params.length) return [];
  const edges=new Map();
  function localEdges(method) {
    if (!edges.has(method.node)) {
      const found=[];
      for (const call of calls(method)) {
        const target=internal(index,method,call,chain);
        if (target) found.push({call,target});
      }
      edges.set(method.node,found);
    }
    return edges.get(method.node);
  }
  const parents=entries.filter(m=>row.evidence.parents.some(p=>p.name===m.node.name &&
    p.line===m.view.location(m.node).startLine && (!p.file || p.file===m.view.path)));
  // Follow only paths which reach this child. A sender fixed in an unrelated
  // sibling function says nothing about the child's address arguments.
  const reverse=new Map(), seen=new Set(), pending=[...parents];
  for (const method of pending) {
    if (seen.has(method.node) || method.node===child.node) continue;
    seen.add(method.node);
    for (const {target} of localEdges(method)) {
      if (!reverse.has(target.node)) reverse.set(target.node,[]);
      reverse.get(target.node).push(method.node);
      pending.push(target);
    }
  }
  const ancestors=new Set([child.node]);
  for (const node of ancestors) for (const p of reverse.get(node)||[]) ancestors.add(p);
  const subjects=new Set();
  function wrappers(method, stack) {
    if (stack.has(method.node)) return;
    if (method.node===child.node) {
      for (const p of params) {
        const arg=method.bindings.get(p.id);
        if (arg && origin(index,arg.frame,arg.expr).kind==='sender') subjects.add(p.id);
      }
      return;
    }
    const next=new Set([...stack,method.node]);
    for (const {call,target} of localEdges(method)) if (ancestors.has(target.node))
      wrappers(enter(method,call,target),next);
  }
  for (const parent of parents) wrappers(frame(parent,chain),new Set());
  if (!subjects.size) return [];
  const sites=new Map();
  const carries=(m,expr)=>{
    if (!addressType(expr)) return false;
    const value=origin(index,m,expr);
    return value.kind==='parameter' && subjects.has(value.id);
  };
  function effects(method, stack) {
    if (stack.has(method.node)) return;
    const next=new Set([...stack,method.node]);
    for (const call of calls(method)) {
      const target=internal(index,method,call,chain);
      if (target) {
        if ((call.arguments||[]).some(a=>carries(method,a))) effects(enter(method,call,target),next);
        continue;
      }
      if (call.nodeType!=='FunctionCall' || call.kind!=='functionCall') continue;
      const head=callable(call), decl=index.ref(method.view,head.referencedDeclaration);
      if (head.nodeType!=='MemberAccess' || !addressType(head.expression) || decl?.node.nodeType!=='FunctionDefinition' ||
          ['pure','view'].includes(decl.node.stateMutability) || decl.node.constant ||
          !call.arguments.some(a=>carries(method,a))) continue;
      const record=site(method,call,origin(index,method,head.expression),
        {member:signature(decl.node),selector:selector(decl.node)});
      sites.set(JSON.stringify(record),record);
    }
  }
  effects(frame(child,chain),new Set());
  return [...sites.values()];
}

function forwardingSite(index, path, host, sources) {
  const frames=path.witness.call_path;
  let current, previous;
  for (const [i, f] of frames.entries()) {
    const source=sources.get(f.source_sha256);
    if (!source) throw Error('callsite_source_ambiguous_or_missing');
    source.ast ||= new Source(source.view.raw.toString(),source.view.tree,source.view.sha);
    const spot=source.ast.locate(f,i===frames.length-1);
    const method=index.ref(source.view,spot.func.id);
    if (!method) throw Error('callsite_declaration_unavailable');
    if (previous) {
      const head=callable(previous.site);
      const declared=index.ref(current.view,head.referencedDeclaration);
      const local=internal(index,current,previous.site,index.lineage(host));
      if (!local && !(declared?.owner?.node.contractKind==='library' && declared.node.visibility==='internal'))
        throw Error('intermediate_receiver_binding_required');
      const target=local || declared;
      if (target?.node!==method.node) throw Error('call_path_reference_mismatch');
      current=enter(current,previous.site,method);
    } else current=frame(method,index.lineage(host));
    previous=spot;
  }
  if (!previous) throw Error('missing_terminal_callsite');
  const receiver=origin(index,current,callable(previous.site).expression);
  return site(current,previous.site,receiver,{member:'call(bytes)',witness:path.id});
}

function forwardingSites(index, row, host, sources) {
  return row.evidence.paths.filter(p=>p.proof.status==='conditional').map(path=>{
    try { return forwardingSite(index,path,host,sources); }
    catch (error) {
      const last=path.witness.call_path.at(-1);
      return {source:sources.get(last?.source_sha256)?.view.path || row.path,line:last?.line || row.line,via:[],
        member:'call(bytes)',witness:path.id,receiver:{kind:'incomplete_trace',reason:error.message}};
    }
  });
}

module.exports={calls,substepSites,forwardingSites};

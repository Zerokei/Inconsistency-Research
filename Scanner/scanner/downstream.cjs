'use strict';

const {walk, callable, span} = require('./rules/73-ast.cjs');
const {declarations, selector} = require('./runtime-scope.cjs');
const {internal, signature} = require('./call-origins.cjs');
const {substepSites, forwardingSites} = require('./downstream-sites.cjs');
const {sourceLines} = require('./rules/211-contexts.cjs');

function available(chain) {
  const seen=new Set(), methods=[];
  for (const owner of chain) for (const node of owner.node.nodes) {
    if (!['external','public'].includes(node.visibility) || node.isConstructor || node.kind==='constructor' ||
        (!node.kind && node.name===owner.node.name)) continue;
    const key=selector(node);
    if (!key || seen.has(key)) continue;
    seen.add(key);
    if (node.body || node.stateVariable) methods.push({view:owner.view,owner,node});
  }
  return methods;
}

function argumentMatch(query, args) {
  if (query.arguments.length!==args.length) return false;
  const types=query.member.slice(query.member.indexOf('(')+1,-1).split(',');
  return args.every((arg,i)=>{
    const original=String(query.arguments[i]);
    if ('value' in arg) {
      if (types[i]==='string') return String(arg.value)===original;
      const actual=original.toLowerCase(), raw=String(arg.value).toLowerCase().replaceAll('_','');
      if (/^u?int\d+$/.test(types[i]) && /^(-?\d+|0x[0-9a-f]+)$/.test(raw))
        return BigInt(raw).toString()===actual;
      return raw===actual;
    }
    return arg.same_as==null || query.arguments[arg.same_as]===query.arguments[i];
  });
}

function getterMethod(index, byCode, code, from) {
  const host=byCode(code);
  const hierarchy=host && index.lineage(host);
  const getter=hierarchy && available(hierarchy).find(m=>matchesMethod(m,from));
  return {getter,hierarchy};
}

function matchesMethod(method, site) {
  const key=selector(method.node);
  if (/^[0-9a-f]{8}$/.test(key) && /^[0-9a-f]{8}$/.test(site.selector)) return key===site.selector;
  return key===site.selector || (!method.node.stateVariable && signature(method.node)===site.member);
}

function receivers(index, byCode, detector, host, site, states) {
  const from=site.receiver, field=from.field || from;
  if (from.kind==='incomplete_trace') return [{status:'incomplete_source_trace',reason:from.reason}];
  if (from.kind==='creation') return [{basis:'source_creation',target_code:from}];
  if (from.kind==='self') return [{basis:'same_runtime_host',target_code:{source:host.view.path,contract:host.node.name,sha256:host.view.sha}}];
  if (from.kind==='parameter' || from.kind==='sender') return [{basis:'caller_input',
    status:detector==='C1' ? 'caller_selected' : 'missing_target_code'}];
  const literal=from.kind==='literal' && /^0x[\da-f]{40}$/i.test(from.value);
  if (!literal && !['field','getter'].includes(from.kind))
    return [{status:from.kind==='written_before_read' ? 'receiver_written_before_read' : 'missing_receiver_origin'}];
  const results=[];
  for (const state of states) {
    const hosts=state.hosts.filter(h=>h.source===host.view.path && h.contract===host.node.name && h.sha256===host.view.sha);
    for (const instance of hosts) {
      const ctx={scenario:state.scenario,phase:state.phase,storage_instance:instance.instance,code_instance:instance.code_instance};
      const record=(reads, details)=>{
        const keys=[instance.evidence,details.target_code?.evidence,...reads.flatMap(r=>[r.evidence,r.target_code?.evidence])].filter(Boolean);
        results.push({...ctx,reads,evidence:Object.fromEntries([...new Set(keys)].map(k=>[k,state.evidence[k]])),...details});
      };
      if (literal) {
        const target=state.hosts.find(h=>h.address===from.value.toLowerCase());
        if (target) record([],{basis:'registered_literal_address',target_code:{instance:target.code_instance,
          source:target.source,contract:target.contract,sha256:target.sha256,...(target.evidence ? {evidence:target.evidence} : {})}});
        else record([],{status:'missing_target_code'});
        continue;
      }
      const binding=state.reads.find(r=>r.instance===instance.instance && r.kind===field.storage && r.member===field.member &&
        r.declaration.source===field.source && r.declaration.contract===field.contract);
      if (!binding) { record([],{status:'missing_instance_binding'}); continue; }
      if (from.kind==='field') {
        record([binding],binding.target_code ? {target_code:binding.target_code} : {status:'missing_target_code'});
        continue;
      }
      if (!binding.target_code) { record([binding],{status:'missing_lookup_receiver_code'}); continue; }
      let matches=state.reads.filter(r=>r.instance===binding.target && r.kind==='getter' &&
        r.member===from.member && argumentMatch(r,from.arguments));
      // A zero-argument public address variable has compiler-generated getter
      // code. A read of the same deployed field is evidence for its return value.
      const {getter}=getterMethod(index,byCode,binding.target_code,from);
      if (!matches.length && !from.arguments.length && getter?.node.stateVariable) {
        matches=state.reads.filter(r=>r.instance===binding.target && ['storage','immutable'].includes(r.kind) &&
          r.member===getter.node.name && r.declaration.source===getter.view.path && r.declaration.contract===getter.owner.node.name);
      }
      if (!matches.length) { record([binding],{status:'missing_lookup_arguments'}); continue; }
      for (const match of matches) {
        const when={signature:from.member,arguments:match.arguments || [],
          scope:from.arguments.some(a=>!('value' in a)) ? 'only_for_registered_arguments' : 'literal_arguments'};
        record([binding,match],{when,...(match.target_code ? {target_code:match.target_code} : {status:'missing_target_code'})});
      }
    }
  }
  return results.length ? results : [{status:literal ? 'missing_target_code' : 'missing_instance_binding'}];
}

function collector(index, allowed) {
  const files=new Map(), visiting=new Map(), lines=new Map();
  function add(method, header=false) {
    const {view,node}=method;
    if (!allowed.has(view.path)) throw Error('source_outside_evidence_scope');
    const {startLine,endLine}=view.location(node);
    if (!files.has(view)) files.set(view,new Set());
    const numbers=files.get(view);
    for (let n=startLine;n<=(header ? startLine : endLine);n++) numbers.add(n);
  }
  function include(method,chain) {
    const entries=visiting.get(chain[0]) || new Set();
    visiting.set(chain[0],entries);
    if (entries.has(method.node)) return;
    entries.add(method.node);
    add(method.owner,true);
    add(method);
    for (const node of walk(method.node)) {
      if (node.nodeType==='FunctionCall' || node.nodeType==='ModifierInvocation') {
        let next=internal(index,method,node,chain);
        if (!next && node.nodeType==='FunctionCall') {
          const ref=index.ref(method.view,callable(node).referencedDeclaration);
          if (ref?.owner?.node.contractKind==='library' && ref.node.visibility==='internal' && ref.node.body) next=ref;
        }
        if (next) include(next,next.owner.node.contractKind==='library' ? [next.owner] : chain);
      }
      const declared=index.ref(method.view,node.referencedDeclaration);
      if (declared?.node.stateVariable) add(declared);
    }
  }
  function documents() {
    return [...files].sort(([a],[b])=>a.path.localeCompare(b.path)).map(([view,numbers])=>{
      if (!lines.has(view)) lines.set(view,sourceLines(view));
      const text=lines.get(view);
      return {path:view.path,sha256:view.sha,lines:[...numbers].sort((a,b)=>a-b)
        .filter(n=>text[n-1].trim()).map(n=>n+' '+text[n-1].trim())};
    });
  }
  function bridge(site) {
    const from=site.receiver, field=from.field || from;
    for (const location of [...site.via,site,...(from.kind==='getter' ? [from] : []),...(from.at ? [from.at] : [])]) {
      const matches=[];
      for (const owner of index.owners.filter(h=>h.view.path===location.source)) {
        for (const node of owner.node.nodes.filter(n=>n.nodeType==='FunctionDefinition' && n.body)) {
          const loc=owner.view.location(node);
          const inside=location.byte==null ? loc.startLine<=location.line && location.line<=loc.endLine :
            span(node)[0]<=location.byte && location.byte<span(node)[1];
          if (inside) matches.push({node,view:owner.view,owner});
        }
      }
      if (matches.length===1) add(matches[0]);
    }
    if (field.kind==='field') {
      const owner=index.owners.find(h=>h.view.path===field.source && h.node.name===field.contract);
      const node=owner?.node.nodes.find(n=>n.stateVariable && n.name===field.member);
      if (node) add({view:owner.view,node});
    }
  }
  return {bridge,include,documents};
}

const concrete=h=>h.node.contractKind==='contract' && !h.node.abstract && h.node.fullyImplemented!==false;
const describe=m=>({source:m.view.path,contract:m.owner.node.name,member:m.node.stateVariable ? m.node.name : signature(m.node),
  line:m.view.location(m.node).startLine});

function enrich(detector, rows, views, states, allowed) {
  const index=declarations(views), sources=new Map();
  for (const view of views.filter(v=>v.mode==='typed')) sources.set(view.sha,sources.has(view.sha) ? null : {view});
  const byCode=code=>index.owners.find(h=>h.view.path===code.source && h.view.sha===code.sha256 &&
    h.node.name===code.contract && concrete(h) && allowed.has(h.view.path));
  for (const row of rows.filter(r=>r.task)) {
    const packet=collector(index,allowed), sites=[];
    try {
      const runtime=row.evidence.runtime_host || row.evidence.paths?.find(p=>p.runtime_host)?.runtime_host;
      const host=index.owners.find(h=>h.view.path===(runtime?.path || row.path) && h.node.name===row.contract && concrete(h));
      if (!host) throw Error('runtime_host_unavailable');
      const selected=detector==='A1' ? substepSites(index,row,host) : forwardingSites(index,row,host,sources);
      for (const site of selected) {
        const outcomes=receivers(index,byCode,detector,host,site,states);
        for (const outcome of outcomes) outcome.status ||= 'missing_target_implementation';
        sites.push({...site,outcomes});
        packet.bridge(site);
        for (const outcome of outcomes) {
          if (!outcome.target_code) continue;
          const target=byCode(outcome.target_code), chain=target && index.lineage(target);
          if (!chain?.length) { outcome.status='missing_target_implementation'; continue; }
          if (site.receiver.kind==='getter') {
            const {hierarchy,getter}=getterMethod(index,byCode,outcome.reads[0].target_code,site.receiver);
            if (!getter) { outcome.status='missing_lookup_implementation'; continue; }
            packet.include(getter,hierarchy);
          }
          const methods=available(chain).filter(m=>site.selector ? matchesMethod(m,site) :
            m.node.body && !m.node.constant && !['pure','view'].includes(m.node.stateMutability));
          if (!methods.length) { outcome.status='missing_target_method'; continue; }
          for (const m of methods) packet.include(m,chain);
          outcome.status=outcome.when?.scope==='only_for_registered_arguments' || site.receiver.path_dependent ||
            site.receiver.field?.path_dependent ? 'conditional' : 'resolved';
          outcome.methods=methods.map(describe);
        }
      }
    } catch (error) {
      sites.push({source:row.path,line:row.line,outcomes:[{status:'incomplete_source_trace',reason:error.message}]});
    }
    if (!sites.length) continue;
    const ready=new Set(['resolved','conditional','caller_selected']);
    row.downstream={sites,complete:sites.every(s=>s.outcomes.every(r=>ready.has(r.status))),
      scope:'Deployment reads apply at the named phase. A mutable receiver must still have that value at the call. A path-dependent receiver and a registered lookup tuple only describe calls satisfying those conditions.'};
    row.downstream_documents=packet.documents();
  }
  return rows;
}
module.exports={enrich};

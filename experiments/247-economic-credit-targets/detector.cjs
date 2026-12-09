'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {walk, callable, sha, selectVersion} = require('../73-smt-path-feasibility/ast.cjs');
const {root} = require('../75-authority-slot-writes/source.cjs');
const {policyNodes, zeroSourceIssuance} = require('./evidence.cjs');

const type = n => (n.typeDescriptions?.typeString || '').replace(/ (memory|storage|calldata)( ref| pointer)?/g, '');
const sig = f => f.name + '(' + f.parameters.parameters.map(type).join(',') + ')';
function indexes(node) {
  const keys = [];
  while (node?.nodeType === 'IndexAccess') {
    keys.unshift(node.indexExpression);
    node = node.baseExpression;
  }
  return {root:node?.referencedDeclaration, keys};
}
function analyze(unit, contexts) {
  const bytes = fs.readFileSync(path.join(root, unit.path));
  assert.equal(sha(bytes), unit.sha);
  const code = bytes.toString();
  const version = unit.version || selectVersion(code);
  const summary = {source:unit.sha, version, entries:0, candidates:[], state:'typed'};
  if (!unit.production.length) return {...summary,state:'dependency_only'};
  const units = require('../215-entitlement-credit/frontend.cjs').frontend(unit,bytes,version);
  if (!units.length) return {...summary,state:'no_typed_ast'};
  const primary = units.find(u=>u.sha===unit.sha);
  assert.ok(primary);
  summary.compilation_sources = units.map(u=>u.sha).sort();
  const trees=units.map(u=>u.tree);
  const locations=new Map(units.map(u=>[u.tree.src.split(':')[2],u]));
  const view=n=>locations.get(n.src.split(':')[2]);
  const text=n=>view(n).text(n), lineAt=n=>view(n).lineAt(n);
  const contracts = trees.flatMap(t=>t.nodes.filter(n=>n.nodeType==='ContractDefinition'));
  const nodes = new Map(trees.flatMap(t=>[...walk(t)].map(n => [n.id,n])));
  const owner = new Map(contracts.flatMap(c=>c.nodes.map(n=>[n.id,c])));
  const ledger = new Map();
  for (const c of contracts) {
    for (const n of c.nodes) {
      if (n.nodeType === 'VariableDeclaration' && n.typeName?.nodeType === 'Mapping') {
        if (/^_?(balanceOf|balances)$/i.test(n.name)) ledger.set(n.id,'balance');
        if (/^_?allowances?$/i.test(n.name)) ledger.set(n.id,'allowance');
      }
      if (n.nodeType === 'FunctionDefinition' && ['balanceOf','allowance'].includes(n.name)) {
        for (const r of walk(n.body)) if (r.nodeType === 'Return') {
          const {root:id,keys} = indexes(r.expression);
          if (nodes.get(id)?.stateVariable && keys.length === (n.name === 'balanceOf' ? 1 : 2)) {
            ledger.set(id,n.name === 'balanceOf' ? 'balance' : 'allowance');
          }
        }
      }
    }
  }

  function effects(f) {
    const body = [...walk(f.body)], rows = [];
    const writes = body.filter(n=>n.nodeType==='Assignment').map(n=>({
      n,...indexes(n.leftHandSide), rhs:text(n.rightHandSide)
    }));
    const debit = w => w.n.operator === '-=' || (w.n.operator==='=' &&
      (w.n.rightHandSide.operator==='-' || w.n.rightHandSide.expression?.memberName === 'sub'));
    for (const w of writes) {
      const kind=ledger.get(w.root);
      if (!kind || !w.keys.length || !['+=','='].includes(w.n.operator) ||
          debit(w) || /^0(?:x0+)?$/.test(w.rhs) || w.rhs===text(w.n.leftHandSide)) continue;
      // Suppress paired balance movements in the same helper. Other reachable effects survive.
      if (kind==='balance' && writes.some(d=>d.root===w.root && debit(d))) continue;
      rows.push({kind, line:lineAt(w.n), ledger:nodes.get(w.root).name,
        keys:w.keys.map(text), value:w.rhs, operation:w.n.operator});
    }
    for (const n of body.filter(n=>n.nodeType==='FunctionCall')) {
      const e=callable(n), a=n.arguments;
      // ERC721A can update struct-valued mappings. Couple a zero-origin Transfer with a storage write.
      if (e.name==='Transfer' && a.length===3 && /^address\(0\)$/.test(text(a[0])) &&
          writes.some(w=>nodes.get(w.root)?.stateVariable && w.keys.length)) {
        rows.push({kind:'issuance_event_with_storage_write',line:lineAt(n),beneficiary:text(a[1]),
          token_or_amount:text(a[2])});
      }
      if (e.nodeType!=='MemberAccess' || a.length!==2) continue;
      const method=e.memberName, target=nodes.get(e.referencedDeclaration);
      if (!target || !['safeApprove','approve','deposit','mint'].includes(method)) continue;
      const args=a.map(text), types=a.map(type), receiver=text(e.expression);
      let kind,holder,beneficiary,value;
      if (/approve/i.test(method) && /^address/.test(types[0])) {
        kind='external_allowance'; holder='current contract'; [beneficiary,value]=args;
      } else if (method==='mint' && /^address/.test(types[0])) {
        kind='external_issuance'; [beneficiary,value]=args;
      } else if (method==='deposit' && /^address/.test(types[1]) &&
                 target.returnParameters?.parameters.some(p=>/^uint/.test(type(p)))) {
        kind='share_deposit'; [value,beneficiary]=args;
      } else continue;
      rows.push({kind,line:lineAt(n),receiver,receiver_type:type(e.expression),signature:sig(target),holder,beneficiary,value,
        callee_sender:owner.get(target.id)?.contractKind==='library'?'library retains caller frame':'current contract'});
    }
    return rows;
  }

  const byId=new Map();
  function facts(f) {
    if (byId.has(f.id)) return byId.get(f.id);
    const body=[...walk(f.body)];
    const edges=[];
    for (const m of f.modifiers||[]) edges.push({id:m.modifierName.referencedDeclaration,site:m});
    for (const n of body.filter(n=>n.nodeType==='FunctionCall')) {
      const e=callable(n), dest=nodes.get(e.referencedDeclaration);
      if (dest?.nodeType!=='FunctionDefinition') continue;
      const external = e.nodeType==='MemberAccess' && e.expression.name!=='super' &&
        owner.get(dest.id)?.contractKind!=='library' && !e.typeDescriptions?.typeIdentifier?.includes('internal');
      edges.push({id:dest.id,site:n,external,virtual:e.nodeType==='Identifier' && dest.virtual});
    }
    const result={edges, effects:effects(f)};
    byId.set(f.id,result);
    return result;
  }
  if (contexts) summary.fragments={};
  function document(f) {
    const line=lineAt(f), key=unit.sha.slice(0,12)+':'+line+':'+f.id;
    if (contexts && !summary.fragments[key]) summary.fragments[key]={
      unit:view(f).sha.slice(0,12),line,contract:owner.get(f.id)?.name ?? null,
      signature:sig(f),code:text(f)};
    return key;
  }
  if (contexts) summary.implementations={};
  for (const name of unit.production) {
    const host=primary.tree.nodes.find(c=>c.nodeType==="ContractDefinition" && c.name===name);
    assert.ok(host && !(unit.target_scope?.dependency_only_sections||[]).some(s=>s.contracts.includes(name)),name);
    const bases=host.linearizedBaseContracts.map(id=>nodes.get(id)).filter(Boolean);
    const methods=new Map();
    for(const c of bases) for(const f of c.nodes) if(f.nodeType==='FunctionDefinition' && f.body &&
      !f.isConstructor && f.kind!=='constructor' && f.name && !methods.has(sig(f))) methods.set(sig(f),f);
    for (const [signature,entry] of methods) {
      if (!['public','external'].includes(entry.visibility) || ['pure','view'].includes(entry.stateMutability)) continue;
      summary.entries++;
      const visited=new Set(), stack=[entry], witnesses=[], docs=[], links=[];
      while(stack.length) {
        const f=stack.pop();
        if(visited.has(f.id)) continue;
        visited.add(f.id);
        const loc=document(f), data=facts(f);
        docs.push(loc);
        for(const effect of data.effects) witnesses.push({...effect,document:loc});
        for(const edge of data.edges) {
          let dest=nodes.get(edge.id);
          if(edge.virtual && dest) dest=methods.get(sig(dest))||dest;
          if (!dest?.body) continue;
          if (!edge.external && edge.site.nodeType === 'FunctionCall') {
            const issue = zeroSourceIssuance(edge.site, dest, ledger, text);
            if (issue) witnesses.push({...issue, line:lineAt(edge.site), document:loc});
          }
          links.push({from:loc,to:document(dest),line:lineAt(edge.site),frame:edge.external?'external':'internal'});
          // External bodies are attached as separately scoped evidence below.
          if(!edge.external) stack.push(dest);
        }
      }
      if(contexts && ['mint','deposit'].includes(entry.name)) {
        (summary.implementations[signature] ||= []).push({host:name,docs});
      }
      if (!witnesses.length) continue;
      // Source context for policy and limits, never a claim that a constructor was called by entry.
      if (contexts) {
        for (const n of policyNodes(entry, bases, nodes)) {
          const begin = n.documentation?.src ? n.documentation : n;
          const [start] = begin.src.split(':').map(Number);
          const [offset, length, file] = n.src.split(':').map(Number);
          const range = {src: [start, offset + length - start, file].join(':')};
          const key = view(n).sha.slice(0,12)+':policy:'+n.id;
          summary.fragments[key] = {
            unit:view(n).sha.slice(0,12), line:lineAt(begin), contract:owner.get(n.id)?.name ?? null,
            signature:n.stateVariable ? n.name : sig(n), code:view(n).text(range)
          };
          docs.push(key);
        }
        const referenced=new Set();
        for (const id of visited) for (const n of walk(nodes.get(id))) referenced.add(n.referencedDeclaration);
        for (const c of bases) for (const n of c.nodes) {
          if (n.kind==='constructor' || n.isConstructor) docs.push(document(n));
          if (n.stateVariable && referenced.has(n.id)) {
            const key=unit.sha.slice(0,12)+':'+lineAt(n)+':'+n.id;
            summary.fragments[key]={unit:view(n).sha.slice(0,12),line:lineAt(n),contract:c.name,
              signature:n.name,code:text(n)};
            docs.push(key);
          }
        }
      }
      summary.candidates.push({host:name,signature,line:lineAt(entry),effects:witnesses,...(contexts?{docs,links}:{})});
    }
  }
  return summary;
}
if(require.main===module) {
  const {units,contexts}=JSON.parse(fs.readFileSync(0,'utf8'));
  process.stdout.write(JSON.stringify(units.map(u=>analyze(u,contexts))));
}

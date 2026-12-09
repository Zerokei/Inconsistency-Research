'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {analyzeEntry, ledger, parseSources, indexSources, callerContext, params,
  ref, term, symbol, display, required} = require('./flow.cjs');
const op = (name, a, b) => term('op', name, [a,b]);
const zero = symbol('0');
const children = function* (x) { yield x; for (const c of x.children) yield* children(c); };
const key = x => JSON.stringify([x.kind, x.declaration ?? x.value, ...x.children.map(key)]);
const unique = rows => [...new Map(rows.map(row => [JSON.stringify(row),row])).values()];

// Resolve the ownership getter to a keyed persistent read, and prove nonzero from the
// getter's own guard on its returned local. An unknown getter provides no NFT binding.
function ownership(ctx) {
  const getter = ctx.entries.get('ownerOf(uint256)');
  if (!getter) return null;
  const body = getter.node.body.statements;
  if (body.length !== 3) return null;
  const [local, guard, ret] = body, id = local.declarations?.[0]?.id;
  const call = local.initialValue, test = guard.expression?.arguments?.[0];
  if (!id || call?.nodeType !== 'FunctionCall' || call.arguments.length !== 1 ||
      call.arguments[0].referencedDeclaration !== params(getter.node)[0].id ||
      guard.expression?.expression?.name !== 'require' || test?.operator !== '!=' ||
      test.leftExpression?.referencedDeclaration !== id || test.rightExpression?.kind !== 'typeConversion' ||
      test.rightExpression?.typeDescriptions?.typeString !== 'address' ||
      test.rightExpression.arguments?.[0]?.value !== '0' || ret.expression?.referencedDeclaration !== id) return null;
  const inner = ctx.target(getter,call.expression,1);
  const reader = inner?.node.body?.statements;
  if (reader?.length !== 1 || reader[0].nodeType !== 'Return') return null;
  const read = reader[0].expression;
  if (read?.nodeType !== 'IndexAccess' || read.indexExpression.referencedDeclaration !== params(inner.node)[0].id) return null;
  const slot = ctx.index.ref(inner.view,read.baseExpression.referencedDeclaration);
  if (!slot?.node.stateVariable) return null;
  return {getter:getter.key, slot:slot.key, read:ref(inner,read), nonzero:ref(getter,guard)};
}

// Only use mandatory equality/disequality atoms. Retain the source of every assumption used.
function pathFacts(tests, book) {
  const parent = new Map(), differences = [], bindings = [];
  function root(k) {
    while (parent.has(k)) k = parent.get(k);
    return k;
  }
  function join(x,y) {
    const a=root(key(x)), b=root(key(y));
    if (a!==b) parent.set(a,b);
  }
  for (const t of tests) {
    for (const {x,positive} of required(t.x)) {
      if (!['==','!='].includes(x.value)) continue;
      const [a,b]=x.children;
      if ((x.value==='==')===positive) join(a,b);
      else differences.push([a,b]);
      bindings.push({expression:display(x),positive,at:t.where});
    }
    for (const x of children(t.x)) {
      if (book && x.kind==='standard' && x.declaration===book.getter) differences.push([x,zero]);
    }
  }
  const equal = (a,b) => root(key(a))===root(key(b));
  const differs = (a,b) => differences.some(([u,v]) => equal(a,u)&&equal(b,v) || equal(a,v)&&equal(b,u));
  function reduce(x) {
    if (x.kind!=='op') return x;
    const args=x.children.map(reduce), [a,b]=args;
    if (['==','!='].includes(x.value)) {
      if (equal(a,b)) return symbol(String(x.value==='=='));
      if (differs(a,b)) return symbol(String(x.value==='!='));
    }
    if (x.value==='!' && ['true','false'].includes(a.value)) return symbol(String(a.value==='false'));
    if (x.value==='&&' || x.value==='||') {
      const and=x.value==='&&', identity=String(and), annihilator=String(!and);
      if (args.some(t=>t.value===annihilator)) return symbol(annihilator);
      if (a.value===identity) return b;
      if (b.value===identity) return a;
    }
    return {...x,children:args};
  }
  const literals=tests.flatMap(t=>[...required(reduce(t.x))].map(l=>({...l,test:t})));
  const positives=new Set(literals.filter(l=>l.positive).map(l=>key(l.x)));
  const impossible=differences.some(([a,b])=>equal(a,b)) || literals.some(l=>
    l.positive ? l.x.value==='false' : l.x.value==='true'||positives.has(key(l.x)));
  return {equal,bindings,impossible,literals};
}

function holderOf(effect,book) {
  if (effect.kind==='balance_debit') return effect.holder;
  if (book) return term('standard','ownerOf(uint256)',[effect.object],{declaration:book.getter});
}

function anchor(witness, flow, book) {
  for (const ef of flow.effects) {
    if (ef.kind!==witness.effect || ef.slot!==witness.record ||
        JSON.stringify(ef.write)!==JSON.stringify(witness.write)) continue;
    const h=holderOf(ef,book);
    if (!h || display(h)!==witness.holder) continue;
    const assume = x=>({x,reason:'scope',where:ef.write});
    const tests=[...ef.tests,assume(op('!=',h,symbol('msg.sender')))];
    if (ef.grantee) tests.push(assume(op('!=',ef.grantee,zero)));
    const path=pathFacts(tests,book);
    if (path.impossible) continue;
    const policies=path.literals.filter(l=>l.test.reason==='guard' &&
      l.x.policy===witness.policy_identity && l.positive===witness.required_value);
    if (!policies.some(l=>path.equal(l.x.subject,symbol('msg.sender'))) ||
        policies.some(l=>path.equal(l.x.subject,h))) continue;
    // Enforce the joint missing-subject condition, including a disjunction such as
    // 'holder == caller || holder == receiver' on a represented path.
    const outside=policies.map(l=>assume(op('!=',h,l.x.subject)));
    if (pathFacts([...tests,...outside],book).impossible) continue;
    return {witness, declaration:ef.declaration, key_role:ef.object?'owned_token':'debited_holder',
      ownership:ef.object?book:null};
  }
}

function references(a, b, book) {
  const hits=new Map();
  for (const ef of b.effects) {
    if (ef.declaration!==a.declaration || (a.key_role==='owned_token')!==Boolean(ef.object)) continue;
    const h=holderOf(ef,book);
    if (!h) continue;
    const path=pathFacts(ef.tests,book);
    if (path.impossible) continue;
    // Require support on every retained path to this write for this key and operation.
    const groupKey=JSON.stringify([ef.write,ef.kind,key(h)]);
    if (!hits.has(groupKey)) hits.set(groupKey,[]);
    const evidence=[];
    for (const {x,positive,test} of path.literals) {
      if (!['guard','branch'].includes(test.reason) || x.policy!==a.witness.policy_identity ||
          positive!==a.witness.required_value || !path.equal(x.subject,h)) continue;
      evidence.push({policy:x.predicate,policy_identity:x.policy,required_value:positive,subject:display(x.subject),
        holder:display(h),record:ef.slot,declaration:ef.declaration,record_key:display(ef.object||ef.holder),
        effect:ef.kind,write:ef.write,write_path:ef.path,policy_at:x.at,guard_at:test.where,
        guard:display(test.x),bindings:path.bindings,ownership:ef.object?book:null});
    }
    hits.get(groupKey).push(evidence);
  }
  return [...hits.values()].filter(paths=>paths.every(e=>e.length)).flatMap(paths=>unique(paths.flat()));
}

function analyze(units,seeds,anchors) {
  const {views,unresolved}=parseSources(units);
  assert.ok(!unresolved.length && views.every(v=>v.mode==='typed'),'complete typed AST required');
  const index=indexSources(views);
  return seeds.map((group,i)=>{
    const roots=index.roots.filter(r=>r.node.name===group.contract && r.loc.path===group.v1.location[0] &&
      r.loc.startLine===group.v1.location[1]);
    assert.equal(roots.length,1);
    const ctx=callerContext(roots[0],index), book=ownership(ctx);
    const books={balance:ledger(ctx,'balanceOf(address)'), approval:ledger(ctx,'getApproved(uint256)')};
    const flows=new Map();
    const methods=[...ctx.entries.values()].filter(m=>!['view','pure'].includes(m.node.stateMutability)&&!m.node.constant);
    function flow(entry) {
      if (!flows.has(entry.key)) flows.set(entry.key,analyzeEntry(ctx,entry,books));
      return flows.get(entry.key);
    }
    if (!anchors) {
      const entries=[];
      for (const row of group.entries.filter(e=>e.witnesses.length && !e.incomplete.length)) {
        const method=ctx.entries.get(row.signature), a=flow(method);
        assert.deepEqual(row.location,ref(method,method.node));
        if (a.incomplete.length) continue;
        const obligations=unique(row.witnesses.map(w=>anchor(w,a,book)).filter(Boolean));
        if (obligations.length) entries.push({signature:row.signature,location:row.location,obligations});
      }
      return {contract:group.contract,entries};
    }
    assert.equal(anchors[i].contract,group.contract);
    const tasks=new Map();
    for (const row of anchors[i].entries) {
      const method=ctx.entries.get(row.signature), a=flow(method);
      assert.deepEqual(row.location,ref(method,method.node));
      for (const obligation of row.obligations) {
        const w=obligation.witness;
        const taskKey=JSON.stringify([row.location,w.policy_identity,w.required_value,w.holder,obligation.declaration]);
        if (tasks.has(taskKey)) continue;
        const refs=[];
        for (const other of methods) {
          if (other===method || a.calls.has(other.key)) continue;
          const b=flow(other);
          if (b.incomplete.length || b.calls.has(method.key)) continue;
          const evidence=references(obligation,b,book);
          if (evidence.length) refs.push({signature:other.sig,location:ref(other,other.node),evidence});
        }
        if (refs.length) tasks.set(taskKey,{a:row.signature,location:row.location,...obligation,references:refs});
      }
    }
    return {contract:group.contract,tasks:[...tasks.values()],incomplete:[...flows.values()]
      .filter(f=>f.incomplete.length).map(f=>({signature:f.entry.sig,reasons:f.incomplete}))};
  });
}

if (require.main===module) {
  const {units,seeds,anchors}=JSON.parse(fs.readFileSync(0,'utf8'));
  process.stdout.write(JSON.stringify(analyze(units,seeds,anchors))+'\n');
}
module.exports={analyze};

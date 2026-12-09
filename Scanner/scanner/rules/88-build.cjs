const {walk,span,callable,sha}=require('./73-ast.cjs');
const assert=require('node:assert/strict');
function relations(src,key,line,observed){
const all={};
function put(key, relation, witness) {
  const id = sha(JSON.stringify([key, relation])).slice(0,20);
  const rows = all[key] ??= {};
  const row = rows[id] ??= {...relation, evidence:[]};
  assert.deepEqual({...row, evidence:[]}, {...relation, evidence:[]});
  if (!row.evidence.some(w => JSON.stringify(w) === JSON.stringify(witness))) row.evidence.push(witness);
}
  const entries = new Map(), calls = new Map();
  for (const node of walk(src.tree)) {
    const line = src.lineAt(node);
    if (node.nodeType === 'FunctionDefinition') entries.set(line, node);
    if (node.nodeType === 'FunctionCall' && callable(node).nodeType === 'MemberAccess') {
      if (!calls.has(line)) calls.set(line, []);
      calls.get(line).push(node);
    }
  }

    const file=src.sha.slice(0,10), item={line};
    function record(address,effect,use,witness){put(key,{file,address,effect_line:effect,use},witness);}
    for(const c of observed.local||[]) for(const e of c.evidence){
      if(c.sources.length!==1) throw Error('Ambiguous identity source');
      const witness={query_line:c.line,receiver:c.receiver,member:c.member};
      record(c.sources[0],e.line,{kind:e.link},witness);
      directOperands(c.sources[0],e.line,witness);
    }
    for(const trace of observed.traces||[]){
      const sources=trace.filter(s=>s[0]==='source');
      if(sources.length!==1) throw Error('Ambiguous identity trace');
      const address=sources[0][2], end=trace.at(-1), use={kind:end[0],operation:end[2]};
      if(end[0]==='external-argument') use.argument_index_zero_based=end[3];
      record(address,end[1],use,{trace});directOperands(address,end[1],{trace});
    }
    function directOperands(address, effect, witness) {
      const fn = entries.get(item.line);
      if (!fn) return;
      const param = fn.parameters.parameters.find(p => p.name === address);
      for (const call of calls.get(effect) || []) {
        const [lo,hi] = span(fn), [start,end] = span(call);
        if (start < lo || end > hi) continue;
        const member = callable(call);
        for (const [index,arg] of call.arguments.entries()) {
          const same = param && arg.nodeType === 'Identifier' && arg.referencedDeclaration === param.id;
          const sender = address === 'msg.sender' && arg.nodeType === 'MemberAccess' &&
            arg.memberName === 'sender' && arg.expression.name === 'msg';
          if (same || sender) record(address, effect, {kind:'direct-argument',
            operation:src.text(member), argument_index_zero_based:index, source_span:call.src}, witness);
        }
      }
    }
  return all[key];
}
module.exports={relations};

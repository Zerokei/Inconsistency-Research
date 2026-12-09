'use strict';
const assert=require('node:assert/strict');
const test=require('node:test');
const {applyDecisions}=require('./build.cjs');
const packet=(id,incomplete=false)=>({id,coverage:{incomplete,truncated:incomplete}});
const decision=(task_id,extra={})=>({task_id,route:'defer',choice:'compliant',status:'answered',packet_complete:true,...extra});
test('shadow preserves order and packets; apply only defers supported decisions on complete packets',()=>{
  const p=['a','b','c','d','e','f','g'].map(id=>packet(id,id==='b'));
  const r={packets:p,secondaryPackets:[packet('other')]},rows=[decision('a'),decision('b'),
    decision('c',{choice:'insufficient'}),decision('d',{status:'invalid_receipt'}),decision('e',{packet_complete:false}),
    decision('g'),decision('g')];
  const s=applyDecisions(r,rows),a=applyDecisions(r,rows,'apply');
  assert.deepEqual(s.packets,p);assert.deepEqual(s.decider.recommendations,['a']);
  assert.deepEqual(a.packets,p.slice(1));assert.equal(a.decider.deferredPackets[0],p[0]);
  assert.equal(a.secondaryPackets,r.secondaryPackets);
});

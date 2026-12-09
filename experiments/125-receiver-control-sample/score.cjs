'use strict';
const assert=require('node:assert/strict');
const sample=require('./sample.json');
const review=require('./review.json');
const routing=require('../124-receiver-caller-gate/routing.json');
const baseline=require('../124-receiver-caller-gate/results.json');
const gt=new Set(baseline.gt.map(r=>r.id));
const old=new Set(baseline.controls.map(r=>r.id));
assert.deepEqual(sample.map(s=>s.id),review.map(s=>s.id));
const population=routing.filter(r=>!gt.has(r.id));
const byId=new Map(population.map(r=>[r.id,r]));
const counts={}, rows=review.map((r,i)=>{
  const auto=byId.get(r.id);
  counts[r.classification]=(counts[r.classification]||0)+1;
  return {number:i+1,id:r.id,explicit:['address','role'].includes(r.classification),
    recognized:!!auto.authority,deferred:auto.lane==='defer',auto_reason:auto.reason,old_control:old.has(r.id)};
});
function choose(n,k) {
  if(k<0 || k>n) return 0;
  let result=1;
  for(let i=1;i<=k;i++) result*= (n-i+1)/i;
  return result;
}
// Invert both equal-tail tests for simple random sampling without replacement.
function interval(N,n,x) {
  const admitted=[];
  for(let K=0;K<=N;K++) {
    let lower=0,upper=0;
    for(let j=0;j<=n;j++) {
      const p=choose(K,j)*choose(N-K,n-j)/choose(N,n);
      if(j<=x) lower+=p;
      if(j>=x) upper+=p;
    }
    if(Math.min(lower,upper)>=0.025) admitted.push(K);
  }
  return [admitted[0],admitted.at(-1)];
}
const manual=rows.filter(r=>r.explicit);
console.log(JSON.stringify({population:population.length,n:rows.length,projects:new Set(sample.map(s=>s.project)).size,
  counts,explicit:manual.length,recognized_explicit:manual.filter(r=>r.recognized).length,
  recognized_total:rows.filter(r=>r.recognized).length,deferred:rows.filter(r=>r.deferred).length,
  population_recognized:population.filter(r=>r.authority).length,population_deferred:population.filter(r=>r.lane==='defer').length,
  ci95_population_count:interval(population.length,rows.length,manual.length),rows},null,2));

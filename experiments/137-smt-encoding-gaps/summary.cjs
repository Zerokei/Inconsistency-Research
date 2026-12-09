'use strict';
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const {gunzipSync}=require('node:zlib');
const {configurations}=require('./pilot.cjs');
const rows=JSON.parse(gunzipSync(fs.readFileSync(path.join(__dirname,'checks.json.gz'))));
const score=require('../135-always-passing-auth/score.json');
const byCount=(a,b)=>b[1]-a[1] || a[0].localeCompare(b[0],'en');
function tally(values){
  const counts=new Map();
  for(const v of values) counts.set(v,(counts.get(v)||0)+1);
  return Object.fromEntries([...counts].sort(byCount));
}
const distinct=values=>[...new Set(values)];
const families=r=>distinct(r.frontier.map(([family])=>family));
const summary={registry_version:235,bundles:score.bundles,files:score.inputs,checks:score.counts.require+score.counts.ifRevert,
  encoded:score.counts.require+score.counts.ifRevert-rows.length,unencoded:rows.length,
  failed_by_kind:tally(rows.map(r=>r.kind)),failed_by_mode:tally(rows.map(r=>r.mode)),
  first:tally(rows.map(r=>r.primary)),families_per_check:tally(rows.map(r=>String(families(r).length))),
  family_stats:{},pilot:{},identity_call_examples:{}};
assert.equal(rows.length,score.counts.unsupported);
for(const family of Object.keys(tally(rows.flatMap(families)))){
  const hits=rows.filter(r=>families(r).includes(family));
  const tagCounts=tally(hits.flatMap(r=>distinct(r.frontier.filter(([f])=>f===family).map(([,t])=>t))));
  summary.family_stats[family]={
    first:summary.first[family]||0, any:hits.length,
    single_frontier:hits.filter(r=>families(r).length===1).length,
    bundles:distinct(hits.map(r=>r.project)).length,
    tags:tagCounts,
    frequent_expressions:Object.fromEntries(Object.entries(tally(hits.map(r=>r.expression.replace(/\s+/g,' ').trim()))).slice(0,8))
  };
}
for(const key of Object.keys(configurations)){
  const hits=rows.filter(r=>r.pilot.includes(key));
  summary.pilot[key]={newly_representable:hits.length,bundles:distinct(hits.map(r=>r.project)).length,
    by_mode:tally(hits.map(r=>r.mode)),by_primary:tally(hits.map(r=>r.primary))};
}
// Count each check once per label and again in the union. Names select a
// review sample; they make no assumption about the implementations.
const identityNames=['direct:_msgSender','direct:owner','direct:hasRole','member:hasRole','direct:_isApprovedOrOwner'];
for(const label of [...identityNames,'union']){
  const hits=rows.filter(r=>r.frontier.some(([family,tag])=>
    family==='call' && (label==='union' ? identityNames.includes(tag) : tag===label)));
  summary.identity_call_examples[label]={checks:hits.length,bundles:distinct(hits.map(r=>r.project)).length};
}
const examples={
  identifier_compared_to_address_zero:r=>r.pilot.includes('address') &&
    /^[A-Za-z_$][\w$]*\s*(?:==|!=)\s*address\s*\(\s*0\s*\)$/.test(r.expression.trim()),
  index_with_msg_sender:r=>r.pilot.includes('read') && /\[\s*msg\s*\.\s*sender\s*\]/.test(r.expression),
  owner_equals_sender_helper:r=>r.expression.replace(/\s+/g,'')==='owner()==_msgSender()',
};
summary.spelling_examples={};
for(const [label,matches] of Object.entries(examples)){
  const hits=rows.filter(matches);
  summary.spelling_examples[label]={checks:hits.length,bundles:distinct(hits.map(r=>r.project)).length};
}
for(const r of rows){
  for(const [a,sa] of Object.entries(configurations)){
    if(!r.pilot.includes(a)) continue;
    for(const [b,sb] of Object.entries(configurations)){
      if(sa.every(s=>sb.includes(s))) assert(r.pilot.includes(b),'Pilot combinations not monotonic: '+r.file+':'+r.line);
    }
  }
}
assert.equal(Object.values(summary.first).reduce((a,b)=>a+b,0),rows.length);
console.log(JSON.stringify(summary,null,2));

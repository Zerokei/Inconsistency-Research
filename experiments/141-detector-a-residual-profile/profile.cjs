'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {gunzipSync} = require('node:zlib');
const cfg = require('./manifest.json');
const sha = data => createHash('sha256').update(data).digest('hex');
const read = file => fs.readFileSync(path.resolve(__dirname,file));
function pinned(file,digest) {
  const bytes = read(file);
  assert.equal(sha(bytes),digest,file);
  return bytes;
}
const unpack = bytes => JSON.parse(gunzipSync(bytes));
const rows = unpack(pinned(cfg.population,cfg.population_sha256));
const probes = unpack(pinned(cfg.coverage_probe,cfg.coverage_probe_sha256));
const inventory = JSON.parse(pinned(cfg.inventory,cfg.inventory_sha256));
assert.equal(sha(gunzipSync(read(cfg.registry_snapshot))),cfg.registry_sha256);
const position = r => [r.project,r.path??r.file,r.src,r.ordinal];
const positionKey = r => JSON.stringify(position(r));
const unique = items => [...new Set(items)];
const sum = items => items.reduce((s,n)=>s+n,0);
const text = r => r.condition.trim();
const count = (rs,get) => {
  const map = new Map();
  for (const r of rs) {const k=get(r);map.set(k,(map.get(k)||0)+1);}
  return Object.fromEntries([...map].sort((a,b)=>b[1]-a[1] || String(a[0]).localeCompare(String(b[0]),'en')));
};
const breadth = rs => ({positions:rs.length,bundles:unique(rs.map(r=>r.project)).length,distinct_texts:unique(rs.map(text)).length});
const families = r => unique(r.failed.map(f=>f.family));
const names = ['direct:_msgSender','direct:owner','direct:hasRole','member:hasRole','direct:_isApprovedOrOwner'];
const explicitSender = r => /\bmsg\s*\.\s*sender\b|\b_msgSender\s*\(/.test(r.condition);
const features = {
  explicit_sender:explicitSender,
  identity_helpers:r=>r.failed.some(f=>names.includes(f.tag)),
  repeated_index:r=>r.failed.some(f=>f.family==='index' && /\]\s*\[/.test(f.expression)),
  integer_bounds:r=>r.failed.some(f=>/^type\(u?int\d*\)\.(?:min|max)$/.test(f.expression))
};
const primary = count(rows,r=>r.primary);
const classes = Object.fromEntries(Object.entries(primary).map(([k,n])=>[k,{
  primary:n,any:rows.filter(r=>families(r).includes(k)).length,...breadth(rows.filter(r=>r.primary===k))
}]));
const byProject = count(rows,r=>r.project);
const occurrences = count(rows,text);
const repeatedAcrossBundles = new Map();
for (const r of rows) {
  if (!repeatedAcrossBundles.has(text(r))) repeatedAcrossBundles.set(text(r),new Set());
  repeatedAcrossBundles.get(text(r)).add(r.project);
}
const past = new Map(probes.map(p=>[positionKey(p),p]));
assert.equal(unique(rows.map(positionKey)).length,2897);
const pairedProbes=rows.map(r=>{
  const p=past.get(positionKey(r));assert.equal(p.expression,r.condition);assert(!p.pilot.includes('address_read'));return p;
});
assert.equal(probes.filter(p=>!p.pilot.includes('address_read')).length,rows.length);
const labels=new Map();
const validLabels=new Set(['caller','participant','numeric','state','temporal','integration']);
for(const line of read('sample-review.txt').toString().split('\n').filter(s=>s && !s.startsWith('#'))){
  const match=/^([\da-f]{8}) (\w+) (.+)$/.exec(line);
  assert(match && validLabels.has(match[2]) && !labels.has(match[1]),line);
  labels.set(match[1],{label:match[2],reason:match[3]});
}
const ranked=rows.map(r=>({r,hash:sha(JSON.stringify([cfg.seed,...position(r)]))}))
  .sort((a,b)=>a.hash.localeCompare(b.hash,'en'));
assert.equal(unique(ranked.map(x=>x.hash.slice(0,8))).length,rows.length);
assert.equal(labels.size,cfg.sample_size);
const sourceFiles=new Map();
const specs=inventory.projects.flatMap(p=>p.source_files);
const sample=ranked.slice(0,cfg.sample_size).map(({r,hash})=>{
  const label=labels.get(hash.slice(0,8));assert(label,hash);
  if(!sourceFiles.has(r.path)){
    const spec=specs.find(s=>s.path===r.path);
    sourceFiles.set(r.path,pinned(path.join('../..',r.path),spec.sha256));
  }
  const [start,len]=r.src.split(':').map(Number);
  assert.equal(sourceFiles.get(r.path).subarray(start,start+len).toString(),r.condition);
  return {hash,project:r.project,path:r.path,line:r.line,condition:r.condition,...label,sender_spelling:explicitSender(r)};
});
const related=sample.filter(s=>s.label==='caller' || s.label==='participant');
const percentInterval = (x,n) => {
  const z=1.959963985,p=x/n,den=1+z*z/n;
  const center=(p+z*z/(2*n))/den, delta=z*Math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den;
  return [center-delta,center+delta].map(v=>Number((v*100).toFixed(1)));
};
const counts=Object.values(occurrences);
const summary={
  registry:cfg.registry_version,total_bundles:inventory.projects.length,...breadth(rows),primary:classes,
  kinds:count(rows,r=>r.kind),ast_modes:count(rows,r=>r.mode),visible_families:count(rows,r=>families(r).length),
  visible_nodes:count(rows,r=>r.failed.length),highest_volume_bundles:Object.entries(byProject).slice(0,5),
  singleton_texts:counts.filter(n=>n===1).length, positions_in_repeated_texts:sum(counts.filter(n=>n>1)),
  positions_with_text_in_multiple_bundles:rows.filter(r=>repeatedAcrossBundles.get(text(r)).size>1).length,
  frequent_conditions:Object.entries(occurrences).slice(0,10).map(([condition,n])=>({condition,positions:n,bundles:repeatedAcrossBundles.get(condition).size})),
  features:Object.fromEntries(Object.entries(features).map(([name,f])=>[name,breadth(rows.filter(f))])),
  historical_whole_condition_probes:Object.fromEntries(['combined','bounds','all_four'].map(k=>[k,pairedProbes.filter(p=>p.pilot.includes(k)).length])),
  review:{sample_size:sample.length,sample_bundles:unique(sample.map(r=>r.project)).length,labels:count(sample,s=>s.label),
    caller_or_participant:related.length,approximate_wilson95_percent:percentInterval(related.length,sample.length),
    sender_spelling_matches:sample.filter(s=>s.sender_spelling).length,sender_spelling_in_related:related.filter(s=>s.sender_spelling).length},
  sample
};
console.log(JSON.stringify(summary,null,2));

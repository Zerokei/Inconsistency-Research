// Run on one neutral source bundle. No case identifier or evaluation file is accepted.
'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const assert = require('node:assert/strict');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {callerContext,indexSources} = require('../146-chiral-path-retrieval/graph.cjs');
const {rankedExternal} = require('./external.cjs');
const {filtered} = require('./guards.cjs');
const read = file=>JSON.parse(fs.readFileSync(file,'utf8'));

function localPairs(folder) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(),'local-pair-input-'));
  try {
    const input = path.join(tmp,'input'), output = path.join(tmp,'output');
    fs.mkdirSync(input);
    fs.symlinkSync(folder,path.join(input,'bundle'),'dir');
    const run = (file,...args)=>execFileSync(process.execPath,[path.join(__dirname,'..',file),...args],
      {encoding:'utf8',maxBuffer:64*1024*1024});
    run('176-common-write-pairs/rank.cjs',input,output);
    const file = path.join(output,'bundle.json');
    return {baseline:read(file),local:JSON.parse(run('196-guarded-write-pairs/rank.cjs',folder,file))};
  } finally {
    fs.rmSync(tmp,{recursive:true,force:true});
  }
}

function detect(folder) {
  const {baseline,local} = localPairs(folder);
  const units = read(path.join(folder,'units.json')).map(spec=>{
    const bytes = fs.readFileSync(path.join(folder,spec.path));
    assert.equal(createHash('sha256').update(bytes).digest('hex'),spec.sha256);
    return {...spec,text:bytes.toString()};
  });
  const {views,unresolved} = parseSources(units);
  assert.deepEqual(unresolved,[]);
  const index = indexSources(views);
  const contexts = baseline.contracts.map(c=>{
    const r = index.roots.find(x=>x.node.name===c.contract && x.loc.path===c.unit && x.loc.startLine===c.start);
    return callerContext(r,index);
  });
  return baseline.contracts.map((c,i)=>{
    const ctx = contexts[i];
    const methods = c.entries.map(e=>ctx.entries.get(e.signature));
    const cross = rankedExternal(ctx,methods,contexts);
    const rows = local[i].ranked.map(r=>({kind:'local',directions:r.directions}));
    const unordered = (a,b)=>[a,b].sort().join('|');
    const byPair = new Map(rows.map(r=>[unordered(r.directions[0].a,r.directions[0].b),r]));
    for (const {a,b,kind,evidence,sameNumericParameter} of cross.ranked) {
      const key = unordered(a,b);
      const dir = {a,b,evidence,sameNumericParameter};
      if (byPair.has(key)) {
        const existing = byPair.get(key);
        const prior = existing.directions.find(d=>d.a===a && d.b===b);
        if (prior) prior.evidence.push(...evidence);
        else existing.directions.push(dir);
      } else {
        const row = {kind,directions:[dir]};
        byPair.set(key,row);
        rows.push(row);
      }
    }
    for (const row of rows) {
      for (const dir of row.directions) {
        const a=ctx.entries.get(dir.a), b=ctx.entries.get(dir.b);
        dir.locations={a:[a.loc.path,a.loc.startLine],b:[b.loc.path,b.loc.startLine]};
        dir.evidence=filtered(ctx,a,dir.evidence);
      }
      row.directions=row.directions.filter(d=>d.evidence.length);
    }
    return {contract:c.contract,unit:c.unit,start:c.start,entryCount:methods.length,
      unresolvedCalls:cross.unresolved,candidates:rows.filter(r=>r.directions.length)};
  });
}
if (require.main===module) {
  const folder = path.resolve(process.argv[2]);
  console.log(JSON.stringify(detect(folder),null,2));
}
module.exports={detect};

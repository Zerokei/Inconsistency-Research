import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
const dir=path.dirname(new URL(import.meta.url).pathname);
const run='experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot';
const data=JSON.parse(fs.readFileSync(path.join(dir,'pairs.json'),'utf8'));
const cases=JSON.parse(fs.readFileSync('vulnerability-atlas/content/cases.json','utf8'));
const splits=JSON.parse(fs.readFileSync(run+'/protocol/family-split.v1.json','utf8')).cases;
const errors=[];let files=0,anchors=0;
const relative=p=>typeof p==='string'&&!path.isAbsolute(p)&&!p.split('/').includes('..');
for(const p of data.pairs){
 if(!cases.some(c=>c.id===p.case_id&&c.dataset==='Code4rena'))errors.push(p.case_id+': unknown C4 case');
 const sp=splits.find(s=>s.case_id===p.case_id);
 if(!sp||p.family!==sp.family||p.split!==sp.split)errors.push(p.case_id+': family/split mismatch');
 for(const e of p.evidence_refs||[])if(!relative(e)||!fs.existsSync(e))errors.push(p.case_id+': evidence '+e);
 for(const side of ['buggy','fixed']){
  const s=p.sources[side];
  if(!relative(s.source_root)||!fs.existsSync(s.source_root))errors.push(p.case_id+': source root '+s.source_root);
  const prov=JSON.parse(fs.readFileSync(s.source_provenance,'utf8'));
  if(prov.revision!==s.revision||prov.repository!==s.repository)errors.push(p.case_id+': revision mismatch '+side);
  for(const f of s.files){
   files++;const b=fs.readFileSync(f.path);
   if(!relative(f.path)||crypto.createHash('sha256').update(b).digest('hex')!==f.sha256)errors.push(p.case_id+': file hash '+f.path);
  }
  for(const a of p.source_evidence[side]){
   anchors++;
   if(a.status==='not_found'){errors.push(p.case_id+': missing anchor');continue;}
   const line=fs.readFileSync(a.path,'utf8').split('\n')[a.line-1]?.trim();
   if(line!==a.text)errors.push(p.case_id+': source line mismatch '+a.path+':'+a.line);
  }
 }
}
const result={checked_at:new Date().toISOString(),checks:'Stable C4 IDs, canonical family split, real relative source/evidence paths, official revision provenance, local file SHA-256 and exact source-line anchors. This does not compile contracts, verify full dependency closure or judge detector outputs.',pair_targets:data.pairs.length,project_families:[...new Set(data.pairs.map(p=>p.family))].length,unique_source_revisions:[...new Set(data.pairs.flatMap(p=>Object.values(p.sources).map(s=>s.repository+'@'+s.revision)))].length,source_files_checked:files,line_anchors_checked:anchors,detector_outputs_accessed:false,errors,passed:!errors.length};
fs.writeFileSync(path.join(dir,'acquisition-check.v1.json'),JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify(result,null,2));if(errors.length)process.exitCode=1;

import fs from 'node:fs';
import path from 'node:path';

const root = process.cwd();
const out = path.join(root, 'experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/dc');
const cases = JSON.parse(fs.readFileSync(path.join(root, 'vulnerability-atlas/content/cases.json'), 'utf8'));
const details = JSON.parse(fs.readFileSync(path.join(root, 'vulnerability-atlas/content/detail-pages.json'), 'utf8'));
const priority = ['GYM Network', 'TIME / TokenERC20', 'Reaper Farm / ReaperVaultV2', 'BancorNetwork', 'The Sandbox / Land', 'DODO VendingMachine', '88mph / NFT', 'TempleDAO / StaxLPStaking', 'Pickle Finance / ControllerV4'];
const records = cases.filter(c => c.dataset !== 'Code4rena').map(c => {
  const d = details[c.id] || {};
  const sources = d.primarySources || [];
  const all = sources.map(x => ({label:x.label || '',url:x.url || ''}));
  const fixRefs = all.filter(x => /修复|补丁|fix|patch|v4\.9\.5|github\.com\/[^/]+\/[^/]+\/(?:commit|pull)\//i.test(x.label+' '+x.url));
  const local = (c.snippets || []).filter(x=>x.path).map(x=>'vulnerability-atlas/'+x.path);
  return {
    case_id:c.id,project:c.project,audit:c.audit,family:c.project.split(' / ')[0].split(' · ')[0],target:c.title,
    buggy_refs:[{kind:'existing_dataset_candidate',path:'datasets/'+c.audit+'/source_code',revision_verified:false},...local.map(p=>({kind:'existing_supplemental_source',path:p,revision_verified:false})),...all.filter(x=>!fixRefs.includes(x)).map(x=>({kind:'reference',...x}))],
    fix_refs:fixRefs.map(x=>({kind:'reference_to_verify',...x})),
    status:fixRefs.length?'fix_reference_unverified':'buggy_only_no_fix_reference_in_existing_record',
    notes:['Inventory only: the existing source has not yet been verified as vulnerable rather than already fixed.','Existing website status and research classifications are not modified.','Advice, upstream reference patches and deployed project fixes must be distinguished before pair admission.'],
    priority:priority.includes(c.project)?priority.indexOf(c.project)+1:100
  };
}).sort((a,b)=>a.priority-b.priority||a.case_id.localeCompare(b.case_id));
fs.mkdirSync(out,{recursive:true});
fs.writeFileSync(path.join(out,'candidates.json'),JSON.stringify({version:1,generated_at:new Date().toISOString(),source:'read-only vulnerability-atlas/content/cases.json + detail-pages.json',selection_rule:'All non-Code4rena database entries; known source/provenance and real fix references first; no detector output used.',candidates:records},null,2)+'\n');
console.log(JSON.stringify({count:records.length,with_fix_reference:records.filter(x=>x.fix_refs.length).length,priority:records.filter(x=>x.priority<100).map(x=>({case_id:x.case_id,project:x.project,fix_refs:x.fix_refs}))},null,2));

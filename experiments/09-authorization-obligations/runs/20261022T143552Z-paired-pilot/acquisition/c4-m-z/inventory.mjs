import fs from 'node:fs';
import path from 'node:path';
const out = path.dirname(new URL(import.meta.url).pathname);
const cases = JSON.parse(fs.readFileSync('vulnerability-atlas/content/cases.json','utf8'));
const pages = JSON.parse(fs.readFileSync('vulnerability-atlas/content/detail-pages.json','utf8'));
const cls = JSON.parse(fs.readFileSync('vulnerability-atlas/content/classification.json','utf8'));
const family = id => id.startsWith('maia-') ? 'maia-dao' : id.startsWith('vader-') ? 'vader' : id.startsWith('pooltogether-') || id==='vault-h4' ? 'pooltogether' : id.startsWith('traitforge-') ? 'traitforge' : id.startsWith('stader-') ? 'stader' : id.startsWith('mimo-') ? 'mimo' : id.replace(/-[hmv]\d.*$/,'');
const selected = cases.filter(c=>c.dataset==='Code4rena' && /^[m-z]/.test(c.id)).sort((a,b)=>a.id.localeCompare(b.id));
const candidates = selected.map(c=>{
  const p=pages[c.id]||{};
  const sources=p.primarySources||[];
  const buggy=sources.filter(s=>/github\.com\/.+\/blob\//.test(s.url||'') && !/修复|fix|后续|演进|最终管理/i.test(s.label||''));
  const fixes=sources.filter(s=>/github\.com\//.test(s.url||'') && (/\/commit\/|\/pull\//.test(s.url||'') || /修复|fix|后续|演进|最终管理/i.test(s.label||'')));
  return {case_id:c.id, project:c.project, audit:c.audit, family:family(c.id), target:cls.decisions[c.id]?.summary||c.shortDescription||c.title, buggy_refs:buggy, fix_refs:fixes, status:fixes.length?'fix_reference_pending_verification':'buggy_only_pending_fix_search', notes:['Database labels and status remain read-only; candidate acquisition status is independent.','No detector output was consulted.','Official fixed revision, target elimination and complete dependency closure have not yet been verified.']};
});
fs.writeFileSync(path.join(out,'candidates.json'),JSON.stringify({version:1,created_at:new Date().toISOString(),reference_classification_version:cls.version,selection:'All Code4rena cases with stable caseId first letter m–z; alphabetical inventory, prioritize distinct families with explicit official fix evidence before outcomes are observed.',candidates},null,2)+'\n');
console.log(JSON.stringify({candidates:candidates.length,families:[...new Set(candidates.map(c=>c.family))].length,explicit_fix_references:candidates.filter(c=>c.fix_refs.length).map(c=>c.case_id)},null,2));

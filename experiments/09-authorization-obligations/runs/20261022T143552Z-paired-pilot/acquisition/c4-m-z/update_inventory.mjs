import fs from 'node:fs';
import path from 'node:path';
const dir=path.dirname(new URL(import.meta.url).pathname);
const run='experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot';
const inventory=JSON.parse(fs.readFileSync(path.join(dir,'candidates.json'),'utf8'));
const pairs=JSON.parse(fs.readFileSync(path.join(dir,'pairs.json'),'utf8')).pairs;
const splits=JSON.parse(fs.readFileSync(run+'/protocol/family-split.v1.json','utf8')).cases;
const notes={
 'vault-h4':['official_fix_pending_source_review','Official merged GenerationSoftware/pt-v5-vault PR7 metadata saved; audited source is pinned. Full source pair review remains pending.'],
 'rubicon-m31':['fix_partial_or_policy_unresolved','Full upstream target source at 37c91504 confirms public insert and the derived unsorted offer override are commented out, but SimpleMarket still supplies inherited public four-argument offer and make routes to it. Original insert-based exploitation appears blocked; complete repair of the broader unsorted-creation authorization rule remains unresolved. Not a main target-negative pair.'],
 'sofa-h1':['fix_reference_pending_target_scope_review','Real upstream minimum-share commit 0c389bcdfcb32c66b3e72c13f89880c292f6b848 verified as a patch; full target elimination not reviewed. Existing issue is share inflation, not automatically an authorization positive.'],
 'quickswap-h1':['subsequent_evolution_pending_target_review','Official later Algebra commits remove cooldown checks/state. They are not explicitly identified as a dedicated C4 H-01 patch. Target behavior and scope need review; do not infer historical deployments were upgraded.'],
 'yield-m7':['subsequent_evolution_pending_target_review','Original sponsor comment gives a proposal, not an implemented revision. Separate official factory evolution 150097e44ba86e11e369f2734ac973ed7eb60c90 found; full original/final workflow and CREATE/CREATE2 behavior not yet reviewed.'],
 'maia-2023-05-h18':['out_of_core_fix_reference_available','Evidence references a later official RootBridgeAgent revision. Existing reanalysis attributes the target to reentrancy/state ordering rather than permissionless factory access; not a confirmed AC positive. Same already-covered Maia family.'],
 'maia-2023-05-h30':['official_no_old_implementation_fix','Existing ledger records sponsor confirmation followed by migration rather than repairing the old AMM. An author’s collect-from-msg.sender suggestion is not a real fixed version.'],
 'maia-2023-09-h1':['buggy_only_pending_fix_search','Pinned original VirtualAccount source found; no verified official fixed revision acquired. Same Maia family.'],
 'maia-2023-09-h2':['buggy_only_pending_fix_search','Pinned original cross-chain identity code found; no verified official fixed revision acquired. Same Maia family.'],
 'salty-h1':['official_fix_reference_unavailable','Sponsor comments link othernet-global/salty-io commits 534d04a40c9b5821ad4e196095df70c0021d15ab and 5766592880737a5e682bb694a3a79e12926d48a5. Both GitHub commit API retrievals returned 404; no source pair is claimed.'],
 'ondo-m1':['policy_intended_behavior_no_positive_pair','Existing evidence records project-intended KYC behavior. A lack of a remedy is not proof of an authorization bug, and no negative/positive pair is assigned.'],
 'verwa-h7':['buggy_revision_not_established','Existing reference states the frozen source already contains the epoch-cursor repair. The current dataset must not be treated as buggy without obtaining and verifying an earlier implementation.'],
 'stader-m11':['buggy_only_economic_scope_review','Original source and finding are traceable, but no specific real target fix acquired. Historical reward accounting needs a separate scope decision; same Stader family.'],
 'munchables-h1':['buggy_only_pending_fix_search','C4 LockManager history contains the contest initialization only. No official fixed implementation was established; a guessed upstream repository returned 404.'],
 'traitforge-h6':['buggy_only_pending_fix_search','Original source and finding confirmed. No official fixed source/revision found in available primary references.'],
 'traitforge-m17':['buggy_only_pending_fix_search','Original source and finding confirmed. No official fixed source/revision found in available primary references.'],
 'traitforge-m8':['buggy_only_pending_fix_search','Original source and finding confirmed. Sponsor/judge discussion supports the missing path but does not supply a verified implemented fix.'],
 'malt-m5':['buggy_only_policy_and_witness_review','Available evidence includes a source-level economic simulation and the original same-block restriction issue; no verified official fixed revision acquired. Do not equate a simulated added impact with an executed exploit.'],
 'spartan-m3':['buggy_only_pending_fix_search','Original finding acknowledges validity and gives a mitigation; no official fixed revision established. A guessed upstream repository retrieval returned 404.'],
 'unlock-m8':['buggy_only_pending_fix_search','Original PublicLock/Unlock snapshots and finding are pinned. Generic current upstream evolution is not sufficient to label a specific revision a complete fix.'],
 'tapioca-h19':['official_source_reference_unavailable','Pinned original tap-token-audit source is referenced in the database; the official upstream history endpoint returned 404 in this acquisition session. No fixed source pair is claimed.'],
 'yieldy-m11':['buggy_only_non_ac_boundary','Existing reanalysis treats the zero-recipient check omission as address validation rather than allowance/role bypass; no verified official fixed revision acquired.']
};
const candidates=inventory.candidates.map(c=>{
 const pair=pairs.find(p=>p.case_id===c.case_id), split=splits.find(s=>s.case_id===c.case_id);
 const [status,note]=pair?['target_pair_verified_input_pending','Target source transition reviewed; source/dependency qualification and any detector run remain separate.']:(notes[c.case_id]||['buggy_only_pending_fix_search','Original primary source exists; no verified real fixed revision has been established.']);
 return {...c,family:split?.family||c.family,status,notes:[...c.notes,note],pair_review:pair?`experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/c4-m-z/pair.review.${c.case_id}.v1.json`:null};
});
let recordVersion=1;while(fs.existsSync(path.join(dir,`candidates.enriched.v${recordVersion}.json`)))recordVersion++;
const result={version:recordVersion,created_at:new Date().toISOString(),original_inventory:run+'/acquisition/c4-m-z/candidates.json',purpose:'Acquisition qualification only; no detector results consulted and no formal labels changed.',detector_outputs_accessed:false,reference_classification_version:150,candidates};
fs.writeFileSync(path.join(dir,`candidates.enriched.v${recordVersion}.json`),JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({candidates:candidates.length,target_pairs:pairs.length,families:[...new Set(pairs.map(p=>p.family))].length,remaining:candidates.filter(c=>!c.pair_review).length},null,2));

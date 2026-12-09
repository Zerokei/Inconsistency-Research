import json,hashlib,copy
from pathlib import Path
from datetime import datetime,timezone
n=Path('experiments/09-authorization-obligations/runs/20261023T005540Z-validation-supplement');p=n/'evaluation/review-packages';r=n/'evaluation/reviews';prefix='val-supp-root-wave03';pkg=p/(prefix+'.candidates.json');a=json.loads(pkg.read_text());reports={x['report_id']:x for x in a['reports']};sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
old=[]
for name in ['val-supp-root-wave01','val-supp-root-wave02']:
 path=r/(name+'.candidate-review.v1.json')
 for x in json.loads(path.read_text())['candidates']:old.append((x,path))
reuse={'candidate-14dd7967fd1a':'candidate-7ac40e8b6535','candidate-1a50547596cc':'candidate-7bcca7445eda','candidate-38232cb5b1c5':'candidate-d24d363b0a02','candidate-6a010461124a':'candidate-38ca8362a2f2','candidate-89731d9a862f':'candidate-d3a6a5e12cc4','candidate-f5bfdeeae6d5':'candidate-cd860a5a7bb3'}
rows=[]
for c in a['candidates']:
 origin=json.loads(Path(reports[c['report_id']]['origin_manifest']).read_text());files={f['neutral_file']:f for f in origin['source_files']}
 def ev(unit,lo,hi,claim):
  f=files[unit];path=Path(f['source_path']);assert sha(path)==f['sha256'];lines=path.read_text().splitlines();assert 1<=lo<=hi<=len(lines)
  return dict(neutral_file=unit,path=str(path),sha256=f['sha256'],line=lo,end_line=hi,excerpt='\n'.join(lines[lo-1:hi]),claim=claim)
 if c['candidate_id'] in reuse:
  first,path=next((x,z) for x,z in old if x['candidate_id']==reuse[c['candidate_id']]);row=copy.deepcopy(first);row.update(candidate_id=c['candidate_id'],report_id=c['report_id'],input_id=c['input_id']); row['reused_first_review']={'path':str(path),'sha256':sha(path),'candidate_id':first['candidate_id'],'scope':'Same specific claim; every cited actual file SHA256 checked against current supplied input origin. No deployment exposure inferred.'}
  new=[]
  for x in row['source_evidence']:
   f=files[x['neutral_file']]
   shift=0
   if f['sha256']!=x['sha256']:
    assert c['candidate_id']=='candidate-6a010461124a' and x['neutral_file']=='unit_037.sol'
    shift=3
    row['reused_first_review']['source_difference']='Only separate DVM init gained three guard lines; its chain/contract domain construction remains unchanged at +3. Full source diff reviewed; LP Uniswap file exact SHA unchanged.'
   new.append(ev(x['neutral_file'],x['line']+shift,x['end_line']+shift,x['claim']))
  row['source_evidence']=new
 elif c['candidate_id'] in ['candidate-10ddaa08562c','candidate-f23651b72d1d']:
  row={k:c[k] for k in ['candidate_id','report_id','input_id']};row.update(verdict='confirmed_true',root_cause_group='bego-empty-signature-authorizes-mint',rationale='Both complete variants gate mint with equal-length signature arrays and universal signer membership but require no element. Empty arrays skip recovery and membership; unused hash, nonzero receiver and small amount reach _mint without credential. At least some signer authorization is independently established by owner-managed membership and the isSigned modifier; no undocumented quorum threshold is assumed.',source_evidence=[ev('unit_001.sol',1210,1258,'Complete public mint modifier/admission/commit path accepts zero credential.'),ev('unit_001.sol',1126,1142,'Internal mint checks nonzero account and supply arithmetic, not signer identity.'),ev('unit_001.sol',1270,1282,'Signer grants/revocations are owner-only.'),ev('unit_002.sol',1205,1254,'Equivalent complete path in second production source variant.')],preconditions=['Unused transaction-hash string.','Nonzero receiver and finite small amount under SafeMath limits.'],counterevidence=['One-signature/quorum policy unspecified; zero credentials bypass the implemented signer membership independently of threshold.','Hash consumption does not authorize first use.','Signer registry need not be empty; no membership query executes even when populated.'])
 else:
  assert c['candidate_id']=='candidate-7579a4ca7a81'
  row={k:c[k] for k in ['candidate_id','report_id','input_id']};row.update(verdict='confirmed_true',root_cause_group='dodo-membership-registry-uint8-wrap',rationale='An authorized addition of 256 distinct valid sources creates registry state its own uint8 aggregator cannot evaluate: at255 the increment wraps to0 in Solidity0.6.9, so any permission evaluation runs out of gas rather than returning the configured positive membership. MemPermission explicitly makes the aggregate the eligibility predicate, closing an AC/B7 denial beyond generic performance concerns. Owner may restore state, but the qualifying user cannot complete the configured gate until then.',source_evidence=[ev('unit_013.sol',19,56,'Unbounded distinct owner registration and uint8 aggregation loop; early-index removal can restore.'),ev('unit_014.sol',15,26,'Registered-source membership aggregate is the permission predicate.'),ev('unit_007.sol',30,43,'Concrete CP bidder eligibility controls bid commitment before minting shares.')],preconditions=['Owner registers256distinct functioning source contracts and valid weights.','Configured sources and weights give the affected user a level at or above the MemPermission threshold.','MemPermission uses this registry and guards an otherwise business-valid operation.'],counterevidence=['No unauthorized administrative change alleged; this is failure to preserve evaluation of a permitted configuration.','A valid finite sum and threshold can be chosen; the defect is index wrap, not token overflow or a guessed gas threshold.','Owner can remove a source at a reachable index, so permanent system destruction is not claimed.','Same root can cause remove of later entries to fail; not counted as another independent cause.'])
 row.update(reviewer='assistant/root',scope='Static conditional source/component assessment; no EVM, human review or deployed exposure claim.',requires_independent_second_review_if_non_GT_true=True)
 rows.append(row)
value={'created_at':datetime.now(timezone.utc).isoformat(),'package_path':str(pkg),'package_sha256':sha(pkg),'method':'Current-package source-first pass saved before opening current private maps/GT. Root has parent GT and prior-wave knowledge; no full blindness claim. Reused exact-source claims explicitly linked and all evidence rehashed in current origin.','counts':{'confirmed_true':len(rows)},'candidates':rows}
with (r/(prefix+'.candidate-review.v1.json')).open('x') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
print('saved',len(rows))

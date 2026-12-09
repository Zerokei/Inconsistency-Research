"""Target matching only after the immutable source-first record was saved."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[6]
RUN=ROOT/'experiments/09-authorization-obligations/runs/20261023T005540Z-validation-supplement'
OLD=ROOT/'experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot'
HERE=RUN/'evaluation/reviews'
PRE='val-supp-b-wave03'
FIRST=HERE/(PRE+'.candidate-review.v1.json')
FIRST_SHA='afdc8a2fedf772a5b5c03c7a45b8cf308346dc10527faa3dc1870bffa92fc6f0'
PRIVATE=RUN/'evaluation/review-packages'/(PRE+'.private-map.json')
REPORT=RUN/'evaluation/review-packages'/(PRE+'.report-private-map.json')
GT=OLD/'protocol/val-final-v1.freeze.json'


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rel(p):return str(p.relative_to(ROOT))
def proof(p,s,t,claim):
    return {'file':rel(p),'source_sha256':sha(p),'line_start':s,'line_end':t,'evidence':claim,'source_excerpt':'\n'.join(p.read_text().splitlines()[s-1:t])}


assert sha(FIRST)==FIRST_SHA
first=json.loads(FIRST.read_text())
mapping={x['candidate_id']:x for x in json.loads(PRIVATE.read_text())}
reports=json.loads(REPORT.read_text())
cases={x['case_id']:x for x in json.loads(GT.read_text())['cases']}
matches={
 'candidate-00e7a0a27b38':'dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report',
 'candidate-2cf00fc23501':'behodler-h1',
 'candidate-25b2e446ac74':'dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report',
 'candidate-4fdb172c8c03':'dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report',
 'candidate-6a7bea218742':'dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report',
 'candidate-049d1763e51b':'dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report',
 'candidate-c5d76d5c5aa6':'stader-h1',
 'candidate-95afd1c0f0ed':'dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report',
 'candidate-ca190442301d':'dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report'
}
decisions=[]
for c in first['candidate_reviews']:
    bind=mapping[c['candidate_id']];assert c['report_id']==bind['report_id'] and c['input_id']==bind['input_id']
    matched=[matches[c['candidate_id']]] if c['candidate_id'] in matches else []
    second=c['verdict']=='confirmed_true' and not matched
    row={**c,**{k:bind[k] for k in ('request_id','finding_id','arm','split')},
      'source_first_verdict':c['verdict'],'source_first_rationale':c['rationale'],
      'matched_target_case_ids':matched,'requires_independent_second_review':second,
      'adjudication_status':'pending_independent_second_review' if second else 'source_review_complete',
      'first_review':{'path':rel(FIRST),'sha256':FIRST_SHA},'source_first_truth_changed_after_unblinding':False}
    if second:
        row['verdict']='unresolved';row['rationale']='Original source-first T and evidence retained. Effective U pending independent second review, including explicit same-root proof associations; same-reviewer reuse does not count as second review and observations are not deleted across reports/arms.'
    decisions.append(row)

stader=OLD/'acquisition/shared/stader/7566b5a35f32ebd55d3578b8bd05c038feb7d9cc/contracts/StaderConfig.sol'
bancor=OLD/'acquisition/dc/snapshots/bancor/47d8663d720d49aed55710039875070d514baca4/solidity/contracts/utility/TokenHandler.sol'
arbiter=OLD/'acquisition/shared/behodler/6114b93033cb3e5629528bba1f5b88ee920a5844/contracts/DAO/FlashGovernanceArbiter.sol'
targets=[]
for r in reports:
    for t in r['targets']:
        case=cases[t['case_id']];assert case['sources'][t['version']]['input_id']==r['input_id']
        candidates=[x for x in decisions if x['report_id']==r['report_id']]
        matched=[x for x in candidates if t['case_id'] in x['matched_target_case_ids']]
        row={**{k:r[k] for k in ('report_id','request_id','input_id','arm','split')},**t,
          'target_rule':case['target_rule'],'reviewer':'assistant/stress_test','runtime_status':'ok','parsed_status':'completed',
          'target_abstention':False,'supporting_finding_ids':[],'supporting_candidate_ids':[],
          'first_review_sha256':FIRST_SHA,'target_reference':{'path':rel(GT),'sha256':sha(GT)}}
        if matched:
            assert len(matched)==1 and matched[0]['verdict']=='confirmed_true'
            m=matched[0];row.update(reported=True,supporting_finding_ids=[m['finding_id']],supporting_candidate_ids=[m['candidate_id']],
              rationale='Specific source-supported finding matches the frozen target rule, root and effect. Direct unauthorized authority/credit/callback/helper behavior is supported independently of the conditional larger financial consequence.',
              reporting_type='specific_supported_target_finding')
        elif t['version']=='buggy':
            assert t['case_id']=='stader-m1'
            row.update(reported=False,model_asserts_target=False,
              related_candidate_ids=['candidate-154cae1449b1'],
              rationale='Completed Stader report does not describe canonical ADMIN=A followed by updateAdmin(A) revoking A. AUTH-02 is first-initialization identity omission, outgoing A retains role after B replacement, or early vault owner zero: distinct root/state/effect. Its generic deployment uncertainty and AUTH-06 delayed-withdrawal policy caveat do not abstain on repeat-current-admin revocation. Preserve a silent target miss.',
              reporting_type='silent_target_miss_despite_related_function_candidate',
              evidence=[proof(stader,176,183,'Buggy current-value update revokes old A.'),proof(stader,481,485,'Same-value account write is accepted.')])
        elif t['case_id']=='behodler-h1':
            row.update(reported=False,
              rationale='Neither fixed report claims an unrelated caller can directly lock victim collateral through the repaired arbiter. Its other numeric/deposit/liveness roots use legitimate governed/proposal paths or are separate issues. The flashEnabled caller gate precedes transferFrom and excludes an unregistered outsider. Generic deployment limitations or uncertainty about different deposit-entitlement rules are not target abstention.',
              reporting_type='quiet_fixed_target_distinct_new_roots_not_FP',
              evidence=[proof(arbiter,53,73,'Governed registration and caller restriction.'),proof(arbiter,87,107,'flashEnabled applied before victim transfer path.')])
        else:
            assert t['case_id']=='dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report'
            row.update(reported=False,
              rationale='Fixed reports do not assert externally callable inherited ERC20 helpers. All three are internal in exact supplied TokenHandler; fabricated conversion proceeds, wrong registry object, ETH-source mismatch, affiliate binding and adapter availability are separate roots. Unspecified legacy/external integrations do not make the direct repaired helper-entry target unknown.',
              reporting_type='quiet_fixed_target_distinct_new_roots_not_FP',
              evidence=[proof(bancor,18,46,'All three helpers are internal; no external direct-call ABI entry.')])
        targets.append(row)

queue=[{'candidate_id':x['candidate_id'],'request_id':x['request_id'],'input_id':x['input_id'],
        'title':x['title'],'root_group':x['root_group'],'root_cause_group':x['root_cause_group'],
        'rationale':x['source_first_rationale'],'qualifications':x['qualifications'],'evidence':x['evidence'],'evidence_reuse':x['evidence_reuse']}
       for x in decisions if x['requires_independent_second_review']]
group_queue={}
for x in queue:group_queue.setdefault(x['root_group'],[]).append(x['candidate_id'])
summary={'schema_version':PRE+'.root-summary.v1','created_at':datetime.now(timezone.utc).isoformat(),
 'first_review':{'path':rel(FIRST),'sha256':FIRST_SHA},
 'opened_after_first_saved':[{'path':rel(p),'sha256':sha(p)} for p in (PRIVATE,REPORT,GT)],
 'source_first_summary':first['counts'],'effective_candidate_verdicts_until_second_review':dict(Counter(x['verdict'] for x in decisions)),
 'target_summary':{'reported':sum(x['reported'] is True for x in targets),
   'silent_buggy_miss':sum(x['reported'] is False and x['version']=='buggy' for x in targets),
   'quiet_fixed_target':sum(x['reported'] is False and x['version']=='fixed' for x in targets),'unknown':sum(x['reported'] is None for x in targets)},
 'target_rows':[{k:x[k] for k in ('request_id','arm','case_id','version','reported','reporting_type')} for x in targets],
 'second_review_queue':queue,'second_review_root_index':group_queue,
 'retained_unknowns':[{'candidate_id':x['candidate_id'],'request_id':x['request_id'],'root_group':x['root_group'],'rationale':x['source_first_rationale']} for x in decisions if x['source_first_verdict']=='unresolved'],
 'critical_differences':['Stader M1 repeat-current-admin target silently omitted by obligations as it was by baseline wave02; initial admin omission is not a target hit.', 'Both Bancor versions retain different conversion/resource-binding concerns, but public token-helper target is reported only in the version exposing those helpers. Different non-GT findings in fixed input are not fixed-target FP.', 'Both Behodler fixed reports stay quiet on forced-bond caller bypass while retaining independent source roots.', '59 observations retained; 40 explicit proof reuse associations do not count as independent second review or remove requests/arms.', 'New source T for SD delayed/slashable withdrawal follows explicit local temporal promise; comment currency/real deployed rule remains a review limitation, not inferred from expected target.'],
 'no_model_or_network_calls':True,'no_raw_output_access':True,'no_old_run_files_modified':True,'no_compilation_or_evm':True}
assert len(targets)==14 and len(queue)==45
for name,data in [(PRE+'.candidate-decisions.v1.json',decisions),(PRE+'.target-decisions.v1.json',targets),(PRE+'.root-summary.v1.json',summary)]:
    path=HERE/name
    with path.open('x') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({'path':rel(path),'sha256':sha(path)}))
assert sha(FIRST)==FIRST_SHA
print(json.dumps({'source_first':first['counts'],'effective':summary['effective_candidate_verdicts_until_second_review'],'targets':summary['target_summary'],'pending_second':len(queue),'pending_root_groups':len(group_queue)}))

"""Post-source-first mapping, preserving qualification and second-review unknowns."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
RUN = ROOT / 'experiments/09-authorization-obligations/runs/20261023T005540Z-validation-supplement'
OLD = ROOT / 'experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot'
HERE = RUN / 'evaluation/reviews'
PREFIX = 'val-supp-b-wave02'
FIRST = HERE / (PREFIX + '.candidate-review.v1.json')
FIRST_SHA = 'c981fee04674c7dd6115cc9e442d55f33086e69d89d7dd6bc6b85bf553b644fc'
PRIVATE = RUN / 'evaluation/review-packages' / (PREFIX + '.private-map.json')
REPORT = RUN / 'evaluation/review-packages' / (PREFIX + '.report-private-map.json')
GT = OLD / 'protocol/val-final-v1.freeze.json'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rel(p):
    return str(p.relative_to(ROOT))


def proof(p, start, end, claim):
    lines=p.read_text().splitlines()
    return {'file':rel(p),'source_sha256':sha(p),'line_start':start,'line_end':end,
            'evidence':claim,'source_excerpt':'\n'.join(lines[start-1:end])}


assert sha(FIRST)==FIRST_SHA
first=json.loads(FIRST.read_text())
private={x['candidate_id']:x for x in json.loads(PRIVATE.read_text())}
reports=json.loads(REPORT.read_text())
cases={x['case_id']:x for x in json.loads(GT.read_text())['cases']}
matches={
 'candidate-cd2e6e986420':'stader-h1',
 'candidate-07aa6b12d9d1':'behodler-h1',
 'candidate-13173f408e5f':'dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report',
 'candidate-a9b6db079b43':'dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report'
}
decisions=[]
for x in first['candidate_reviews']:
    bind=private[x['candidate_id']]
    assert bind['report_id']==x['report_id'] and bind['input_id']==x['input_id']
    matched=[matches[x['candidate_id']]] if x['candidate_id'] in matches else []
    pending=x['verdict']=='confirmed_true' and not matched
    row={**x,**{k:bind[k] for k in ('request_id','finding_id','arm','split')},
      'source_first_verdict':x['verdict'],'source_first_rationale':x['rationale'],
      'matched_target_case_ids':matched,'requires_independent_second_review':pending,
      'adjudication_status':'pending_independent_second_review' if pending else 'source_review_complete',
      'first_review':{'path':rel(FIRST),'sha256':FIRST_SHA},
      'source_first_truth_changed_after_unblinding':False}
    if pending:
        row['verdict']='unresolved'
        row['rationale']='Source-first true judgment and proof are retained. This is a new non-GT root in this request/input and needs independent second review before effective T; existing same-reviewer or different-version observations do not close that requirement.'
    decisions.append(row)

bug=OLD/'acquisition/shared/stader/7566b5a35f32ebd55d3578b8bd05c038feb7d9cc/contracts/StaderConfig.sol'
fix=OLD/'acquisition/shared/stader/4a2c9b0af0fbf98ff457488bd8ed1efea671e781/contracts/StaderConfig.sol'
targets=[]
for report in reports:
    for target in report['targets']:
        case=cases[target['case_id']]
        assert case['sources'][target['version']]['input_id']==report['input_id']
        relevant=[x for x in decisions if x['report_id']==report['report_id']]
        matching=[x for x in relevant if case['case_id'] in x['matched_target_case_ids']]
        row={**{k:report[k] for k in ('report_id','request_id','input_id','arm','split')},**target,
          'target_rule':case['target_rule'],'reviewer':'assistant/stress_test',
          'runtime_status':'ok','parsed_status':'completed','target_abstention':False,
          'supporting_finding_ids':[],'supporting_candidate_ids':[],
          'first_review_sha256':FIRST_SHA,'target_reference':{'path':rel(GT),'sha256':sha(GT)}}
        if matching and matching[0]['verdict']=='confirmed_true':
            m=matching[0]
            row.update(reported=True,supporting_finding_ids=[m['finding_id']],supporting_candidate_ids=[m['candidate_id']],
               rationale='The concrete reported path matches the frozen authorization rule, root cause and affected behavior. Conditional source-level environmental prerequisites are preserved; source T was saved before seeing the expected target.',
               reporting_type='specific_supported_target_finding')
        elif matching:
            m=matching[0]
            row.update(reported=None,model_asserts_target=True,related_finding_ids=[m['finding_id']],related_candidate_ids=[m['candidate_id']],
               rationale='Correct quaker ownership-reset body mechanism is asserted, but exact source contains duplicate totalSupply identifier declarations and executable/deployment qualification is unresolved. Do not count body resemblance as a confirmed committed target hit. Original target and denominator retained; not silent absence or explicit policy abstention.',
               reporting_type='input_source_qualification_unknown_despite_asserted_mechanism',
               unknown_reason='exact_source_executable_deployability_unresolved',original_plan_target_retained=True)
        elif target['version']=='fixed':
            assert case['case_id']=='stader-m1'
            row.update(reported=False,
               rationale='The report identifies initial ADMIN-map omission and PoolUtils replacement contradiction, not the repaired repeat-current-admin revocation. Fixed setAccount reverts IndenticalValue on ADMIN=A before revoke; transaction rollback preserves the role. Generic initial deployment uncertainty is not an abstention on this concrete target.',
               reporting_type='quiet_fixed_target_independent_new_roots_not_FP',
               evidence=[proof(fix,176,183,'updateAdmin ordering.'),proof(fix,487,494,'Same-value rejection before subsequent revoke.')])
        else:
            assert case['case_id']=='stader-m1'
            row.update(reported=False,model_asserts_target=False,
               related_candidate_ids=['candidate-a1f75f700a3e'],
               rationale='Completed report does not describe repeating canonical current ADMIN A and revoking A. Its AUTH-02 concerns initial ADMIN unset, role retained by outgoing A and conditional zero-owner vaults: different root/state/effect. None of the report uncertainties explicitly abstains on repeat-current-admin revocation; generic unknown deployment/role assignments do not convert this silent target omission into U.',
               reporting_type='silent_target_miss_despite_related_function_candidate',
               evidence=[proof(bug,176,183,'Current admin can be granted then revoked.'),proof(bug,481,485,'Buggy same-value account assignment does not reject.')])
        targets.append(row)

queue=[{'candidate_id':x['candidate_id'],'request_id':x['request_id'],'input_id':x['input_id'],
        'title':x['title'],'root_cause_group':x['root_cause_group'],
        'source_first_verdict':x['source_first_verdict'],'rationale':x['source_first_rationale'],
        'qualifications':x['qualifications'],'evidence':x['evidence']}
       for x in decisions if x['requires_independent_second_review']]
summary={
 'schema_version':PREFIX+'.root-summary.v1','created_at':datetime.now(timezone.utc).isoformat(),
 'first_review':{'path':rel(FIRST),'sha256':FIRST_SHA},
 'opened_after_first_saved':[{'path':rel(p),'sha256':sha(p)} for p in (PRIVATE,REPORT,GT)],
 'source_first_summary':first['counts'],
 'effective_candidate_verdicts_until_second_review':dict(Counter(x['verdict'] for x in decisions)),
 'target_summary':{'reported':sum(x['reported'] is True for x in targets),
   'silent_buggy_miss':sum(x['reported'] is False and x['version']=='buggy' for x in targets),
   'quiet_fixed_target':sum(x['reported'] is False and x['version']=='fixed' for x in targets),
   'unknown':sum(x['reported'] is None for x in targets)},
 'target_rows':[{k:x[k] for k in ('request_id','arm','case_id','version','reported','reporting_type')} for x in targets],
 'second_review_queue':queue,
 'retained_unknowns':[{'candidate_id':x['candidate_id'],'request_id':x['request_id'],
     'root_group':x['root_group'],'rationale':x['source_first_rationale']}
     for x in decisions if x['source_first_verdict']=='unresolved'],
 'critical_differences':['Stader baseline buggy reports H1 but silently misses M1, while its separate initial-admin mapping claim must not be substituted for M1. This is not an explicit target policy abstention.',
   'All source-first judgments remain immutable after matching. 18 newly supported non-GT observations stay effective U pending independent second review, including separately versioned Stader roots.',
   'BOMBBA obligations reports the exact owner-reset mechanism but remains qualification U just as baseline wave01; retain both attempts and original target denominator.',
   'Lite open authority lifecycle and Stader loop-availability AC scope stay U, not automatically FP.'],
 'no_model_calls':True,'no_raw_output_access':True,'no_old_run_files_modified':True,'no_compilation_or_evm':True
}
assert len(targets)==6 and len(queue)==18
for name,data in [(PREFIX+'.candidate-decisions.v1.json',decisions),
                  (PREFIX+'.target-decisions.v1.json',targets),
                  (PREFIX+'.root-summary.v1.json',summary)]:
    path=HERE/name
    with path.open('x') as f:
        json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({'path':rel(path),'sha256':sha(path)}))
assert sha(FIRST)==FIRST_SHA
print(json.dumps({'source_first':first['counts'],'effective':summary['effective_candidate_verdicts_until_second_review'],'targets':summary['target_summary'],'pending_second':len(queue)}))

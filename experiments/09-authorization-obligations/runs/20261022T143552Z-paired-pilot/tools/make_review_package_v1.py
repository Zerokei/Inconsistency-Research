"""Create arm-redacted candidate packages while preserving private identities."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from detect import save,sha

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('freeze',type=Path)
    parser.add_argument('--prefix',required=True)
    parser.add_argument('--family',action='append',default=[])
    args = parser.parse_args()
    freeze=json.loads(args.freeze.read_text())
    cases=[c for c in freeze['cases'] if not args.family or c['family'] in args.family]
    inputs={s['input_id']:s for c in cases for s in c['sources'].values() if s and s.get('input_id')}
    candidates=[]; identities=[]; reports=[]
    for request in freeze['final_requests']:
        input_id=request['input_id']
        if input_id not in inputs:
            continue
        request_id=request['request_id']; source=inputs[input_id]
        raw=RUN/'results/raw'/request_id
        metadata=json.loads((raw/'metadata.json').read_text()) if (raw/'metadata.json').exists() else {'status':'not_run'}
        parsed=json.loads((raw/'parsed.json').read_text()) if (raw/'parsed.json').exists() else {}
        report_id='report-'+sha(request_id)[:12]
        reports.append({'report_id':report_id,'input_id':input_id,'runtime_status':metadata['status'],
                        'status':parsed.get('status'),'scope_summary':parsed.get('scope_summary'),
                        'uncertainties':parsed.get('uncertainties',[]),'coverage_limits':parsed.get('coverage_limits',[]),
                        'source_path':str((RUN/'inputs'/input_id/'source.txt').relative_to(ROOT)),
                        'origin_manifest':source['origin_manifest']})
        for finding in parsed.get('findings',[]):
            candidate_id='candidate-'+sha(request_id+'|'+finding['id'])[:12]
            body={k:v for k,v in finding.items() if k!='id'}
            # Only a review copy is redacted. All original wording remains in raw artifacts.
            body['root_cause']=re.sub(r'^\s*B[1-7]\s*(?:[—–:\-]|\([^)]*\)\s*[:\-])\s*','',body['root_cause'])
            candidates.append({'candidate_id':candidate_id,'report_id':report_id,'input_id':input_id,'finding':body})
            identities.append({'candidate_id':candidate_id,'report_id':report_id,'request_id':request_id,
                               'finding_id':finding['id'],'input_id':input_id,'arm':request['arm'],
                               'split':request['split']})
    package={'created_at':datetime.now(timezone.utc).isoformat(),'source_freeze_sha256':sha(args.freeze.read_bytes()),
             'method':'Arm and request IDs omitted; wording/source provenance may reveal style or historical version. Retrospective assistant review, not a claim of human or fully blind adjudication.',
             'requirements':'Review every candidate as confirmed_true/confirmed_false/unresolved with actual source evidence, preconditions, counterevidence and within-input root grouping. GT absence is not falsity; conditional exploitability and unprovided external behavior must be explicit. Do not count ambiguous policy as confirmed.',
             'reports':sorted(reports,key=lambda x:x['report_id']),
             'candidates':sorted(candidates,key=lambda x:x['candidate_id'])}
    destination=RUN/'evaluation/review-packages'
    save(destination/f'{args.prefix}.candidates.json',package,immutable=True)
    save(destination/f'{args.prefix}.private-map.json',identities,immutable=True)
    print(json.dumps({'prefix':args.prefix,'reports':len(reports),'candidates':len(candidates)}))

if __name__ == '__main__':
    main()

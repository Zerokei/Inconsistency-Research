"""Rebuild selected DC inputs with v7 and the evidence-based family revision."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from build_input_v7 import build

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]

def main():
    cases = {}
    prior = json.loads((RUN/'acquisition/shared/final-inputs-dc.v2.json').read_text())
    selected = {row['case_id'] for row in prior['bindings']}
    reserve = json.loads((RUN/'acquisition/dc/rikkei.buggy.review.v1.json').read_text())
    assert reserve['eligibility'] == 'verified_buggy_only'
    selected.add(reserve['case_id'])
    for name in ('buggy-reviews.v1.json','buggy-reviews.v2.json','buggy-reviews.v3.json'):
        for row in json.loads((RUN/'acquisition/dc'/name).read_text())['cases']:
            if row['case_id'] in selected:
                cases[row['case_id']] = json.loads((ROOT/row['review']).read_text())
    for case in json.loads((RUN/'acquisition/dc/pairs.v3.json').read_text())['pairs']:
        if case['case_id'] in selected:
            cases[case['case_id']] = case
    split_path = RUN/'protocol/family-split.v2.json'
    splits = {row['case_id']:row for row in json.loads(split_path.read_text())['cases']}
    origins = {}; bindings = []
    for case in sorted(cases.values(),key=lambda x:x['case_id']):
        group = splits[case['case_id']]
        for version, source in case['sources'].items():
            if source is None:
                continue
            path=source['source_root']
            if path not in origins:
                origins[path]=build(ROOT/path)
            result=origins[path]
            bindings.append({'case_id':case['case_id'],'family':group['family'],'split':group['split'],
                             'version':version,'source_root':path,
                             **{k:result[k] for k in ('input_id','origin_manifest','prompt_sha256','prompt_chars',
                                                     'source_file_count','within_size_limit','unresolved_imports')},
                             'origin_sha256':hashlib.sha256((ROOT/result['origin_manifest']).read_bytes()).hexdigest()})
    body={ 'created_at':datetime.now(timezone.utc).isoformat(),'parent':'acquisition/shared/final-inputs-dc.v2.json',
           'builder':'tools/build_input_v7.py','builder_sha256':hashlib.sha256((RUN/'tools/build_input_v7.py').read_bytes()).hexdigest(),
           'family_split':str(split_path.relative_to(ROOT)),'family_split_sha256':hashlib.sha256(split_path.read_bytes()).hexdigest(),
           'detector_outputs_accessed':False,
           'selection':'All previous qualified DC sources retained; next pre-ranked qualified development reserve Rikkei added after family merges to maintain initial 40-family coverage and approximately 25% development share. No detection-outcome-based selection.',
           'case_count':len(cases),'family_count':len({b['family'] for b in bindings}),
           'source_root_count':len(origins),'input_count':len({b['input_id'] for b in bindings}),'bindings':bindings}
    with (RUN/'acquisition/shared/final-inputs-dc.v3.json').open('x') as handle:
        json.dump(body,handle,ensure_ascii=False,indent=2);handle.write('\n')
    print(json.dumps({k:v for k,v in body.items() if k!='bindings'}))
    print(json.dumps({'unresolved_inputs':{b['input_id']:len(b['unresolved_imports']) for b in bindings if b['unresolved_imports']},
                      'oversized_inputs':[b['input_id'] for b in bindings if not b['within_size_limit']]}))

if __name__ == '__main__':
    main()

"""Bind preselected DC cases to full neutral source inputs; no detection output read."""
from datetime import datetime, timezone
import json
from pathlib import Path
from build_input_v4 import build

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]

def main():
    cases = {}
    selected_dev = {row['case_id'] for row in json.loads((RUN/'protocol/development-dc.freeze.json').read_text())['cases']}
    for name in ('buggy-reviews.v1.json', 'buggy-reviews.v2.json', 'buggy-reviews.v3.json'):
        for row in json.loads((RUN/'acquisition/dc'/name).read_text())['cases']:
            case = json.loads((ROOT/row['review']).read_text())
            if case['eligibility'] != 'verified_buggy_only':
                continue
            if case['split'] == 'development' and case['case_id'] not in selected_dev:
                continue
            cases[case['case_id']] = case
    for case in json.loads((RUN/'acquisition/dc/pairs.v3.json').read_text())['pairs']:
        if case['eligibility'] == 'verified_pair':
            cases[case['case_id']] = case
    origins = {}
    bindings = []
    for case in sorted(cases.values(), key=lambda x: x['case_id']):
        for version, source in case['sources'].items():
            if source is None:
                continue
            path = source['source_root']
            if path not in origins:
                origins[path] = build(ROOT/path)
            result = origins[path]
            bindings.append({'case_id': case['case_id'], 'family': case['family'],
                             'split': case['split'], 'version': version, 'source_root': path,
                             'input_id': result['input_id'], 'origin_manifest': result['origin_manifest'],
                             'prompt_sha256': result['prompt_sha256'], 'prompt_chars': result['prompt_chars'],
                             'source_file_count': result['source_file_count'],
                             'within_size_limit': result['within_size_limit'],
                             'unresolved_imports': result['unresolved_imports']})
    report = {'created_at': datetime.now(timezone.utc).isoformat(),
              'builder': 'tools/build_input_v4.py', 'detector_outputs_accessed': False,
              'selection': 'Preselected first four dev families and all source-qualified validation DC reviews; verified pairs replace same-case buggy-only records.',
              'case_count': len(cases), 'family_count': len({c['family'] for c in cases.values()}),
              'source_root_count': len(origins), 'input_count': len({x['input_id'] for x in bindings}),
              'bindings': bindings}
    destination = RUN/'acquisition/shared/final-inputs-dc.v1.json'
    with destination.open('x') as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
    print(json.dumps({k: v for k,v in report.items() if k != 'bindings'}))
    for b in bindings:
        print(json.dumps({k:b[k] for k in ('case_id','version','source_file_count','prompt_chars','within_size_limit','unresolved_imports')}))

if __name__ == '__main__':
    main()

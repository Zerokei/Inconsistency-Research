"""Join native final results to cases and registered evidence only AFTER detection."""
import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path
from collections import Counter

from settings import HERE,ROOT,ARM,PLAN
sys.path.insert(0,str(ROOT/'misc/dataset-workbench'))
from evaluation_references import digest as reference_digest


def read(path):
    if path.suffix=='.gz':return json.loads(gzip.decompress(path.read_bytes()))
    return json.loads(path.read_text())


def build():
    roots={(r['case'],r['finding']):r['root'] for r in read(HERE.parent/'264-actaint-gt-rescore/adjudications.json')['reviews']}
    registry={c['case_id']:c for c in read(ROOT/PLAN['snapshot'])['cases']}
    panels=[]
    for i,case in enumerate(PLAN['cases']):
        case_id=case['case']
        registered=registry[case_id]
        reference=ROOT/registered['directory']/'description/assets/evaluation-reference.json'
        reference_data=read(reference)
        assert reference_digest(reference_data)==registered['evaluation_reference']['sha256'],case_id
        gt=reference_data['findings']
        findings=[dict(id=f['id'],root=roots[(case_id,f['id'])],description=f['description'],locations=f['locations']) for f in gt]
        states=Counter()
        alarms=[]
        for file in case['files']:
            path=ARM/'files'/(file['id']+'.json.gz')
            if not path.exists():
                states['identification_pending']+=1
                continue
            record=read(path)
            states[record['status']]+=1
            for row in record['candidates']:
                key=hashlib.sha256(json.dumps([record['name'],row['name'],row['snippet']],ensure_ascii=False).encode()).hexdigest()[:24]
                outcome=ARM/'static'/(key+'.json.gz')
                if not outcome.exists():
                    states['candidate_pending']+=1
                    continue
                classification=read(outcome)
                status=classification['status']
                if 'Resource temporarily unavailable' in str(classification):
                    states['candidate_pending']+=1
                    continue
                if status=='native_no_result' and 'Safe file, skip.' in classification.get('log',''):
                    status='upstream_candidate_path_filter'
                raw=classification.get('result')
                states[raw if status=='decision' else status]+=1
                if status=='decision' and raw!='Secure':
                    alarms.append(dict(key=key, file=file['path'], name=row['name'],start=row['start'],end=row['end'],
                                       warning=raw,generated='gpt-4o/generated/'+key+'.json.gz'))
        panels.append(dict(index=i,case=case_id,reference=str(reference.relative_to(ROOT)),findings=findings,
                           states=states,warnings=alarms))
    return panels


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    panels=build()
    if args.out:
        temp=args.out.with_suffix('.partial')
        temp.write_text(json.dumps(panels,ensure_ascii=False,indent=2)+'\n')
        temp.replace(args.out)
    print('cases',len(panels),'GT',sum(len(p['findings']) for p in panels),'case-warnings',sum(len(p['warnings']) for p in panels),
          'pending cases',sum(bool(p['states'].get('candidate_pending') or p['states'].get('identification_pending')) for p in panels))

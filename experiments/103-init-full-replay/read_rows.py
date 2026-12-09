"""Show effective archived outputs by deterministic matrix number, for manual scoring."""
import argparse
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'99-initialization-audit'
def read(p):
    return json.loads(p.read_bytes())
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('start',type=int,nargs='?',default=0)
    parser.add_argument('end',type=int,nargs='?',default=119)
    parser.add_argument('--length',type=int,default=260)
    parser.add_argument('--all',action='store_true')
    args=parser.parse_args()
    sites={i['taskKey']:i for e in read(OLD/'syntax-fix/entries.json') for i in e['instances']}
    for n,row in enumerate(read(OLD/'matrix.json')):
        if not args.start<=n<args.end: continue
        k=row['task'];i=sites[k]
        for stage in ('first','review'):
            f=HERE/'receipts'/f'{k}-{stage}.json'
            if not f.exists():continue
            r=read(f);a=r.get('answer',{})
            verdict=a.get('path') if stage=='first' else a.get('pending')
            if not args.all and verdict not in ('retain','exposure_only'):continue
            print(n,stage,i['contract']+'.'+i['fn'],row.get('status','-'),verdict,(a.get('reason') or a.get('evidence',''))[:args.length])

"""Score reviewed root claims against the same registry 213 identities as Exp99."""
import argparse
from collections import Counter
from pathlib import Path
from replay import HERE, OLD, FIRST, read, write_once, digest

def evaluate():
    first=read(OLD/'matrix.json')
    current={r['task']:r for r in read(HERE/'results.json')}
    sites={i['taskKey']:i for e in read(OLD/'syntax-fix/entries.json') for i in e['instances']}
    refs={(o['case_id'],o['finding_id']):o['mechanism'] for o in read(OLD/'oracle.json')}
    prior={(r['case_id'],r['root']):r['decision'] for r in read(OLD/'primary-review.json')['rows']}
    reviews=read(HERE/'root-review.json')
    pilot={r['taskKey'] for r in read(FIRST/'oracle.json').values()}
    report={}
    matrix=[]
    for arm in ('99','first','final'):
        hits=set()
        fps=set()
        stages=Counter()
        history=Counter()
        decisions=[]
        for i,old in enumerate(first):
            key=old['task']
            row=current[key]
            old_status=old.get('status')
            if arm=='99':
                verdict='retain' if old['source']=='gap' else 'not_reported'
            else:
                verdict=row[arm]
            stages[verdict]+=1
            if arm=='final':
                history[row['historical']]+=1
            if verdict!='retain':
                continue
            if arm=='99':
                tag='match' if old_status=='hit' else 'duplicate' if old_status=='duplicate' else 'reference_fp'
                root=old['root']
                note=old['reason']
            else:
                rev=reviews[str(i)]
                assert rev['task']==key
                tag=rev['class']
                root=rev.get('root',old.get('root'))
                note=rev['reason']
            assert root and note,(arm,i)
            caseids=sorted({Path(path).parts[2] for path in sites[key]['paths']})
            found=[]
            unmatched=[]
            if tag=='match':
                found=old['candidate_refs']
                assert found and all(str(refs[tuple(pair)])==str(root) for pair in found),(arm,i)
                hits.update(map(tuple,found))
            elif tag=='duplicate':
                pass
            elif tag in ('reference_fp','new_fp','unverified','partial'):
                for cid in caseids:
                    if prior.get((cid,root))=='duplicate':
                        continue
                    unmatched.append([cid,root])
                fps.update(map(tuple,unmatched))
            else:
                raise ValueError((arm,i,tag))
            decisions.append(dict(index=i,task=key,development_entry=key in pilot,tag=tag,root=root,note=note,
                                  findings=found,unmatched=unmatched))
        tp=len(hits)
        fp=len(fps)
        report[arm]=dict(tp=tp,fp=fp,fn=len(refs)-tp,precision=tp/(tp+fp),recall=tp/len(refs),
                         mechanisms=len({refs[g] for g in hits}),decisions=dict(stages),historical=dict(history),
                         findings=sorted(map(list,hits)),unmatched=sorted(map(list,fps)))
        matrix.extend(dict(arm=arm,**d) for d in decisions)
    assert (report['99']['tp'],report['99']['fp'],report['99']['fn'])==(44,25,5)
    report['routed']=sum(r['routed'] for r in current.values())
    required={str(i) for i,r in enumerate(first) if 'retain' in (current[r['task']]['first'],current[r['task']]['final'])}
    assert required==reviews.keys(),(required-reviews.keys(),reviews.keys()-required)
    return report,matrix

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--save',action='store_true')
    args=cli.parse_args()
    summary,matrix=evaluate()
    for name,value in [('scores.json',summary),('alarm-matrix.json',matrix)]:
        if args.save:
            write_once(HERE/name,value)
        assert read(HERE/name)==value
    print({a:{k:v for k,v in r.items() if k not in ('findings','unmatched')} if isinstance(r,dict) else r for a,r in summary.items()})

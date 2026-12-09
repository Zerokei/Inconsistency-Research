"""Measure committed authorization on the complete audited transfer panel and its GT control."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import gzip
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'352-transfer-rule-scope'
sys.path.insert(0,str(PREV))
from review import cli, panel, canonical, digest, read, write, samples, score
from evaluate_full import key, verified


def emitted(run):
    return Counter((canonical(run['entries'][i]['entry']),key(run['entries'][i]['decisions'][j])) for i,j in run['items'])


def witnesses(runs):
    original = verified(cli.HERE,'runs.json.gz')
    roots = verified(cli.HERE,'results.json')['roots']
    out=defaultdict(list)
    for root, row in roots.items():
        for ref in row['witnesses']:
            name,i,j=ref['profile'],ref['entry'],ref['decision']
            if name not in runs:
                continue
            d=original[name]['entries'][i]['decisions'][j]
            assert digest(canonical(d))==ref['decision_sha256']
            entry=original[name]['entries'][i]['entry']
            for ri,rj in runs[name]['items']:
                r=runs[name]['entries'][ri]
                v=r['decisions'][rj]
                if r['entry']==entry and key(v)==key(d) and v['feasible'] and v['risk']==[True]:
                    if v['graph']==d['graph'] or cli.baseline.solve_graph(canonical(v['graph']))==dict(feasible=True,risk=[True]):
                        out[root].append(dict(profile=name,entry=ri,decision=rj))
                        break
    return dict(out)


def run(rebuild):
    lock=read(HERE/'manifest.json')
    assert cli.implementation()==lock['implementation_sha256']
    assert digest((PREV/'artifacts.json').read_bytes())==lock['baseline_sha256']
    assert digest((HERE/'before.json.gz').read_bytes())==lock['before_sha256']
    before=read(HERE/'before.json.gz')
    profiles=cli.profile_table()
    with TemporaryDirectory() as temp:
        work=Path(temp)
        panel.receipt_cache(work/'cache')
        def one(name):
            p=profiles[name.rsplit('--',1)[0],1]
            assert digest(canonical(p))==lock['profiles'][name]
            folder=work/name
            folder.mkdir()
            after,missing=cli.compile_profile(name,p,work/'cache',folder)
            assert not missing and all(q['status']=='cache' for q in after['semantic_requests'])
            cli.baseline.validate_profile(after,p,lock)
            for field in ('sources','compiled','compiler','config','instance_state','run_config','diagnostics','stages'):
                assert before[name][field]==after[field], (name,field)
            return name,after
        runs={}
        with ThreadPoolExecutor(max_workers=3) as pool:
            for job in as_completed([pool.submit(one,n) for n in lock['profiles']]):
                n,r=job.result()
                runs[n]=r
                print(n,len(before[n]['items']),len(r['items']),flush=True)
    panel_rows=[]
    for row in samples():
        name=row['id'].rsplit('/',2)[0]
        old,new=(score(bundle[name],row) for bundle in (before,runs))
        assert old['match'] and new['match']
        panel_rows.append(dict(id=row['id'],project=row['project'],kind=row['kind'],before=old['still_reported'],
                               after=new['still_reported'],before_bases=old['bases'],after_bases=new['bases']))
    old_gt,new_gt=witnesses(before),witnesses(runs)
    assert set(old_gt)<=set(new_gt) and '55' in old_gt
    deltas={}
    for n in sorted(runs):
        old,new=emitted(before[n]),emitted(runs[n])
        deltas[n]=dict(old=old.total(),new=new.total(),removed=(old-new).total(),added=(new-old).total())
    out=dict(panel=panel_rows,profiles=deltas,previous_gt=old_gt,current_gt=new_gt)
    if rebuild:
        write(HERE/'results.json',out)
        cli.atomic(HERE/'runs.json.gz',gzip.compress(canonical(runs),mtime=0))
    else:
        assert out==read(HERE/'results.json') and runs==read(HERE/'runs.json.gz')
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--rebuild',action='store_true')
    run(parser.parse_args().rebuild)

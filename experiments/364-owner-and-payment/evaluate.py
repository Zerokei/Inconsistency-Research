"""Pair concrete decisions, re-solve archived graphs and check receipts without calling a model."""
import argparse
from collections import Counter
import gzip
from pathlib import Path
import json
import tarfile

from regression364 import HERE, PREV, ROOT, canonical, digest, manifest, read, write
from scanner.authorization.rule import classify


def load_archive(file):
    return json.loads(gzip.decompress(file.read_bytes()))


def collect(work):
    lock=manifest()
    profiles={}
    versions=set()
    rows=[]
    for study in (PREV,PREV/'holdout'):
        for b in load_archive(study/'panel.json.gz'):
            name=b['profile']
            for mode in ('default','semantic-first'):
                base=work/name/mode
                if (name,mode) not in profiles:
                    report=read(base/'report.json')
                    graph=read(base/'authorization-graphs.json')
                    profiles[name,mode]=report,graph
                report,graph=profiles[name,mode]
                assert report['compiled'] and report['config_sha256']==b['source_config']
                versions.add(report['implementation_sha256'])
                row,=[r for r in graph['entries'] if r['entry']==b['entry']]
                assert row['limitations']==b['limitations'],(name,mode,row['limitations'])
                receipts=[a for n in ('semantic_front','semantic_front_empty_array') for s in row.get(n,[])
                          for k in ('proposal','alternative') if (a:=s.get(k))]
                assert all(a['choice'] is not None and a['status']=='cache' for a in receipts)
                assert all(s.get('choice') is not None for s in row.get('semantic_sites',[]))
                rows.append(dict(profile=name,mode=mode,entry=b['entry'],decisions=row['decisions'],
                                 implementation=report['implementation_sha256'],config=b['source_config'],
                                 source_digest=digest(canonical(report['sources'])),receipts=len(receipts)))
    assert len(versions)==1 and len(rows)==len(lock['entries'])*2
    payload=gzip.compress(canonical(rows),mtime=0)
    (HERE/'panel.json.gz').write_bytes(payload)
    return rows


def key(d):
    return tuple(d['site']),d['effect'],d['kind'],canonical(d['operands']).decode()


def known_root(profile,entry,d):
    # These are the seven published concrete decisions from 363/POSTHOC-METRICS.
    file,line=d['site'][:2]
    if (profile in ('deployment-cc67fa8645d21fcd--1','deployment-cc67fa8645d21fcd--2') and
        entry['host']=='Reward' and entry['signature'].startswith('setReward(')
        and (file,line) in (('BEP20Token.sol',349),('contracts/Reward.sol',134)) and d['kind']=='ledger credit'):
        return '31'
    if profile=='deployment-d13bd8f265f0de00--1' and entry['signature'].startswith('migrateStake('):
        if (file,line,d['kind'])==('contracts/StaxLPStaking.sol',131,'ledger credit'):
            return '72'
    if (profile=='formal-c4-vader-2021-04-production-v2--1' and entry['signature'].startswith('lockUnits(')
        and file=='vader-protocol/contracts/Pools.sol' and (line,d['kind']) in ((180,'debit'),(181,'ledger destination'))):
        return '133'


def score(rows):
    baseline={(r['profile'],canonical(r['entry'])):r for study in (PREV,PREV/'holdout')
              for r in load_archive(study/'panel.json.gz')}
    versions={r['implementation'] for r in rows}
    assert len(versions)==1
    result=dict(implementation=next(iter(versions)),modes={})
    for mode in ('default','semantic-first'):
        sums=Counter()
        roots=Counter()
        changed=[]
        for r in [row for row in rows if row['mode']==mode]:
            host=r['entry']['host']
            name=r['entry']['signature']
            old=baseline[r['profile'],canonical(r['entry'])]['old' if mode=='default' else 'after']
            if host=='HERMES' and name=='mint(address,uint256)':
                ds=r['decisions']
                assert {d['kind'] for d in ds}=={'ledger credit','issuance'}
                assert all(d['feasible'] and d['risk']==[False] and d['authority_domain']['principal']=='S'
                           and d['owner_admission']['credential']['slot'] and 'mandatory contract owner' in d['basis_sources']
                           for d in ds)
            if host=='OperatorRewardsCollector' and name=='depositFor(address)':
                d,=r['decisions']
                proof,=d['principal_payments']
                assert d['risk']==[False] and d['feasible'] and d['kind']=='ledger credit'
                assert (proof['payer'],proof['recipient'],proof['holder'],proof['asset'])==('U','S','A0','native')

            before=Counter(key(d) for d in old if any(d['risk']))
            after=Counter(key(d) for d in r['decisions'] if any(d['risk']))
            for d in r['decisions']:
                assert classify(d['graph'])=={f:d[f] for f in ('feasible','risk')}
                if any(d['risk']) and (root:=known_root(r['profile'],r['entry'],d)):
                    roots[root]+=1
            removed,added=before-after,after-before
            if added or removed:
                changed.append(dict(profile=r['profile'],host=host,entry=name,
                                    removed=list(removed.elements()),added=list(added.elements())))
            for site,_,kind,_ in added:
                # New alerts have a separate source review in REPORT. Fail closed if the set changes.
                assert kind=='ledger credit' and ((host,name,site[0],site[1]) in {
                    ('StaxLPStaking','stake(uint256)','contracts/StaxLPStaking.sol',line) for line in (131,269,270,272,273)
                } or (host,name,site[0],site[1])==('AmmGauge','stakeFor(address,uint256)',
                                                    'protocol/contracts/tokenomics/AmmGauge.sol',112)),(host,name,site,kind)
            sums.update(before=before.total(),after=after.total(),removed=removed.total(),added=added.total())
        assert roots=={'31':4,'72':1,'133':2},roots
        result['modes'][mode]=dict(**sums,tp=roots.total(),fp=sums['after']-roots.total(),roots=dict(roots),changes=changed)
    return json.loads(json.dumps(result))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--rebuild',type=Path)
    args=ap.parse_args()
    assert read(HERE/'manifest.json')==manifest()
    rows=collect(args.rebuild) if args.rebuild else load_archive(HERE/'panel.json.gz')
    result=score(rows)
    if args.rebuild:
        write(HERE/'results.json',result)
    else:
        assert read(HERE/'results.json')==result
        lock=manifest()
        assert digest((ROOT/lock['source_index']).read_bytes())==lock['source_index_sha256']
        for name,sha in read(HERE/'artifacts.json').items():
            assert digest((HERE/name).read_bytes())==sha,name
        with tarfile.open(HERE/'scanner.tar.gz') as archive:
            files={item.name.removeprefix('scanner/'):digest(archive.extractfile(item).read())
                   for item in archive if item.isfile() and item.name.startswith('scanner/')}
        assert digest(canonical(files))==result['implementation']
        assert files['authorization/rule.py']==lock['solver']
    print(result['implementation'])
    for mode,r in result['modes'].items():
        print(mode,{k:v for k,v in r.items() if k!='changes'})

"""Offline counterfactual: lower certified writes on the development contract and compare dev11 graphs."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from arithmetic import args, nodes
from panel import HERE, PANEL, compile_units, digest, profile_table, read, source, write
from sample import BASE, inputs
import run_cohort as cli


def counts(run):
    by_site=Counter()
    for i,j in run['items']:
        entry=run['entries'][i]
        d=entry['decisions'][j]
        e=entry['entry']
        by_site[e['host_file'],e['host'],e['signature'],d['site'][0],d['site'][1],d['kind']]+=1
    return by_site


def compare():
    lock=read(HERE/'manifest.json')
    assert cli.implementation()==lock['implementation_sha256']
    name=next(iter(PANEL))
    filename=PANEL[name]
    ast,src=compile_units(name)
    _,runs=inputs()
    baseline=runs[name]
    profile=deepcopy(profile_table()[name.split('--')[0],1])
    certified={tuple(map(int,r['span'])) for r in read(HERE/'results.json')['rows'][name]
               if all(v['stage']=='candidate' and v['direction']=='-' for v in r['alternatives'])}
    original=src[filename]
    replaced=bytearray(original)
    evidence=[]
    def text(node):
        start,length,_=map(int,node['src'].split(':'))
        return original[start:start+length]
    for n in nodes(ast[filename]):
        if n['nodeType']!='Assignment':
            continue
        start,length,_=map(int,n['src'].split(':'))
        if (start,length) not in certified:
            continue
        left=n['leftHandSide']
        arguments=args(n['rightHandSide'])
        # Only lower read/modify/write of the exact immediate cell and an already evaluated parameter.
        # The stricter check keeps this source counterfactual independent of alias and evaluation order.
        assert text(left)==text(arguments[0]) and arguments[1]['nodeType']=='Identifier'
        assert all(q['nodeType'] in ('IndexAccess','Identifier') for q in nodes(left))
        simplified=text(left)+b' -= '+text(arguments[1])
        assert len(simplified)<=length and b'\n' not in text(n)
        replaced[start:start+length]=simplified.ljust(length)
        evidence.append(dict(line=original[:start].count(b'\n')+1,before=text(n).decode(),after=simplified.decode()))
    assert len(evidence)==len(certified)>0
    with TemporaryDirectory() as temp:
        root=Path(temp)
        cache=root/'cache'
        cli.receipts(cache)
        hashes=read(BASE/'artifacts.json')
        for receipt in (BASE/'receipts').glob('*/*.json'):
            assert digest(receipt.read_bytes())==hashes[str(receipt.relative_to(BASE))]
            target=cache/receipt.parent.name/receipt.name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(receipt,target)
        changed=root/'alternate.sol'
        changed.write_bytes(replaced)
        unit,=[u for u in profile['sources'] if u['path']==filename]
        unit.update(sha256=digest(replaced),source_path=str(changed))
        out,missing=cli.compile_profile(name,profile,cache,root)
        assert not missing and all(q['status']=='cache' and q['choice'] in ('yes','no') for q in out['semantic_requests'])
        cli.baseline.validate_profile(out,profile,lock)
    old,new=counts(baseline),counts(out)
    lines={e['line'] for e in evidence}
    def describe(run):
        return [dict(entry=e['entry']['signature'],host=e['entry']['host'],line=d['site'][1],
                     kind=d['kind'],risk=d['risk'],basis=d['basis_sources'])
                for e in run['entries'] for d in e['decisions']
                if d['site'][0]==filename and d['site'][1] in lines]
    def delta(c):
        return [dict(entry=list(k[:3]),source=list(k[3:5]),kind=k[-1],count=n) for k,n in sorted(c.items())]
    return dict(profile=name,rewrites=evidence,original_source=digest(original),comparison_source=digest(replaced),
                compiled=len(out['compiled']),old_alerts=sum(old.values()),new_alerts=sum(new.values()),
                old_sites=describe(baseline),new_sites=describe(out),removed=delta(old-new),added=delta(new-old))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--freeze',action='store_true')
    freeze=p.parse_args().freeze
    result=compare()
    if freeze:
        write(HERE/'graph-check.json',result)
    else:
        assert result==read(HERE/'graph-check.json')
    print(result['old_alerts'],result['new_alerts'],result['old_sites'],result['new_sites'])

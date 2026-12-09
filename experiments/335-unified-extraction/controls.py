"""Run authenticated, unprotected, and fixed controls through the public Scanner CLI."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
EX=HERE.parent
SCANNER=EX.parent/'Scanner'


def scan(source, output, extra=()):
    proc=subprocess.run([sys.executable,'-m','scanner','scan',str(source),'--static-only',
        '--detectors','C1,C2,E1,E2,E3','--output',str(output),*extra],cwd=SCANNER,capture_output=True,text=True)
    if proc.returncode not in (0,2):
        raise RuntimeError(proc.stderr)
    report=json.loads((output/'report.json').read_bytes())
    rows=json.loads((output/'authorization-graphs.json').read_bytes())['entries']
    return rows, report['implementation_sha256']


def run(work):
    cases={}
    versions=set()
    seed=(next(EX.glob('332-*'))/'Control.sol').read_text()
    for shape,text in [('original',seed),('renamed',re.sub(r'\bowner\b','identitySlot',seed))]:
        source=work/(shape+'.sol')
        source.write_text(text)
        entries,version=scan(source,work/shape)
        versions.add(version)
        results={}
        for row in entries:
            fn=row['entry']['signature'].split('(')[0]
            if fn not in ('optionalMembers','equivalentGuard','unrelatedGate'):
                continue
            ds=[d for d in row['decisions'] if d['family']=='E3' and d['kind']=='ledger credit']
            assert ds and all(d['feasible'] and d['risk']==[False] for d in ds),(shape,fn)
            assert any('empty_arrays' in d.get('semantic_evidence',{}) for d in ds)
            results[fn]=[d['risk'][0] for d in ds]
        assert len(results)==3
        cases[shape]=results
    source=work/'fixed'
    bundle=json.loads(gzip.decompress((next(EX.glob('331-*'))/'fixed-sources.json.gz').read_bytes()))
    record=json.loads((EX.parent/'datasets/test_cases/maple-h1/description/assets/fixed-version.json').read_bytes())
    assert record['status']=='verified' and record['versions'][0]['commit']==bundle['commit']
    main='contracts/MapleLoan.sol'
    for file,item in bundle['sources'].items():
        raw=item['text'].encode()
        assert hashlib.sha256(raw).hexdigest()==item['sha256']
        if file==main:
            assert item['sha256']==record['files'][0]['sha256']
        dest=source/file
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(raw)
    config=work/'fixed-config.json'
    config.write_text(json.dumps(dict(production=[main],dependencies=sorted(bundle['sources'].keys()-{main}))))
    solc=EX/'17-generic-expansion-validation/environment/solcjs/node_modules/solc-0-8-7'
    entries,version=scan(source,work/'fixed-out',['--config',str(config),'--solc-js',str(solc)])
    versions.add(version)
    fp=[r['entry']['signature'] for r in entries if any(
        d['kind']=='scalar claim transfer' and d['risk']==[True] for d in r['decisions'])]
    assert sorted(fp)==['closeLoan(uint256)','makePayment(uint256)']
    assert len(versions)==1
    return dict(implementation=versions.pop(),immutable_controls=cases,maple_fixed_fp=sorted(fp))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--freeze',action='store_true')
    args=parser.parse_args()
    with TemporaryDirectory() as work:
        result=run(Path(work))
    target=HERE/'controls.json'
    if args.freeze:
        target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    else:
        assert result==json.loads(target.read_bytes())
    print(result)

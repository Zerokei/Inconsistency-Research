"""Recompute in memory; --write saves results. Candidate generation has no evaluation input."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('preparer',HERE.parent/'254-call-identity-reachability/run.py')
preparer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(preparer)


def analyze(packet):
    data=json.dumps(packet).encode()
    output=subprocess.check_output([sys.executable,'-I',str(HERE/'review.py')],input=data,timeout=180)
    return dict(packet_sha256=preparer.sha(data),**json.loads(output))


def save(file,value,write):
    path=HERE/file
    if write:
        path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    elif value!=json.loads(path.read_bytes()):
        raise SystemExit('Mismatch: '+file)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--write',action='store_true')
    args=cli.parse_args()
    results={case:analyze(packet) for case,packet in preparer.packets()}
    previous=json.loads((preparer.HERE/'results.json').read_bytes())
    for case,row in results.items():
        assert row['packet_sha256']==previous[case]['packet_sha256']
        assert len(row['records'])==len(previous[case]['records'])
        for r,old in zip(row['records'],previous[case]['records'],strict=True):
            reconstructed={**r,**r['baseline']}
            assert {k:reconstructed[k] for k in old}==old
    save('results.json',results,args.write)
    print('Verified same packets and candidate rows;',sum(r['verdict']=='direct' for v in results.values() for r in v['records']),'direct')

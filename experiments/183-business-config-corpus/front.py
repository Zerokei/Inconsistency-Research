"""Build packets in isolated compiler processes, then freeze scope and all front-end outcomes."""
import gzip
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE=Path(__file__).resolve().parent

def freeze(path, data):
    raw=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
    if path.suffix=='.gz':
        raw=gzip.compress(raw,mtime=0)
    if path.exists():
        assert path.read_bytes()==raw, path
    else:
        path.write_bytes(raw)

def batch(start):
    proc=subprocess.run(['node','--max-old-space-size=4096',HERE/'build.cjs',str(start),str(start+4)],capture_output=True)
    if proc.returncode:
        raise RuntimeError(f'Batch {start}: {proc.stderr.decode()[-2500:]}')
    return json.loads(proc.stdout)

if __name__=='__main__':
    units=json.loads((HERE/'units.json').read_bytes())
    entries=[]; packets={}; statuses=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(batch,range(0,len(units),4)):
            for item in result:
                assert not packets.keys() & item['packets'].keys()
                packets.update(item['packets']); entries.extend(item['entries']); statuses.append(item['status'])
            print(len(statuses),len(packets),flush=True)
    prior=json.loads((HERE.parent/'182-business-config-compiler-facts/inputs.json').read_bytes())
    assert all(packets[key]==p for key,p in prior.items())
    freeze(HERE/'front.json',statuses);freeze(HERE/'inventory.json',entries);freeze(HERE/'inputs.json.gz',packets)

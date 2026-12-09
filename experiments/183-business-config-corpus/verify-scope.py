"""Check the 183 scope against the immutable r237 source registry and cohort partition."""
from pathlib import Path
import sys
import json
import gzip
from hashlib import sha256

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'misc/dataset-workbench'))
from source_target_scope import require_scope_coverage

cfg=json.loads((HERE/'manifest.json').read_bytes())
raw=gzip.decompress((ROOT/cfg['registry_snapshot']).read_bytes())
assert sha256(raw).hexdigest()==cfg['registry_sha256']
snapshot=json.loads(raw)
cohort=json.loads((HERE.parent/'119-source-authorization-workload/inventory.json').read_bytes())
projects={case:p['project_id'] for p in cohort['projects'] for case in p['case_ids']}
expected={}
for c in snapshot['cases']:
    if not c['directory'].startswith('datasets/test_cases/'):
        continue
    for f in c['source_files']:
        if f['source_provenance']=='public-reproduction':
            continue
        key=(projects[c['case_id']],f['sha256'])
        expected.setdefault(key,[]).append(f)
units=json.loads((HERE/'units.json').read_bytes())
front=json.loads((HERE/'front.json').read_bytes())
assert len(expected)==len(units)==len(front)
for u,s in zip(units,front,strict=True):
    files=expected.pop((u['project'],u['sha']))
    assert u['aliases']==[f['path'] for f in files] and u['path'] in u['aliases']
    for f in files:
        raw=(ROOT/f['path']).read_bytes()
        assert sha256(raw).hexdigest()==u['sha'] and u['target_scope']==f.get('target_scope')
        require_scope_coverage(raw,u['target_scope'])
    assert s['project']==u['project'] and s['source']==u['sha'] and s['scope']==u['production']
assert not expected
print(f"{len(units)} units, {len(set(projects.values()))} project bundles, registry {snapshot['registry_version']}")

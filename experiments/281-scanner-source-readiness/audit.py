"""Audit registered case inputs locally. Write results only to the specified output."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import gzip
import json
from pathlib import Path
import posixpath
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/'Scanner'))
from scanner.source import imports, components

def read(p):
    return json.loads(p.read_bytes())

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def lookup_version():
    modules = {}
    for num in ('16','17'):
        env = next((ROOT/'experiments').glob(num+'-*'))/'environment'
        for folder in sorted((env/'solcjs/node_modules').glob('solc-*')):
            p = folder/'package.json'
            if p.is_file() and (folder/'soljson.js').is_file():
                version = read(p)['version'].split('-')[0]
                modules[version] = str(folder)
    modules['0.8.1'] = str(next((ROOT/'experiments').glob('17-*/environment/solcjs-exact/0.8.1')))
    return modules

def canonical(name):
    name = re.sub(r'^(?:\./|node_modules/|lib/)', '', posixpath.normpath(name))
    return re.sub(r'^([^/]+)/src/', r'\1/', name)

# Same named flattened source sections and suffix matching as Scanner registeredImports.
MARKERS = re.compile(r'^[ \t]*//(?!/)[ \t]*(?:File:[ \t]*)?([\w@.+~-][\w@./+~-]*\.sol)[ \t]*\r?$|^[ \t]*//(?!/)[^\n]*\(([\w@.+~-][\w@./+~-]*\.sol)\)[ \t]*\r?$', re.M|re.ASCII)
def layout(sources):
    texts = {s['unit']:(ROOT/s['path']).read_text() for s in sources}
    names = [canonical(n) for n in texts]
    for code in texts.values():
        names.extend(canonical(a or b) for a,b in MARKERS.findall(code))
    for s in sources:
        missing, adapted, ambiguous = [], [], []
        for spec, resolved in imports(s['unit'], texts[s['unit']], []):
            if resolved in texts:
                continue
            # solc resolves relative imports at the virtual source-unit root.
            # e.g. ../interfaces/X.sol from a top-level unit becomes interfaces/X.sol.
            name = canonical(posixpath.normpath('/'+resolved).lstrip('/') if spec.startswith('.') else resolved)
            hits = [n for n in names if n == name] or [n for n in names if n.endswith('/'+name) or name.endswith('/'+n)]
            if len(hits) == 1:
                adapted.append(spec)
            elif hits:
                ambiguous.append(spec)
            else:
                missing.append(spec)
        s.update(unresolved_imports=sorted(set(missing)), ambiguous_imports=sorted(set(ambiguous)), alternative_names=sorted(set(adapted)))
    return components([{'path':n,'text':code} for n,code in texts.items()], {'remappings':[]})

def enumerate_cases():
    protocol=read(HERE/'manifest.json')
    for path, expected in protocol['inputs_sha256'].items():
        if digest(ROOT/path) != expected:
            raise ValueError(f'Changed input: {path}')
    def snapshot(name):
        record=protocol['snapshots'][name]
        content=gzip.decompress((HERE/record['snapshot']).read_bytes())
        assert sha256(content).hexdigest()==record['sha256'],name
        return json.loads(content)
    registry=snapshot('datasets/manifest.json')
    pending=snapshot('datasets/pending_review/manifest.json')
    cohort=snapshot('datasets/cohorts/overgrant-r257.json')
    transfer=json.loads(gzip.decompress((ROOT/'experiments/280-public-overgrant-expansion/catalog/registry-at-freeze-r404.json.gz').read_bytes()))
    transferred={row['case_id']:row for row in transfer['cases']}
    roots=defaultdict(list)
    for key,row in cohort['included'].items():
        for cid in {f.split('/')[0] for f in row['findings']}:
            roots[cid].append(key)
    pinned={s['sha']:s.get('version') for s in read(next((ROOT/'experiments').glob('183-*/units.json')))}
    bundles={cid:p['project_id'] for p in read(next((ROOT/'experiments').glob('119-*/inventory.json')))['projects'] for cid in p['case_ids']}
    cases=[]
    for row in [*registry['cases'], *pending['cases']]:
        directory = row['directory']
        case = ROOT / directory
        layer=Path(directory).parent.name
        is_pending=layer=='pending_review'
        if not is_pending:
            assert digest(case/'description/case.json') == row['case_json_sha256'], directory
        meta=read(case/'description/case.json')
        records=read(case/'description/assets/source-records.json')['sources'] if is_pending else row['source_files']
        files = []
        omitted = []
        for src in records:
            p = ((case/'description'/src['path']).resolve().relative_to(ROOT)
                 if is_pending else Path(src['path']))
            assert digest(ROOT/p) == src['sha256'], p
            if {'reconstructed','public-reproduction'}.intersection(src.get('source_flags',[])) or p.suffix != '.sol':
                omitted.append({'path':str(p), 'sha256':src['sha256'], 'flags':src.get('source_flags', [])})
                continue
            files.append(dict(path=str(p),unit=str(p.relative_to(Path(directory)/'buggy')),sha256=src['sha256'],
                              target_scope=src.get('target_scope'), historical_version=pinned.get(src['sha256'])))
        cid=row['case_id']
        if is_pending:
            original=transferred[cid]
            expected={(str(Path(r['path']).relative_to(original['directory'])), r['sha256']) for r in original['source_files']}
            actual={(str(Path(r['path']).relative_to(directory)), r['sha256']) for r in files + omitted}
            assert expected == actual, cid
        project=row.get('project') or meta.get('project') or meta.get('audit') or cid
        cases.append(dict(case_id=cid,layer=layer,project=project,project_key=bundles.get(cid, meta.get('audit') or project),
                          paper_roots=roots[cid],sources=files,omitted=omitted,components=layout(files)))
    return cases

def run(args):
    cases=enumerate_cases()
    modules=lookup_version()
    batches=[cases[i:i+4] for i in range(0,len(cases),4)]
    def batch(rows):
        payload={'compilers':modules,'cases':[{k:r[k] for k in ('case_id', 'sources', 'components')} for r in rows]}
        p=subprocess.run(['node','--max-old-space-size=3000',str(HERE/'inspect.cjs')],cwd=ROOT,
              input=json.dumps(payload),text=True,capture_output=True)
        if p.returncode:
            raise RuntimeError(([r['case_id'] for r in rows], p.stderr[-2000:]))
        return json.loads(p.stdout)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        found={r['case_id']:r['files'] for group in pool.map(batch,batches) for r in group}
    for row in cases:
        files={v['path']:v for v in found[row['case_id']]}
        for s in row['sources']:
            s.update(files[s['path']])
            s.pop('target_scope')
            s.pop('historical_version')
        row.pop('components')
    args.output.write_text(json.dumps({'registry_version':405,'paper_registry_version':257,
        'compiler_versions':sorted(modules),'cases':cases},ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=3)
    parser.add_argument('--output',type=Path,required=True)
    run(parser.parse_args())

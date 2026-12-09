"""Freeze all registered production sources and the comparison protocol."""
import gzip
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'misc/dataset-workbench'))
from source_target_scope import require_scope_coverage

def write(name, data):
    with (HERE / name).open('x') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')

if __name__ == '__main__':
    parent = json.loads((HERE.parent / '266-trace-benchmark/manifest.json').read_text())
    raw = gzip.decompress((ROOT / parent['snapshot']).read_bytes())
    assert hashlib.sha256(raw).hexdigest() == parent['registry_sha256']
    registry = json.loads(raw)
    sources, cases = {}, []
    for c in registry['cases']:
        if not c['directory'].startswith('datasets/test_cases/'):
            continue
        files = []
        for s in c['source_files']:
            if 'public-reproduction' in s['source_flags']:
                continue
            source = (ROOT / s['path']).read_bytes()
            assert hashlib.sha256(source).hexdigest() == s['sha256']
            scope = require_scope_coverage(source, s.get('target_scope'))
            name = str(Path(s['path']).relative_to(Path(c['directory']) / 'buggy'))
            ident = hashlib.sha256(json.dumps([s['sha256'], name,scope], sort_keys=True).encode()).hexdigest()[:16]
            sources.setdefault(ident, dict(path=s['path'],sha256=s['sha256'],name=name,bytes=len(source),target_scope=scope))
            files.append(dict(id=ident, path=s['path']))
        cases.append(dict(case=c['case_id'], files=files))
    write('manifest.json',dict(experiment=268,registry_version=registry['registry_version'],snapshot=parent['snapshot'],
        registry_sha256=parent['registry_sha256'],cases=cases,sources=sources,upstream=parent['upstream'],
        commit=parent['commit'],upstream_sources=parent['upstream_sources'],model='gpt-4o',provider='OpenAI Responses',
        comparison_model='gpt-6-luna',first_arm='gpt-4o',output_tokens=16384,max_new_usd=50,
        unit='117 cases, case-findings and unique GT roots; aliases linked through original filename, SHA and scope.',
        selection='All test_cases buggy production files. Public reproduction files excluded. Use full source file in identification; suppress candidates overlapping validated dependency-only segments before completion.',
        caching='One response per exact model request, stage and native retry ordinal. Shared unchanged inputs reuse that response. Preserve failures and original provider usage.',
        adjudication='Score native final warnings against original source and registered references. Separately score verified entry localization and root match. Secure, candidate-only, unknown, upstream failure and incomplete provider output stay distinct. Extra warnings checked against original evidence. Same rules in both arms.'))
    print(len(cases),'cases',len(sources),'distinct file identities')

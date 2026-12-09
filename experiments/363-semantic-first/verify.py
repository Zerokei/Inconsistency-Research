"""Verify frozen data, model receipts and graph answers without network or writes."""
import json
import tarfile
from pathlib import Path
from evaluate import alerts, key, score
from panel import HERE, PREV, ROOT, canonical, digest, read, table, cli


def verify():
    for path, expected in read(HERE/'artifacts.json').items():
        assert digest((HERE/path).read_bytes()) == expected, path
    profiles = table()
    baseline = read(PREV/'after-runs.json.gz')
    with tarfile.open(HERE/'scanner.tar.gz') as archive:
        package = {str(Path(f.name).relative_to('scanner')):digest(archive.extractfile(f).read())
                   for f in archive if f.isfile()}
    for study in (HERE,HERE/'holdout'):
        manifest=read(study/'manifest.json')
        assert digest((ROOT/manifest['source_index']).read_bytes())==manifest['source_index_sha256']
        assert digest((PREV/'after-runs.json.gz').read_bytes())==manifest['baseline_archive_sha256']
        assert package['authorization/rule.py']==manifest['solver']
        result=read(study/'results.json')
        assert result['implementation']==[digest(canonical(package))]
        if 'implementation_sha256' in manifest:
            assert result['implementation']==[manifest['implementation_sha256']]
        panel=read(study/'panel.json.gz')
        assert score(panel,study,True)==result
        packets=read(study/'requests.json')['primary']
        answers=read(study/'decisions.json')
        for name,fingerprint in manifest['profiles'].items():
            profile=profiles[name]
            assert digest(canonical(profile))==fingerprint
            source={f['path']:cli.source(f['sha256'],f.get('source_path')) for f in profile['sources']}
            old={key(r['entry']):r for r in baseline[name]['entries']}
            keys={(h,s) for p,h,s in manifest['entries'] if p==name}
            rows=[r for r in panel if r['profile']==name]
            assert {key(r['entry']) for r in rows}=={k for k in old if (k[1],k[-1]) in keys}
            for r in rows:
                assert r['old']==old[key(r['entry'])]['decisions']
                for prop in r['proposals']:
                    for field in ('proposal','alternative'):
                        if field in prop:
                            ans=prop[field]
                            assert ans['status']=='cache' and answers[ans['request_sha256']]==ans['choice']
                    if 'proposal' in prop:
                        if 'site' in prop:
                            path, _, _, start, end=prop['site']
                        else:
                            path,start,end=prop['span']
                        body=packets[prop['proposal']['request_sha256']]
                        assert body['state']['target']==source[path][start:end].decode().strip()
        print(study.name, result['entries'], 'entries;',result['before'],'->',result['after'],
              'alerts;',len(answers),'verified receipts')


if __name__=='__main__':
    verify()

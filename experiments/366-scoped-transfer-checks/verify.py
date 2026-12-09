"""Re-solve paired normal Scanner outputs and verify the scope of each authority."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / '364-owner-and-payment'))
from evaluate import canonical, classify, key, known_root


def read(path):
    return json.loads(path.read_bytes())


def score(rows):
    entries = []
    for row in rows:
        old, new = row['before'], row['after']
        entry = new['entry']
        assert old['entry'] == entry and old['semantic_front'] == new['semantic_front']
        assert all(p.get('proposal', {}).get('choice') in ('yes','no') for p in new['semantic_front'])
        for run in (old, new):
            for d in run['decisions']:
                assert classify(d['graph']) == {k:d[k] for k in ('risk','feasible')}
        risks = [[d for d in run['decisions'] if any(d['risk'])] for run in (old,new)]
        before, after = (Counter(map(key,ds)) for ds in risks)
        removed = before - after
        assert not after - before
        host = entry['host']
        decisions = new['decisions']
        if host == 'TalosStrategyStaked':
            assert {d['site'][1]:d['kind'] for d in decisions} == {
                97:'allowance update',99:'debit',104:'ledger destination'}
            assert not after and before.total()==3
            for d in decisions:
                if d['site'][1] == 97:
                    assert 'bounded allowance reduction' in d['basis_sources']
                else:
                    assert 'source allowance for caller' in d['basis_sources']
                    proof = d['instruction_evidence']
                    assert (proof['source'],proof['target']) == ('A0','A1')
                    assert len(set(tuple(at) for at in proof['allowance_checks'] if at[1]==97)) == 2
        elif host == 'P404NFT':
            assert {k[0][1] for k in removed} == {255,261}
            for d in decisions:
                if d['site'][1] in (255,261):
                    b = d['collection_evidence']
                    assert d['feasible'] and not any(d['risk']) and b['operator_maintenance']
                    assert b['authorization_checks'][0][:2]==['ERC721.sol',205]
                    assert b['ownership'][:2]==['ERC721.sol',265] and b['ordinary_nonzero_caller']
                else:
                    assert 'collection_evidence' not in d
            assert {d['site'][1] for d in risks[1]} == {97,163}
        else:
            assert before == after
            if host == 'LpGauge':
                d, = risks[1]
                assert d['site'][1]==95 and d['operands']['object']=='A0' and not d['basis_sources']
            if host in ('HERMES','OperatorRewardsCollector'):
                assert decisions and not after
                assert all(d['owner_admission'] if host=='HERMES' else d['principal_payments'] for d in decisions)
        roots = [root for d in risks[1] if (root:=known_root(row['profile'],entry,d))]
        entries.append(dict(profile=row['profile'],entry=entry,before=before.total(),after=after.total(),roots=roots))
    assert len(entries)==9 and Counter(r for e in entries for r in e['roots'])=={'31':2,'72':1,'133':2}
    return entries


if __name__ == '__main__':
    manifest = read(HERE/'manifest.json')
    results = read(HERE/'results.json')
    archive = (HERE/'panel.json.gz').read_bytes()
    assert results['panel_sha256'] == hashlib.sha256(archive).hexdigest()
    assert score(json.loads(gzip.decompress(archive))) == results['entries']
    with tarfile.open(HERE/'scanner.tar.gz') as tar:
        files={f.name.removeprefix('scanner/'): hashlib.sha256(tar.extractfile(f).read()).hexdigest()
               for f in tar if f.isfile()}
    assert hashlib.sha256(canonical(files)).hexdigest() == manifest['after']
    print('Verified 9 paired entries and 3 GT roots.')

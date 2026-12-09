"""Read-only verification of the five paired entries and their frozen graphs."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / '364-owner-and-payment'
sys.path.insert(0, str(PREVIOUS))
from evaluate import canonical, classify, key, known_root


def verify():
    manifest = json.loads((HERE / 'manifest.json').read_bytes())
    results = json.loads((HERE / 'results.json').read_bytes())
    archive = (HERE / 'panel.json.gz').read_bytes()
    baseline = (PREVIOUS / 'panel.json.gz').read_bytes()
    assert hashlib.sha256(archive).hexdigest() == results['panel_sha256']
    assert hashlib.sha256(baseline).hexdigest() == manifest['baseline_sha256']
    with tarfile.open(HERE / 'scanner.tar.gz') as snapshot:
        hashes = {f.name.removeprefix('scanner/'):hashlib.sha256(snapshot.extractfile(f).read()).hexdigest()
                  for f in snapshot if f.isfile()}
    assert hashlib.sha256(canonical(hashes)).hexdigest() == manifest['implementation']
    old = json.loads(gzip.decompress(baseline))
    panel = json.loads(gzip.decompress(archive))
    assert len(panel) == len(results['entries']) == len(manifest['entries']) == 5
    for row, target, expected in zip(panel, manifest['entries'], results['entries'], strict=True):
        entry, profile = row['entry'], row['profile']
        assert target == dict(profile=profile, entry=entry)
        previous, = (r for r in old if r['profile'] == profile and r['entry'] == entry and r['mode'] == 'semantic-first')
        for d in row['decisions']:
            assert classify(d['graph']) == {k:d[k] for k in ('risk', 'feasible')}
        before = Counter(key(d) for d in previous['decisions'] if any(d['risk']))
        risks = [d for d in row['decisions'] if any(d['risk'])]
        after = Counter(key(d) for d in risks)
        roots = [root for d in risks if (root := known_root(profile, entry, d))]
        assert (before.total(), after.total(), roots) == (expected['before'], expected['after'], expected['roots'])
        if entry['host'] == 'P404NFT':
            site = ['ERC721Enumerable.sol', 129]
            write, = (p for p in row['semantic_front'] if p.get('site', [])[:2] == site)
            assert (write['outcome'], write['proposal']['choice']) == ('rejected', 'no')
            assert all(d['site'][:2] != site for d in row['decisions'])
            removed, = (before - after).elements()
            assert list(removed[0][:2]) == site and not after - before
        else:
            assert before == after
    print('Verified 5 entries, 3 GT roots and the removal of the L129 decision.')


if __name__ == '__main__':
    verify()

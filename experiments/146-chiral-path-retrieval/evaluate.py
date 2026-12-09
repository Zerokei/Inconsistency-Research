"""Freeze source-derived rankings, then score the registered pairs separately."""
import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

HOME_DIR = Path(__file__).resolve().parent
OLD = HOME_DIR.parent / '145-pair-retrieval'
ROOT = HOME_DIR.parents[1]
CFG = json.loads((HOME_DIR/'manifest.json').read_text())


def read(path):
    return json.loads(path.read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compressed(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def save(path, data):
    with path.open('x') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def pins():
    registry = gzip.decompress((HOME_DIR/CFG['registry_snapshot']).read_bytes())
    assert sha(registry) == CFG['registry_sha256']
    inventory_file = HOME_DIR/CFG['source_inventory']
    assert sha(inventory_file.read_bytes()) == CFG['source_inventory_sha256']
    inventory = read(inventory_file)
    registered = {r['case_id']:r for r in json.loads(registry)['cases']}
    files = ['graph.cjs', 'rank.cjs', 'check.cjs', 'manifest.json', 'evaluate.py',
             '../116-cross-contract-source-authorization/source-ast.cjs',
             '../116-cross-contract-source-authorization/build.cjs', '../73-smt-path-feasibility/ast.cjs']
    for project in inventory['projects']:
        reg = registered[project['case_id']]
        assert len(project['source_files']) == len(reg['source_files'])
        for spec, item in zip(project['source_files'], reg['source_files']):
            assert sha((ROOT/spec['path']).read_bytes()) == spec['sha256'] == item['sha256']
            assert spec['path'] == item['path'] and spec['target_scope'] == item.get('target_scope')
        files.append('frozen/'+project['id']+'.json.gz')
    return {filename:sha((HOME_DIR/filename).read_bytes()) for filename in files}


def rankings(rows, targets, references):
    pairs = {tuple(sorted(x)): [] for x in ((a,b) for a in targets for b in references)}
    for i, row in enumerate(rows, 1):
        pair = tuple(sorted(v.split('(')[0] for v in row['pair']))
        if pair in pairs: pairs[pair].append(i)
    # Map each target to the earliest accepted B. A mechanism with multiple A's
    # enters the budget only after all its required entries have a witness.
    per_target = []
    for a in targets:
        ranks = [v for b in references for v in pairs[tuple(sorted([a,b]))]]
        per_target.append(min(ranks, default=None))
    return per_target


def score():
    cases = []
    aggregate = Counter()
    prev = read(OLD/'score.json')
    for project, anchor in zip(read(HOME_DIR/CFG['source_inventory'])['projects'], read(OLD/'anchors.json'), strict=True):
        key = project['id']
        gt, title, targets, references = anchor
        r = compressed(HOME_DIR/'frozen'/(key+'.json.gz'))
        original = compressed(OLD/'frozen'/(key+'.json.gz'))
        assert read(OLD/'lock.json')['rank_artifacts'][key] == sha((OLD/'frozen'/(key+'.json.gz')).read_bytes())
        originals = {row['id'] for row in original['entries']}
        all_ids = {e['id'] for e in r['entries']}
        assert originals <= all_ids, (key,originals-all_ids)
        universe = {tuple(row[1:]) for row in original['rankings'][0]}
        data = {'old': [{'pair':row[1:]} for row in original['rankings'][0]],
                'old_aligned':[{'pair':row[1:]} for row in original['rankings'][1]],
                'summary_same_pool':[v for v in r['ranks'][0] if tuple(v['pair']) in universe]}
        assert len(data['summary_same_pool']) == len(universe)
        data.update(zip(CFG['arms'], r['ranks'], strict=True))
        for name, arm in zip(CFG['arms'],r['ranks'],strict=True):
            assert all(row['score']>=after['score'] for row,after in zip(arm,arm[1:]))
            assert len({tuple(x['pair']) for x in arm})==len(arm)
            for row in arm[:CFG['K']]:
                components=row['components']
                total=sum(weight*(max(components['objects'],components['joint']) if name=='aligned' and k=='objects'
                                  else components[k]) for k,weight in CFG['weights'].items())
                assert abs(row['score']-total*1_000_000)<=0.51
        ranked={k:rankings(v,targets,references) for k,v in data.items()}
        native=rankings(r['native'],targets,references)
        stats = Counter()
        capped = Counter()
        for e in r['entries']:
            stats.update(s['kind'] for s in e['slices'])
            for k,v in e['stats'].items():
                if v: capped[k]+=1
            assert all(site in r['catalog'] for p in e['slices'] for site in p['route'])
        cases.append(dict(id=key,target=gt,project=title,A=targets,B=references,ranks=ranked,native_top5=native,
                          entries=len(r['entries']),readonly=sum(e['view'] for e in r['entries']),modes=r['modes'],
                          entry_pairs=len(r['ranks'][0]),slices=dict(stats),entries_hitting_limits=dict(capped)))
        aggregate.update(stats)
        aggregate['entries']+=len(r['entries'])
        aggregate['readonly']+=sum(e['view'] for e in r['entries'])
        aggregate['entry_pairs']+=len(r['ranks'][0])
        aggregate['native_same_entry']+=sum(v['pair'][0]==v['pair'][1] for v in r['native'])
    def hits(rr,k):
        return all(pos is not None and pos<=k for pos in rr)
    metrics={arm:{str(k):[c['target'] for c in cases if hits(c['ranks'][arm],k)] for k in [5,10]}
             for arm in cases[0]['ranks']}
    assert len(metrics['old']['5']) == prev['summary']['chiral_proxy']['complete_retrieval_at_5']
    return dict(cases=cases,counts=dict(aggregate),registered_case_hits=metrics,
                native_registered_at_5=[c['target'] for c in cases if hits(c['native_top5'],5)])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['freeze','score','verify'],default='verify',nargs='?')
    mode=parser.parse_args().mode
    lock=HOME_DIR/'lock.json'
    if mode=='freeze':
        save(lock,pins())
    else:
        assert read(lock)==pins()
        results=score()
        if mode=='score': save(HOME_DIR/'results.json',results)
        else: assert read(HOME_DIR/'results.json')==results
        print(json.dumps({k:v for k,v in results.items() if k!='cases'}, ensure_ascii=False))

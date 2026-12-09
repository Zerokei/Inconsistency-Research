"""Compare normal CLI scans with the frozen 367 alarm multiset; write to a separate output directory."""
import argparse
from collections import Counter
import gzip
import io
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / '367-typed-authorization-graph'
sys.path.insert(0,str(BASE))
from verify import canonical, digest, read, frozen_solver

FIELDS = ('path','line','contract','entry','site','effect','decision')


def write(file, data):
    payload = (gzip.compress(canonical(data),mtime=0) if file.suffix=='.gz' else
               (json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode())
    file.write_bytes(payload)
    return digest(payload)


def package(target):
    stream = io.BytesIO()
    hashes = {}
    base = ROOT/'Scanner/scanner'
    with tarfile.open(mode='w',fileobj=stream,format=tarfile.USTAR_FORMAT) as tar:
        for file in sorted(base.rglob('*')):
            if not file.is_file() or file.suffix not in ('.py','.cjs','.json','.txt'):
                continue
            name = file.relative_to(base).as_posix()
            data = file.read_bytes()
            hashes[name] = digest(data)
            member = tarfile.TarInfo('scanner/'+name)
            member.size = len(data)
            tar.addfile(member,io.BytesIO(data))
    output = gzip.compress(stream.getvalue(),mtime=0)
    target.write_bytes(output)
    return digest(canonical(hashes)), digest(output)


def alerts(report):
    return [dict(family=family,**{k:item[k] for k in FIELDS})
            for family,stage in report['detectors'].items() for item in stage['items']
            if item['status']=='graph_risk']


def compare(old, new):
    a,b = (Counter(map(canonical,items)) for items in (old,new))
    return {name:[json.loads(key) for key in sorted(delta.elements())]
            for name,delta in [('added',b-a),('removed',a-b)]}


def selected_entry_count(rows):
    return sum(any(any(d['risk']) for d in row['decisions']) for row in rows)


def root_locations(known_root, name, row):
    locations = []
    for d in row['decisions']:
        root = known_root(name,row['entry'],d)
        if root and any(d['risk']):
            locations.append(dict(gt=int(root),profile=name,entry=row['entry'],kind=d['kind'],site=d['site']))
    return locations


def allowance_trace(row):
    traces = []
    for d in row['decisions']:
        if d['kind'] not in ('debit','ledger destination'):
            continue
        group = row['graphs'][d['graph']]
        edges = group['graph']['edges']
        decision = edges[d['edge']]
        for i,b in enumerate(edges):
            if b['kind']!='ALLOWS' or any(b[k]!=decision[k] for k in ('dst','resource','slot','field','scope')):
                continue
            evidence = [s['site'] for s in group['sources'][str(i)]
                        if s.get('role')=='evidence' and s.get('basis')=='source allowance for caller']
            direct = [s for s in evidence if s[:3]==['lib/solmate/src/tokens/ERC20.sol',97,97]]
            if direct:
                support = [ref for ref in b['support'] if any(s.get('role')=='evidence' and s['site'] in direct
                           for s in group['sources'][str(ref)])]
                assert support and d['risk']==[False]
                traces.append(dict(kind=d['kind'],effect=d['site'],path=d['graph'],decision=d['edge'],
                                   allows=i,support=support,allowance_sites=direct))
    assert [t['effect'][1] for t in traces]==[99,104]
    return traces


def load_scorer():
    import importlib.util
    study = HERE.parent/'364-owner-and-payment'
    sys.path[:0] = [str(study),str(ROOT/'Scanner')]
    spec = importlib.util.spec_from_file_location('evaluate364',study/'evaluate.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.known_root


def collect(work, previous, output):
    output.mkdir(parents=True,exist_ok=True)
    lock = read(HERE/'manifest.json')
    base_result = read(BASE/'results.json')
    assert digest((BASE/'manifest.json').read_bytes())==lock['baseline_sha256']
    assert digest((BASE/'alarms.json.gz').read_bytes())==base_result['alarms_sha256']
    baseline = read(BASE/'alarms.json.gz')
    impl,archive = package(output/'scanner.tar.gz')
    result = dict(implementation_sha256=impl,archive_sha256=archive,full_profiles={},gt_locations=[],new_requests=0)
    changes, current, panel, exports = {}, {}, [], {}
    known_root = load_scorer()

    for name,pin in lock['profiles'].items():
        run = work/name/'scan'
        report = read(run/'report.json')
        assert report['implementation_sha256']==impl and report['config_sha256']==pin['config_sha256']
        assert report['compiler']==pin['compiler'] and digest(canonical(report['sources']))==pin['source_manifest_sha256']
        assert report['run_config']['authorization_graph']['proposal_questions_sha256']==lock['questions_sha256']
        old_graphs = read(previous/name/'scan/authorization-graphs.json')
        assert digest(canonical(old_graphs))==base_result['full_profiles'][name]['graphs_sha256']
        graphs = read(run/'authorization-graphs.json')
        exports[name] = graphs
        old_entries, entries = old_graphs['entries'], graphs['entries']
        assert [r['entry'] for r in old_entries]==[r['entry'] for r in entries]
        old, current[name] = baseline[name]['after'], alerts(report)
        change = changes[name] = compare(old,current[name])
        assert len(current[name])==sum(s['risk_decisions'] for s in report['detectors'].values())
        requests = graphs['semantic_requests']
        # Verify identical request ids, choices and statuses. The cache is local for both versions.
        assert Counter(map(canonical,requests))==Counter(map(canonical,old_graphs['semantic_requests']))
        limits = lambda entries: Counter(issue for r in entries for issue in r['limitations'])
        added_limits = limits(entries) - limits(old_entries)
        counts = dict(entries=len(entries),compiled=len(report['compiled']),before=len(old),after=len(current[name]),
                      kept=len(old)-len(change['removed']),added=len(change['added']),removed=len(change['removed']),
                      before_alerted_entries=selected_entry_count(old_entries),after_alerted_entries=selected_entry_count(entries),
                      receipt_status=dict(Counter(x['status'] for x in requests)),same_receipts=True,
                      added_limitations=dict(added_limits),graphs_sha256=digest(canonical(graphs)))
        result['full_profiles'][name] = counts
        for spec in lock['entries']:
            if spec['profile']==name:
                row, = [r for r in entries if r['entry']==spec['entry']]
                panel.append(dict(profile=name,after=row))
                result['gt_locations'].extend(root_locations(known_root,name,row))
                if row['entry']['host']=='TalosStrategyStaked':
                    result['talos']=allowance_trace(row)
    result['graphs_archive_sha256']=write(output/'graphs.json.gz',exports)
    result['panel_sha256']=write(output/'panel.json.gz',panel)
    result['alarms_sha256']=write(output/'alarms.json.gz',current)
    result['changes_sha256']=write(output/'changes.json',changes)
    result['panel_decisions']=sum(len(i['after']['decisions']) for i in panel)
    result['panel_alerts']=sum(sum(any(d['risk']) for d in item['after']['decisions']) for item in panel)
    write(output/'results.json',result)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work',type=Path)
    parser.add_argument('previous',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    collect(args.work,args.previous,args.output)

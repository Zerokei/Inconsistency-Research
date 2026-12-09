"""Verify archived receipts and counts, then recompile the typed probes and alias control offline."""
import argparse
from panel import HERE, compile_units, digest, read, write
from run import receipt, replay
from arithmetic import Functions, WriteProbe
from graph_check import compare


def verify():
    packets, measured = replay()
    assert packets==read(HERE/'requests.json') and measured==read(HERE/'results.json')
    assert all(receipt(body) for body in packets.values())
    assert {p.stem for p in (HERE/'receipts').glob('*/*.json')}==set(packets)
    # Ground truth of the intentionally small controls lives only in the evaluator.
    primary=measured['rows']['control']
    expected={'guarded':'-', 'unrelatedGuard':'unknown', 'differentKey':'unknown','applySecond':'unknown'}
    assert {r['function']:{v['direction'] for v in r['alternatives']} for r in primary}=={
        k:{v} for k,v in expected.items()}
    raw=(HERE/'Controls.sol').read_bytes()
    before=b'cells[owner] = cells[owner].first(amount);'
    assert raw.count(before)==2
    alias=raw.replace(before,b'uint256 saved = cells[owner]; uint256 next = saved.first(amount); cells[owner] = next;',1)
    ast,src=compile_units('control',alias)
    table={v['state']['function']:(key,receipt(v)['answers']['difference']['choice'])
           for key,v in packets.items() if list(v['questions'])==['difference']}
    revised=WriteProbe(Functions(ast,src,True),lambda c:table[c['function']]).rows(ast['Controls.sol'])
    assert [(r['function'],r['alternatives']) for r in primary]==[(r['function'],r['alternatives']) for r in revised]
    comp=measured['comparisons']
    decisions=measured['answers']
    separate=(decisions[comp['difference_-']],decisions[comp['bound_single']])
    assert decisions[comp['both']]['choice']==separate[0]['choice']|separate[1]['choice']
    assert separate[0]['choice']['difference']=='yes' and separate[1]['choice']['normal_return_bound']=='no'
    assert decisions[comp['difference_+']]['choice']['difference']=='no'
    assert compare()==read(HERE/'graph-check.json')
    return {'stage':'verified','production_units':3,'control_writes':4,'alias_rewrite_verified':True,
            'model_receipts':len(packets),'backd_graph_recompiled':True}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--seal',action='store_true',help='Write final checkpoint and artifact hashes')
    seal=parser.parse_args().seal
    checkpoint=verify()
    paths=[*sorted(HERE.glob('*.py')),*sorted(HERE.glob('*.cjs')),*sorted(HERE.glob('*.sol')),
           *sorted(HERE.glob('*.md')),*(p for p in sorted(HERE.glob('*.json')) if p.name not in ('artifacts.json','checkpoint.json')),
           *sorted((HERE/'receipts').glob('*/*.json'))]
    if seal:
        write(HERE/'checkpoint.json',checkpoint)
    assert read(HERE/'checkpoint.json')==checkpoint
    hashes={str(p.relative_to(HERE)):digest(p.read_bytes()) for p in [*paths,HERE/'checkpoint.json']}
    if seal:
        write(HERE/'artifacts.json',hashes)
    else:
        assert read(HERE/'artifacts.json')==hashes
    print(checkpoint)

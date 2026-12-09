"""Recompile the two pinned profiles, compare site-level alerts, and re-solve the GT witness."""
import argparse
from collections import Counter
import gzip
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
STRATA = EX / '348-stratified-authorization-review'
sys.path.insert(0, str(STRATA))
from sample import inputs
import run_cohort as cli
from run_cohort import baseline, canonical, digest, read, write
from evaluate_full import verify_witness


def receipt_cache(cache):
    cli.receipts(cache)
    packets = read(cli.HERE / 'requests.json')
    for file in (cli.HERE / 'receipts').glob('*/*.json'):
        body = packets[file.stem]
        assert read(file)['request'] == body and file.stem == digest(cli.request_bytes('decider', body))
        target = cache / digest(canonical(body)) / file.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, target)


def alert_sites(run):
    return Counter((canonical(run['entries'][i]['entry']), tuple(run['entries'][i]['decisions'][j]['site']))
                   for i, j in run['items'])


def backd(run, signature, line):
    [(i, j, d)] = [(i, j, run['entries'][i]['decisions'][j]) for i, j in run['items']
                    if run['entries'][i]['entry']['host'] == 'StakerVault'
                    and run['entries'][i]['entry']['signature'].split('(')[0] == signature
                    and run['entries'][i]['decisions'][j]['site'][1] == line]
    verify_witness(run, i, j, j)
    return {k:v for k,v in d.items() if k in ('kind','risk','basis_sources','operands','writeback_evidence','writeback_pair')}


def evaluate(runs, lock, previous):
    profiles = cli.profile_table()
    results = {}
    for name in lock['profiles']:
        before, after = previous[name], runs[name]
        assert before['implementation'] == lock['previous_implementation_sha256']
        profile = profiles[name.rsplit('--',1)[0], 1]
        assert digest(canonical(profile)) == lock['profile_sha256'][name]
        baseline.validate_profile(after, profile, lock)
        for field in ('compiler','sources','compiled','config','instance_state','diagnostics','stages'):
            assert before[field] == after[field], (name, field)
        expected_graph = dict(before['run_config']['authorization_graph'],
                              snapshot_difference_sha256=lock['difference_question_sha256'])
        assert after['run_config'] == dict(before['run_config'], authorization_graph=expected_graph)
        assert not after['diagnostics'] and all(q['choice'] in ('yes','no') and q['status']=='cache'
                                               for q in after['semantic_requests'])
        assert alert_sites(before) == alert_sites(after)
        results[name] = dict(before=len(before['items']), after=len(after['items']),
            entries=len(after['entries']), compiled=len(after['compiled']), diagnostics=after['diagnostics'],
            existing_limitations=after['stages']['E3']['issues'], same_alert_sites=True,
            cached_requests=len(after['semantic_requests']),
            difference_requests=sum(s.get('kind')=='snapshot difference' for e in after['entries'] for s in e['semantic_sites']))
    book, bancor = lock['profiles']
    lines = {}
    for line, signature in [(168,'transferFrom'), (169,'transferFrom'), (230,'decreaseActionLockedBalance')]:
        lines[str(line)] = {k:backd(r, signature, line) for k,r in [('before',previous[book]), ('after',runs[book])]}
    first, second, fresh = (lines[str(n)]['after'] for n in (168,169,230))
    assert all(v['before']['kind']=='ledger credit' for v in lines.values())
    evidence = first['writeback_evidence']
    assert first['kind']=='debit' and evidence['reads'][0][1]==156 and evidence['guards'][0][1]==157
    assert evidence['arithmetic']=='typed subtraction' and evidence['current_value']=='unproven'
    assert evidence['intervening_opaque_effect'] and evidence['helper'][1:3]==[17,21]
    assert second['kind']=='ledger credit' and not second['basis_sources']
    pair = second['writeback_pair']
    assert pair['debit']==evidence['write'] and pair['amount']==evidence['amount']
    assert (pair['source'],pair['target'],pair['amount'])==('A0','A1','A2')
    assert fresh['kind']=='debit' and fresh['writeback_evidence']['current_value']=='proven'
    assert digest((STRATA/'sample.json').read_bytes()) == lock['gt_index_sha256']
    [label] = [r for r in read(STRATA/'sample.json') if r['gt']==[lock['control_gt']] and r['id'].startswith(bancor+'/')]
    matches = []
    for i,j in runs[bancor]['items']:
        row = runs[bancor]['entries'][i]
        decision = row['decisions'][j]
        if row['entry']==label['entry'] and digest(canonical(decision))==label['sha256']:
            assert label['id']==f'{bancor}/{i}/{j}'
            matches.append(dict(entrypoint=row['entry'], site=decision['site'], operands=decision['operands'],
                basis_sources=decision['basis_sources'], **verify_witness(runs[bancor],i,j,j)))
    [witness] = matches
    return dict(profiles=results, lines=lines, gt55=witness)


def main(rebuild):
    lock = read(HERE/'manifest.json')
    assert cli.implementation() == lock['implementation_sha256']
    for key in ('source_profiles','cohort'):
        assert digest((ROOT/lock[key]).read_bytes()) == lock[key+'_sha256']
    auth = ROOT/'Scanner/scanner/authorization'
    assert digest((auth/'rule.py').read_bytes()) == lock['graph_rule_sha256']
    assert digest((auth/'decider.py').read_bytes()) == lock['prompt_source_sha256']
    _, previous = inputs()
    runs = {}
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        receipt_cache(work/'receipts')
        for name in lock['profiles']:
            folder = work/name
            folder.mkdir()
            profile = cli.profile_table()[name.rsplit('--',1)[0],1]
            runs[name], missing = cli.compile_profile(name,profile,work/'receipts',folder)
            assert not missing
            print(name, len(runs[name]['items']), flush=True)
    result = evaluate(runs,lock,previous)
    if rebuild:
        cli.atomic(HERE/'runs.json.gz', gzip.compress(canonical(runs),mtime=0))
        write(HERE/'results.json', result)
    else:
        assert result == read(HERE/'results.json') and runs == read(HERE/'runs.json.gz')
        for name, sha in read(HERE/'artifacts.json').items():
            assert digest((HERE/name).read_bytes()) == sha, name
    print('Backd 168/169/230 and #55 verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--rebuild', action='store_true', help='replace frozen results and graphs')
    main(parser.parse_args().rebuild)

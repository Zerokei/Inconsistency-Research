"""Recompile the registered dev12 panel and solve both caller branches of the transfer."""
import argparse
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from importlib.util import module_from_spec, spec_from_file_location

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'350-snapshot-debit-writeback'
spec = spec_from_file_location('panel350', PREV/'run.py')
panel = module_from_spec(spec)
spec.loader.exec_module(panel)
cli, read, write, digest, canonical = panel.cli, panel.read, panel.write, panel.digest, panel.canonical


def decision(run, line):
    return next(d for row in run['entries'] if row['entry']['host']=='StakerVault'
                and row['entry']['signature']=='transferFrom(address,address,uint256)'
                for d in row['decisions'] if d['site'][1]==line)


def solve_branch(d, op):
    graph = deepcopy(d['graph'])
    graph['path'].append(len(graph['terms']))
    graph['terms'].append([op, d['values']['U'], d['values']['A0']])
    answer = cli.baseline.solve_graph(canonical(graph))
    assert answer == dict(feasible=True,risk=[False])
    return answer


def run(rebuild):
    lock = read(HERE/'manifest.json')
    assert cli.implementation() == lock['implementation_sha256']
    assert digest((PREV/'artifacts.json').read_bytes()) == lock['previous_artifacts_sha256']
    assert digest((PREV/'runs.json.gz').read_bytes()) == read(PREV/'artifacts.json')['runs.json.gz']
    for key in ('source_profiles','cohort'):
        assert digest((panel.ROOT/lock[key]).read_bytes()) == lock[key+'_sha256']
    auth = panel.ROOT/'Scanner/scanner/authorization'
    assert digest((auth/'rule.py').read_bytes()) == lock['graph_rule_sha256']
    assert digest((auth/'decider.py').read_bytes()) == lock['prompt_source_sha256']
    previous = read(PREV/'runs.json.gz')
    table = cli.profile_table()
    runs, profiles = {}, {}
    with TemporaryDirectory() as temp:
        work = Path(temp)
        panel.receipt_cache(work/'cache')
        for name in lock['profiles']:
            profile = table[name.rsplit('--',1)[0],1]
            assert digest(canonical(profile)) == lock['profile_sha256'][name]
            (work/name).mkdir()
            after, missing = cli.compile_profile(name,profile,work/'cache',work/name)
            assert not missing and all(q['status']=='cache' for q in after['semantic_requests'])
            cli.baseline.validate_profile(after, profile, lock)
            runs[name] = after
            before = previous[name]
            assert before['implementation'] == lock['previous_implementation_sha256']
            for field in ('sources','compiled','compiler','config','instance_state','run_config','diagnostics','stages'):
                assert after[field] == before[field], (name,field)
            old_sites, new_sites = panel.alert_sites(before), panel.alert_sites(after)
            assert not new_sites - old_sites
            removed = [dict(entry=json.loads(entry), site=list(site)) for entry,site in (old_sites-new_sites).elements()]
            profiles[name] = dict(before=len(before['items']),after=len(after['items']),
                                  removed=removed,cached_requests=len(after['semantic_requests']))
            print(name,len(before['items']),len(after['items']),flush=True)
    backd, bancor = lock['profiles']
    sites = profiles[backd]['removed']
    assert sorted(row['site'][1] for row in sites)==[168,169] and not profiles[bancor]['removed']
    lines = {}
    for line in (168,169):
        old, new = (decision(book[backd],line) for book in (previous,runs))
        assert cli.baseline.solve_graph(canonical(old['graph'])) == dict(feasible=True,risk=[True])
        assert new['feasible'] and new['risk']==[False]
        assert new['instruction_evidence']['allowance_checks'][0][1]==154
        assert old['kind']==new['kind'] and old['site']==new['site']
        lines[str(line)] = dict(kind=new['kind'],before=old['risk'],after=new['risk'],
            basis_sources=new['basis_sources'],instruction=new['instruction_evidence'],
            owner=solve_branch(new,'eq'),delegate=solve_branch(new,'ne'))
    lock55 = read(PREV/'results.json')['gt55']
    gt = panel.verify_witness(runs[bancor],lock55['entry'],lock55['decision'],lock55['report_decision'])
    assert gt['decision_sha256']==lock55['decision_sha256']
    result = dict(profiles=profiles,lines=lines,gt55=gt)
    if rebuild:
        write(HERE/'results.json',result)
        cli.atomic(HERE/'runs.json.gz',gzip.compress(canonical(runs),mtime=0))
    else:
        assert read(HERE/'results.json') == result and read(HERE/'runs.json.gz') == runs
        for name, sha in read(HERE/'artifacts.json').items():
            assert digest((HERE/name).read_bytes()) == sha, name


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--rebuild',action='store_true')
    run(parser.parse_args().rebuild)

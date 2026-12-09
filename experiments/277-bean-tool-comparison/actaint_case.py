"""Apply the experiment 11 runner and its gate to the newly admitted source only."""
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/'experiments/11-actaint-buggy-batch/tools'))
import batch_runner_v3 as runner


def main():
    plan = json.loads((HERE/'manifest.json').read_bytes())
    source, = plan['sources'].values()
    path = ROOT/source['path']
    assert runner.sha256(path) == source['sha256'] and list(path.parent.glob('*.sol')) == [path]
    digest = subprocess.check_output(runner._docker_prefix()+['image','inspect',runner.IMAGE,'--format','{{.Id}}'],text=True).strip()
    assert digest == runner.EXPECTED_IMAGE_ID
    compilers = runner.ACTAINT/'.runtime/solc-select'
    baseline = json.loads((runner.EXPERIMENT/'plan.complete-v2.json').read_bytes())
    compiler = next(r['compiler_sha256'] for r in baseline['entries'] if r['compiler_version']=='0.8.6')
    entry = dict(sample_id='sample-'+source['sha256'][:20],root_id='root-'+source['sha256'][:20],
                 _source=path.parent,_entrypoint=path,entrypoint=path.name,entrypoint_sha256=source['sha256'],
                 source_tree_sha256=runner.tree_sha256(path.parent),compiler_version='0.8.6',compiler_sha256=compiler,
                 compiler_settings={},compiler_args=[],target_scope=None,remappings=[])
    forbidden=[plan['case'],plan['case'].split('-')[2],plan['finding']]
    guard=runner.ResourceGuard()
    folder=HERE/'actaint'
    pre=folder/'preflight'
    result_path=pre/'output/host-result.json'
    if result_path.exists():
        result=json.loads(result_path.read_bytes())
    else:
        result=runner._run_preflight(entry,pre,digest,compilers,300,600,forbidden,guard)
    print(result['status'],result.get('candidate_contracts'),flush=True)
    if sys.argv[1]=='detect' and result['status']=='preflight_ready':
        count=result['candidate_contracts']
        cap=min(2*count,24)
        detect=folder/'detect'
        if detect.exists():
            artifact=detect/'output/result.json'
            if artifact.is_file() and json.loads(artifact.read_bytes()).get('status')=='completed':
                print('completed (cached)',flush=True)
                return
            raise RuntimeError('Incomplete detection directory: inspect before dispatching again')
        outcome=runner._run_detection(entry,detect,digest,compilers,'gpt-6-luna',300,600+cap*300,cap,forbidden,guard)
        print(outcome['status'],flush=True)


if __name__=='__main__':
    main()

"""Recompile the small registered panel and a separate normal-configuration scenario."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EX = HERE.parent
sys.path.insert(0,str(EX/'342-transfer-credit-authority'))
from run import run as run_profiles
from pack import digest, read
from rescan_cohort import receipts
sys.path.insert(0,str(EX/'324-scanner-authorization-graph'))
from run_scope import materialize


def normal_configuration(work, root):
    pool, manager = 'src/LiquidityPool.sol','src/InvestmentManager.sol'
    sources = {key:digest((root/key).read_bytes()) for key in
               (pool,manager,'src/PoolManager.sol','src/util/Factory.sol')}
    recipe = EX/'334-relayed-account-settlement/evidence'
    proof = dict(production=sources,recipe={name:digest((recipe/name).read_bytes())
                 for name in ('Deployer.sol','TestSetup.t.sol')})
    fixture = root/'deployment-evidence.json'
    fixture.write_text(json.dumps(proof,sort_keys=True))
    state = dict(schema='scanner-instance-state/v1',scenario='normal-deployment',phase='after-pool-creation',
            sources=sources,instances=dict(pool=dict(source=pool,contract='LiquidityPool'),
                                           manager=dict(source=manager,contract='InvestmentManager')),
            evidence=dict(recipe=dict(kind='normal_test',path=fixture.name,sha256=digest(fixture.read_bytes()))),
            facts=[dict(instance='pool',member='investmentManager',kind='storage',target='manager',evidence='recipe')])
    f = work/'state.json'
    f.write_text(json.dumps(state))
    return f,proof


def scenario(out, guarded=False, exercise=False):
    with TemporaryDirectory() as temp:
        work=Path(temp)
        job = 'formal-c4-munchables' if exercise else 'formal-c4-centrifuge'
        root,compiler=materialize(job,work,work/'cache')
        if guarded:
            source=root/'src/LiquidityPool.sol'
            text=source.read_text()
            for method in ('processDeposit','processMint'):
                line=next(line for line in text.splitlines() if '= investmentManager.'+method+'(receiver,' in line)
                text=text.replace(line,'        require(receiver == msg.sender);\n'+line)
            source.write_text(text)
        options=[]
        if exercise:
            source=root/'src/managers/LockManager.sol'
            fixed=EX.parent/'datasets/test_cases/munchables-h1/fixed/src/managers/LockManager.sol'
            identity=read(fixed.parents[3]/'description/assets/fixed-version.json')['files'][0]['sha256']
            assert digest(fixed.read_bytes())==identity
            def header(text):
                return text.split('    function lockOnBehalf(',1)[1].split('    {',1)[0]
            original = source.read_text()
            updated = header(fixed.read_text())
            assert header(original).splitlines()==[l for l in updated.splitlines() if 'onlyConfiguredContract' not in l]
            source.write_text(original.replace('    function lockOnBehalf('+header(original),
                                               '    function lockOnBehalf('+updated,1))
            proof=dict(fixed_source=identity,variant=digest(source.read_bytes()),edit='verified entry modifier only')
        else:
            state,proof=normal_configuration(work,root)
            options=['--instance-state',str(state)]
        receipts(work/'cache')
        subprocess.run([sys.executable,'-m','scanner','scan',str(root),'--config',str(work/'config.json'),
                        '--solc-js',str(compiler),'--detectors','C1,C2,E1,E2,E3',*options,
                        '--cache',str(work/'cache'),'--output',str(out)],cwd=EX.parent/'Scanner',check=False)
        if not (out/'authorization-graphs.json').is_file():
            raise RuntimeError('Configured Scanner run did not produce a graph')
        (out/'binding-evidence.json').write_text(json.dumps(proof,indent=2)+'\n')


if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    ap.add_argument('--configured-only',action='store_true')
    args=ap.parse_args()
    output=args.output.resolve()
    if not args.configured_only:
        manifest=read(HERE/'manifest.json')
        run_profiles(output/'source',manifest['panel']+manifest['controls'])
    scenario(output/'normal-configuration')
    scenario(output/'guarded-configuration',guarded=True)
    scenario(output/'guarded-exercise',exercise=True)

"""Build typed ASTs from the registered source bundles and original solc binaries."""
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / '348-stratified-authorization-review'))
from sample import ROOT, canonical, digest, profile_table, read, source, write

PANEL = {
    'formal-c4-backd--1': 'protocol/contracts/StakerVault.sol',
    'formal-c4-gro--1': 'contracts/tokens/GERC20.sol',
    'formal-c4-spartan--1': 'contracts/Pool.sol',
    'control': 'Controls.sol',
}


def compile_units(name, control_source=None):
    project = 'formal-c4-backd' if name == 'control' else name.split('--')[0]
    profile = profile_table()[project, 1]
    compiler = ROOT / profile['compiler']['path']
    assert digest(compiler.read_bytes()) == profile['compiler']['sha256']
    units = {'Controls.sol': (HERE/'Controls.sol').read_bytes()} if name == 'control' else {
        u['path']: source(u['sha256'], u.get('source_path')) for u in profile['sources']
    }
    if control_source is not None:
        assert name == 'control'
        units['Controls.sol'] = control_source
    settings = {} if name == 'control' else dict(profile['settings'])
    settings['outputSelection'] = {'*': {'': ['ast']}}
    payload = dict(compiler=str(compiler), root=PANEL[name], input=dict(language='Solidity', settings=settings,
                   sources={f: {'content': raw.decode()} for f, raw in units.items()}))
    result = subprocess.run(['node', str(HERE/'compile.cjs')], input=canonical(payload), capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode()[-1800:])
    return json.loads(result.stdout), units

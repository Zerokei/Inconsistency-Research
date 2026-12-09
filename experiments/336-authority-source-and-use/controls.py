"""Compile lawful controls and equivalent source spellings using the original project settings."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(next(HERE.parent.glob('324-*'))))
from run_scope import materialize

CASES={
    'policy-renamed':('deployment-5edfef1e4e56b21b','Safemoon.sol',[('_accountsTier','positionByIdentity')]),
    'policy-authorized':('deployment-5edfef1e4e56b21b','Safemoon.sol',[
        ('_accountsTier[_sender] = 1;', 'require(_sender == owner()); _accountsTier[_sender] = 1;')]),
    'policy-no-consumer':('deployment-5edfef1e4e56b21b','Safemoon.sol',[
        ('tierIndex = _accountsTier[from];','tierIndex = 0;'),('tierIndex = _accountsTier[_msgSender()];','tierIndex = 0;')]),
    'instruction-reordered':('formal-c4-gro','contracts/Controller.sol',[
        ('vaultIndexes','positionsByRole'),('index > 0 || index <= N_COINS + 1','N_COINS + 1 >= index || 0 < index')]),
    'instruction-conjunction':('formal-c4-gro','contracts/Controller.sol',[
        ('index > 0 || index <= N_COINS + 1','index > 0 && index <= N_COINS + 1')]),
    'instruction-early-exit':('formal-c4-gro','contracts/Controller.sol',[
        ('uint256 index = vaultIndexes[msg.sender];','uint256 index = vaultIndexes[msg.sender]; if (index == 0) revert();')]),
    'record-upstream-fix':('formal-c4-benddao','src/libraries/logic/IsolateLogic.sol',[]),
    'record-same-recipient':('formal-c4-benddao','src/libraries/logic/IsolateLogic.sol',[
        ('ValidateLogic.validateIsolateLiquidateLoan(params, debtGroupData, loanData);',
         'ValidateLogic.validateIsolateLiquidateLoan(params, debtGroupData, loanData); require(loanData.lastBidder == params.msgSender);')]),
    'record-unrelated-refund':('formal-c4-benddao','src/libraries/logic/IsolateLogic.sol',[
        ('debtAssetData, loanData.lastBidder, loanData.bidAmount','debtAssetData, loanData.firstBidder, loanData.bidAmount')]),
    'record-equivalent-decode':('formal-c4-benddao','src/base/BaseModule.sol',[
        ('shr(96, calldataload(sub(calldatasize(), 40)))','div(calldataload(sub(calldatasize(), 40)), 0x1000000000000000000000000)')]),
}
KINDS={'policy':'registered policy selection','instruction':'registered instruction','record':'registered record delivery'}

def control(name):
    job,unit,edits=CASES[name]
    with TemporaryDirectory() as tmp:
        work=Path(tmp)
        src,compiler=materialize(job,work,HERE/'cache')
        source=src/unit
        contents=source.read_bytes()
        if name=='record-upstream-fix':
            case=ROOT/'datasets/test_cases/benddao-h7'
            record=json.loads((case/'description/assets/fixed-version.json').read_bytes())
            assert record['status']=='verified'
            contents=(case/'fixed/IsolateLogic.sol').read_bytes()
            assert hashlib.sha256(contents).hexdigest()==record['files'][0]['sha256']
            (src/'src/libraries/helpers/Errors.sol').write_bytes((HERE/'fixed-Errors.sol').read_bytes())
        for old,new in edits:
            assert old.encode() in contents,(name,old)
            contents=contents.replace(old.encode(),new.encode())
        source.write_bytes(contents)
        config=work/'config.json'
        cfg=json.loads(config.read_bytes())
        for section in cfg['dependency_only_sections'].get(unit,[]):
            section['sha256']=hashlib.sha256(contents).hexdigest()
        config.write_text(json.dumps(cfg))
        out=work/'scan'
        proc=subprocess.run([sys.executable,'-m','scanner','scan',str(src),'--config',str(work/'config.json'),
            '--solc-js',str(compiler),'--detectors','C1,C2,E1,E2,E3','--cache',str(HERE/'cache'),
            '--output',str(out)],cwd=ROOT/'Scanner',capture_output=True)
        assert (out/"report.json").is_file() and proc.returncode in (0,2),(name,proc.stdout,proc.stderr)
        report=json.loads((out/'report.json').read_bytes())
        assert any(s['path']==unit and s['mode']=='typed' for s in report['detectors']['C1']['source_coverage']),(name,report['diagnostics'])
        ledger=json.loads((out/'authorization-graphs.json').read_bytes())
        kind=KINDS[name.split('-')[0]]
        ds=[dict(entry=r['entry']['signature'],site=d['site'],feasible=d['feasible'],risk=d['risk'][0])
            for r in ledger['entries'] for d in r['decisions'] if d['kind']==kind]
        result=dict(unit=unit,source_sha256=hashlib.sha256(contents).hexdigest(),implementation=report['implementation_sha256'],
                    decisions=ds,risks=sum(d['risk'] for d in ds))
        if name=='record-upstream-fix':
            matched=[d for r in ledger['entries'] for d in r['decisions'] if d['kind']==kind]
            result['proof']=[dict(bases=d['basis_sources'],graph=d['graph'],evidence=d['semantic_evidence']) for d in matched]
        print(name,result['risks'],len(ds),flush=True)
        return name,result

if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:
        results=dict(pool.map(control,CASES))
    (HERE/'controls.json').write_text(json.dumps(results,indent=2)+'\n')

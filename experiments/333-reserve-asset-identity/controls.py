"""Controlled variants are prepared outside the source-analysis process."""
import hashlib
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from study import HERE,ROOT,compile_group,evaluate,materialize,read_project

def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()

def rename(text,words):
    replacements={x:'s'+str(i) for i,x in enumerate(words)}
    return re.sub(r'\b('+'|'.join(replacements)+r')\b',lambda m:replacements[m[0]],text)

def replace_once(text,a,b):
    assert text.count(a)==1,a
    return text.replace(a,b)

def fixtures():
    text=(HERE/'Control.sol').read_text()
    names=('Reserves','alpha','beta','voucher','custodian','calculator','stock','separate','observe','normal',
           'single','manual','atPar','quotedConversion','otherBook','differentKeys','independentReads','disjoint',
           'registeredSettlement','redeemable','compute','convert','_pay','units','amount','coin','key','due')
    branch='if (coin == alpha || coin == beta) stock[key]+=amount;\n        else separate[key]+=amount;'
    refactor=replace_once(text,branch,'''bool standard = !(coin != alpha && coin != beta);
        uint256 measured = amount;
        if (!standard) separate[key] = separate[key] + measured;
        else stock[key] = stock[key] + measured;''').replace('stock[key]-=due;', 'stock[key] = stock[key] - due;')
    second='''function another(address coin,address key) external {
        uint256 amount=IAsset(coin).balanceOf(address(this));
        if (coin==voucher) stock[key]+=amount;
        else separate[key]+=amount;
    }
    '''
    declaration='function normal('
    # Remove a different premise in each variant. A source match which merely
    # shares an operation shape or read in an unrelated branch must not qualify.
    panel={
        'source':text,'renamed':rename(text,names),'equivalent':refactor,
        'no_guarded_redemption':replace_once(text,'require(coin == alpha || coin == beta);','require(msg.sender == custodian);'),
        'restricted_reference':replace_once(text,'require(coin == alpha || coin == beta);',
            'require(coin == alpha || coin == beta); require(key == custodian);'),
        'conflicting_domains':replace_once(text,declaration,second+declaration),
        'unrelated_read':replace_once(text,'uint256 amount=IAsset(coin).balanceOf(address(this));',
                                     'uint256 amount=IAsset(alpha).balanceOf(address(this));'),
        'different_holder':replace_once(text,'balanceOf(address(this))','balanceOf(msg.sender)'),
        'another_key':replace_once(text,'else separate[key]+=amount;', 'else separate[coin]+=amount;'),
        'partial_partition':replace_once(text,'else separate[key]+=amount;','else if (key != custodian) separate[key]+=amount;'),
        'mixed_measure':replace_once(text,branch,'if(key == custodian) amount=1;\n        '+branch),
    }
    out={}
    for name,code in panel.items():
        f=dict(unit='Input.sol',path='Input.sol',text=code,role='production',
               sha256=digest(code),target_scope={'dependency_only_sections':[]})
        out[name]=dict(source=f['sha256'],**evaluate(compile_group([f],{},ROOT/'Scanner/node_modules/solc')))
    return out

def target_control(job):
    with TemporaryDirectory() as temp:
        w=Path(temp)
        root,binary=materialize(job,w,w/'cache')
        _,files,settings,_=read_project(root,w/'config.json')
        import gzip,json
        receipt=json.loads(gzip.decompress((HERE.parent/'313-role-graph-project-solve/runs'/job/'01-compile.json.gz').read_bytes()))
        g,=[g for g in receipt['groups'] if any(o['name']=='Pools' for o in g['objects'])]
        files=[dict(f,role='production' if f['path'] in g['production'] else 'dependency') for f in files if f['path'] in g['files']]
        f,=[f for f in files if f['path'].endswith('/Pools.sol')]
        head='function burnSynth(address base, address token, address member) external returns (uint outputBase) {'
        guard='require(base == USDV || base == VADER);'
        assert guard in f['text']
        old=f['sha256']
        f['text']=replace_once(f['text'],head,head+' '+guard)
        f['sha256']=digest(f['text'])
        return dict(original=old,changed=f['sha256'],**evaluate(compile_group(files,settings,binary,g['objects'])))

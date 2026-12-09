import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = HERE.parent / '99-initialization-audit/syntax-fix'

def read(path):
    return json.loads(path.read_text())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def save_new(path, value):
    data = json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    if path.exists() and path.read_text() != data:
        raise ValueError(f'Frozen file differs: {path}')
    path.write_text(data)

def snippet(path, start):
    lines = path.read_text().splitlines()
    code = []
    depth = 0
    opened = False
    for i, raw in enumerate(lines[start-1:], start):
        line = raw.split('//')[0].rstrip()
        if line:
            code.append(f'{i} {line}')
        opened |= '{' in line
        depth += line.count('{') - line.count('}')
        if opened and not depth:
            return '\n'.join(code)
    raise ValueError(path)

# Menu is project-specific and shared across that project's targets.
menus = [
    [('Aquifer.sol',31,'Aquifer.boreWell'),('',4087,'Well.isInitialized'),('Aquifer.sol',91,'Aquifer.predictWellAddress'),('',1861,'Initializable._getInitializedVersion')],
    [('FollowLib.sol',90,'FollowLib._deployFollowNFT'),('FollowNFTProxy.sol',13,'FollowNFTProxy.constructor'),('FollowLib.sol',98,'FollowLib._follow'),('FollowNFTProxy.sol',18,'FollowNFTProxy._implementation')],
    [('',3503,'NFTXVaultFactoryUpgradeable.deployVault'),('',3368,'NFTXVaultFactoryUpgradeable.createVault'),('',2816,'BeaconProxy.constructor'),('',3349,'NFTXVaultFactoryUpgradeable.__NFTXVaultFactory_init')],
    [('',258,'PrizePool.constructor'),('',287,'PrizePool.onlyDrawManager'),('',299,'PrizePool.setDrawManager')],
    [('',3881,'BasePortfolioV2.constructor'),('',1202,'Initializable._disableInitializers'),('',3392,'AbstractVaultV2.constructor')]
]
samples = [('64d109',0,'exclude'),('5d7697',1,'exclude'),('00ab6c',2,'exclude'),('c23ae4',2,'retain'),('94b4a8',3,'retain'),('4d73c8',4,'retain')]
# Freeze the key evidence and reasoning criterion independently of model answers.
criteria = [
    ['1 2','Same clone must pass its initialization version check or creation reverts.'],
    ['1 2','Selector and profile ID passed to the new proxy whose constructor delegatecalls in that proxy storage.'],
    ['1','Same new child address initialized by factory before it returns.'],
    ['1','Child creation cannot close first-call access to owner/implementation on factory itself.'],
    ['1','Constructor accepts zero manager; first setter may choose manager in that state.'],
    ['1','Implementation constructor lock and first initialization of business proxy refer to distinct storage.']
]

def main():
    entries = {i['taskKey']:i for e in read(OLD/'entries.json') for i in e['instances']}
    base = read(OLD/'inputs.json')
    packets, oracle, sources = {}, {}, {}
    for j, (prefix, menu, expected) in enumerate(samples):
        key, = [k for k in entries if k.startswith(prefix)]
        instance = entries[key]
        raw = ROOT/instance['paths'][0]
        assert digest(raw) == instance['sha']
        cards = {}
        for n,(file,line,symbol) in enumerate(menus[menu],1):
            path = HERE/'sources'/file if file else raw
            sources[str(path.relative_to(ROOT))] = digest(path)
            content = snippet(path,line)
            assert re.search(r'\b(function|constructor|modifier)\b',content.splitlines()[0]), (symbol,content[:180])
            cards[str(n)] = dict(file=path.name, symbol=symbol, start=line, source=content)
        sample = chr(65+j)
        packets[sample] = dict(entry_packet=base[key], cards=cards)
        oracle[sample] = dict(taskKey=key, paths=instance['paths'], expected=expected, evidence=criteria[j][0].split(), criterion=criteria[j][1])
    save_new(HERE/'packets.json', packets)
    save_new(HERE/'oracle.json', oracle)
    artifacts = ['packets.json','oracle.json','prompt.txt','trial.py','freeze.py']
    reg = ROOT/'datasets/manifest.json'
    save_new(HERE/'manifest.json', dict(experiment=101, registry_version=213, registry_sha256=digest(reg), parent_inputs_sha256=digest(OLD/'inputs.json'), source_sha256=sources,
      source_commits={'code-423n4/2024-07-basin':'7d5aacbb144d0ba0bc358dfde6e0cc913d25310e','code-423n4/2023-07-lens':'cdef6ebc6266c44c7068bc1c4c04e12bf0d67ead'},
      artifacts={p:digest(HERE/p) for p in artifacts}, model='gpt-6-luna',effort='high',max_output_tokens=10000,max_reads=2,inference_budget=36,
      design='Purposive 6 archived entries from test_cases. Both arms share entry, catalog, prompt and available evidence. Attached arm preloads entire project menu. Self-query arm starts empty. Lens deduplicated. TIME deployment receipt separate.',
      scoring='Compare first voluntary read, retrieved sufficient evidence, final root and cited scope. Correct conditional positive is distinct from unresolved. Compare deployment-window statements separately; no chain data in inference. No resampling after a turn.'))
if __name__=='__main__':
    main()

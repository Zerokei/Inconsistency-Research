"""Compile the verified fix and its pinned import closure as a same-project control."""
import gzip
import hashlib
import json
from study import HERE,ROOT,EX,compiler,evaluate

def fixed_control():
    case=ROOT/'datasets/test_cases/maple-h1'
    record=json.loads((case/'description/assets/fixed-version.json').read_bytes())
    lock=json.loads(gzip.decompress((HERE/'fixed-sources.json.gz').read_bytes()))
    assert record['status']=='verified' and lock['commit']==record['versions'][0]['commit']
    files=[]
    for path,source in lock['sources'].items():
        raw=source['text'].encode()
        assert hashlib.sha256(raw).hexdigest()==source['sha256']
        assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==source['blob']
        main=path=='contracts/MapleLoan.sol'
        if main:
            assert raw==(case/'fixed/MapleLoan.sol').read_bytes() and source['sha256']==record['files'][0]['sha256']
        files.append(dict(path=path,unit=path,role='production' if main else 'dependency',text=source['text'],
                          sha256=source['sha256'],target_scope={'dependency_only_sections':[]}))
    binary=EX/'17-generic-expansion-validation/environment/solcjs/node_modules/solc-0-8-7'
    data=compiler(files,{},binary)
    assert data['compiler'].startswith('0.8.7+')
    return dict(commit=lock['commit'],sources=len(files),compiler=data['compiler'],**evaluate(data))


def equality_ablation(run):
    """Post-scan sensitivity only. The verified patch locations select the comparison."""
    from copy import deepcopy
    from scanner.authorization.rule import classify
    table={}
    for row in run['movements']:
        sig=row['entry']['signature']
        line={'closeLoan(uint256)':63,'makePayment(uint256)':99}[sig]
        guard,=[c for c in row['comparisons'] if c['site'][:2]==['contracts/MapleLoan.sol',line] and c['op']=='>=']
        old_surplus,old_due=guard['operands']
        bound=[[row['values'][a],row['values'][b]] for a,b in
               [(old_surplus,row['surplus']),(old_due,row['quantity'])]]
        cases={}
        for name,assumptions in [('neither',[]),('surplus',bound[:1]),('due',bound[1:]),('both',bound)]:
            graph=deepcopy(row['main']['graph'])
            for a,b in assumptions:
                graph['path'].append(len(graph['terms']))
                graph['terms'].append(['eq',a,b])
            cases[name]=classify(graph)
        table[sig]={'guard_site':guard['site'],'term_pairs':bound,'cases':cases}
    return table

"""Compile the same legal program twice and compare source-independent decisions."""
from study import HERE, ROOT, compiler, digest, evaluate

def controls():
    source = (HERE/'Control.sol').read_text()
    renamed = source
    for old,new in [('Collector','Treasury'),('sink','destination'),('gate','authorized'),
                    ('primary','selected'),('_send','_forward'),('typed(','direct(')]:
        renamed = renamed.replace(old,new)
    samples = {}
    for variant,code in [('original',source),('renamed',renamed)]:
        unit = 'Input.sol'
        file = dict(path=unit,unit=unit,text=code,role='production',sha256=digest(code.encode()),
                    target_scope={'dependency_only_sections':[]})
        data = compiler([file],{},ROOT/'Scanner/node_modules/solc')
        rows = evaluate(data)
        assert all(e['entry']['bytecode'] and 'error' not in e for e in rows)
        samples[variant] = {e['entry']['signature'].split('(')[0]:e['decisions'] for e in rows}
    return samples

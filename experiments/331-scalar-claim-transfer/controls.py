"""Source-independent controls for equivalent writes and unsupported relationships."""
from hashlib import sha256
from study import ROOT,HERE,compiler,evaluate


def run_controls():
    text=(HERE/'Control.sol').read_text()
    changed=text
    for before,after in [('potA','alpha'),('potB','omega'),('first','gateX'),('second','gateY'),
                         ('booked','copiedUnits'),('units','pieces'),('_move','_apply')]:
        changed=changed.replace(before,after)
    results={}
    for name,code in [('original',text),('renamed',changed)]:
        file=dict(path='Input.sol',unit='Input.sol',role='production',text=code,sha256=sha256(code.encode()).hexdigest(),
                  target_scope={'dependency_only_sections':[]})
        results[name]=evaluate(compiler([file],{},ROOT/'Scanner/node_modules/solc'))
    return results

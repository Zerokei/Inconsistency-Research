"""Development counterfactuals and legally authenticated, case-neutral controls."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from study import HERE, JOBS, compile_group, controls, evaluate, materialize, read_project, digest

def rename(text, changes):
    return re.sub(r'\b('+'|'.join(map(re.escape,changes))+r')\b',lambda m:changes[m[0]],text)

def fixtures():
    text=(HERE/'Control.sol').read_text()
    names=['Ledger','owner','destination','booked','batches','requireMember','optionalMembers','counted','copies',
           'sameSize','afterCheck','skippedEffect','equivalentGuard','unrelatedGate','inspectFirst','postTest',
           'storageBound','anyMember','noneInvalid','group','cursor','recipient','others','aliasOfGroup','reporter']
    neutral=rename(text,{n:f'x{i}' for i,n in enumerate(names)})
    src='for (uint256 i; i < group.length; i++) {\n            if (group[i] != address(0)) return true;\n        }'
    new='uint256 pos = 0;\n        while (group.length > pos) {\n            if (group[pos] != address(0)) return true;\n            pos++;\n        }'
    assert text.count(src)==1
    return {n:controls(t) for n,t in [('source',text),('renamed',neutral),('while',text.replace(src,new))]}

def target_controls():
    with TemporaryDirectory() as temp:
        w=Path(temp)
        root,binary=materialize(JOBS[0],w,w/'cache')
        _,files,settings,_=read_project(root,w/'config.json')
        target,=[f for f in files if f['role']=='production']
        original=target['text']
        fragment='return (_r.length == _s.length) && (_s.length == _v.length);'
        assert original.count(fragment)==1
        names=['BGeoToken','isSigned','isSigners','checkSignParams','_containsSigner','_signers','_r','_s','_v',
               '_amount','_receiver','mint']
        variants={'renamed':rename(original,{n:f'p{i}' for i,n in enumerate(names)}),
                  'nonempty':original.replace(fragment,'return (_r.length > 0) && (_r.length == _s.length) && (_s.length == _v.length);')}
        outputs={}
        for name,text in variants.items():
            h=digest(text.encode())
            sources=[dict(f,text=text,sha256=h) if f is target else f for f in files]
            data=compile_group(sources,settings,binary)
            outputs[name]=dict(sha256=h,compiler=data['compiler'],rows=evaluate(data,sources))
        return outputs

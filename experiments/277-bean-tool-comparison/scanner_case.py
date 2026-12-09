"""Evaluate the target entry with the released economic detectors, without disclosing the reference."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parent
ROOT=EXP.parent
sys.path.insert(0,str(EXP/'_shared'))
from src.detection import taint_budget


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def node(script, payload, *args):
    proc=subprocess.run(['node',script,*args],input=json.dumps(payload).encode(),stdout=subprocess.PIPE,check=True)
    return json.loads(proc.stdout)


def dump(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')


def prepare():
    out=HERE/'scanner'; out.mkdir(exist_ok=True)
    src,=json.loads((HERE/'manifest.json').read_bytes())['sources'].values()
    raw=(ROOT/src['path']).read_bytes(); h=hashlib.sha256(raw).hexdigest()
    assert h==src['sha256']
    unit=dict(sha=h,path=src['path'],production=['Bean'],version='0.8.6',target_scope=None)
    e3,=node(EXP/'247-economic-credit-targets/detector.cjs',dict(units=[unit],contexts=False))
    assert e3['state']=='typed' and e3['entries']>0
    dump(out/'e3-static.json',e3)
    sig='claim(address[],uint256[],uint256[],uint256,uint256,bytes)'
    bounds=json.loads((EXP/'220-direct-debit/manifest.json').read_bytes())['bounds']
    packet=node(EXP/'220-direct-debit/extract.cjs',dict(source=raw.decode(),compiler_version='0.8.6',bounds=bounds,target=dict(contract='Bean',function='claim',signature=sig)))
    ir=packet['ir']
    sys.path.insert(0,str(EXP/'220-direct-debit'))
    from direct_debit import queue,authorize
    q=queue(ir); review=authorize(ir,q)
    dump(out/'e1-static.json',dict(queue=q,review=review))
    if not q['candidates']: return
    ctx=load(EXP/'222-debit-taint-handoff/detector.py','hints')
    rules=load(EXP/'225-bound-authorization-taint/batch.py','bindings')
    funcs=node(HERE/'scanner_context.cjs',{})
    line=q['entry']['source']['start_line']
    related=sorted({c['source']['start_line'] for c in q['candidates']})
    obs=dict(entry=[h[:10],line,sig],related_lines=[[h[:10],n] for n in related],candidates=q['candidates'])
    base=dict(question='',observations=obs,documents=[ctx.archived.document(raw,h,funcs,[line,*related])])
    base=ctx.attach_hints(base,q,review,raw,funcs)
    base['question']=(EXP/'225-bound-authorization-taint/question.txt').read_text().strip()
    base['obligations']=[rules.obligation(c) for c in base['observations']['candidates']]
    final=node(HERE/'scanner_context.cjs',base,'declarations')
    dump(out/'e1-packet.json',final)
    sys.modules.pop('prepare',None)
    sys.path.insert(0,str(EXP/'211-substep-decider-e2e'))
    taint=load(EXP/'211-substep-decider-e2e/taint.py','taint_wire')
    prompt=(EXP/'234-economic-taint-regression/prompt.txt').read_text()
    prior=json.loads((EXP/'234-economic-taint-regression/manifest.json').read_bytes())
    wire=taint_budget.prepare_request(taint.body(final,prompt,prior,prior['max_output_tokens']))
    taint_budget.check_request(wire,hashlib.sha256(wire).hexdigest())
    (out/'e1-request.json').write_bytes(wire)
    dump(out/'e1-request-pin.json',{'sha256':hashlib.sha256(wire).hexdigest()})


if __name__=='__main__':
    if sys.argv[1:] == ['submit']:
        out=HERE/'scanner'
        wire=(out/'e1-request.json').read_bytes()
        pin=json.loads((out/'e1-request-pin.json').read_bytes())['sha256']
        subprocess.run([sys.executable,taint_budget.__file__,'submit','--sha256',pin,
                        '--journal',out/'receipts'],input=wire,check=True)
    else:
        prepare()

"""Compile each pinned profile and derive summaries across entries of the same host."""
import argparse
from collections import defaultdict
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
EX=HERE.parent
ROOT=EX.parent
sys.path[:0]=[str(HERE),str(ROOT/'Scanner'),str(EX/'330-custody-asset-choice'),str(EX/'324-scanner-authorization-graph')]
from run_scope import materialize
from scanner.source import read_project
from scanner.authorization.extract import Extractor
from scanner.authorization.graph import Graph
from scanner.authorization.rule import classify
from scanner.authorization.terms import path
from claims import amount,unique_uses,offsets,movements,source_evidence,internal_source,fixed_casts,receipt_links
from arithmetic import bind_return,certificate
from lower_claim import graph_for

JOBS=('formal-c4-maple','formal-c4-decent','formal-c4-behodler','deployment-f544d0a6eb18055f',
      'formal-c4-init-capital','formal-c4-pooltogether-july')

def compiler(files,settings,binary):
    proc=subprocess.run(['node',str(HERE/'frontend.cjs')],text=True,capture_output=True,
        input=json.dumps(dict(files=files,settings=settings,compiler=str(binary))))
    if proc.returncode:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)

def solved(g,extra=(),*,path_only=False):
    extra_ids=[g.predicate(x) for x in extra]
    graph=deepcopy(g.export())
    graph['path'].extend(extra_ids)
    if path_only:
        graph['decisions']=[]
    return dict(graph=graph,**classify(graph))

def call_chain(m,e):
    chain=[]
    frame=e['f']
    while frame:
        current=m.frames[frame]
        if current['line']:
            chain.append(current['line'])
        frame=current['p']
    return chain


def evaluate(data,anchor_uses=True):
    groups=defaultdict(list)
    errors=[]
    for r in data['rows']:
        ir=r.get('ir')
        problem=(r.get('error','missing IR') if not ir else 'no bytecode' if not r['entry']['bytecode'] else
                 'IR bound' if ir['limits']['truncated'] else 'no successful exit' if ir['frames'][1]['end'] is None else None)
        if problem:
            errors.append(dict(entry=r['entry'],reason=problem))
            continue
        m=Extractor(ir,r['entry'],data['state'],{}, {}, None)
        groups[r['entry']['host_file'],r['entry']['host']].append(m)
    table=offsets(data['deltas'])
    returns={(p,*r['span']):r['body'] for p,rs in data['returns'].items() for r in rs}
    proofs,records=[],[]
    for models in groups.values():
        uses=unique_uses(models,table) if anchor_uses else {}
        proofs.extend(dict(slot=u.slot,role=u.role,asset=u.asset,**u.receipt) for rows in uses.values() for u in rows)
        for m in models:
            for x in movements(m,table,uses):
                evaluated=internal_source(m,x.surplus_key,x.debit)
                expression=None
                if evaluated:
                    frame_id,frame=evaluated
                    loc=frame['def']
                    template=returns.get((loc[0],*loc[3:]))
                    if template:
                        expression=bind_return(template,m,frame_id)
                else:
                    expression=['value',x.surplus]
                numeric=certificate(x,expression) if expression is not None else None
                source=source_evidence(m,x.surplus_key,x.debit)
                receipts=receipt_links(m,x,expression,source)
                g=graph_for(m,x,receipts)
                base=solved(g)
                # A path with no incoming transfer, including sufficient existing
                # balance even with zero surplus, is more specific than a bare alarm.
                no_payment=[('not',path(p['c'])) for p in x.funding]
                no_payment += [('=',m.val(amount(p)),'0') for p in x.funding]
                skipped=solved(g,[*no_payment,('=',x.surplus,'0')])
                covered=[solved(g,[path(p['c']),('>',m.val(amount(p)),'0')]) for p in x.funding]
                own=solved(g,[('=','U',x.origin.role)])
                existing=Graph(m,x.debit,g.operands['scope'],x.origin.role)
                adequate=[solved(existing,[m.guards_for(x.credit),*fixed_casts(m),path(p['c']),
                          ('>',m.val(amount(p)),'0'),('>',x.quantity,'0'),('>=',x.surplus,x.quantity)],path_only=True)
                          for p,_ in receipts]
                full=solved(existing,[m.guards_for(x.credit),*no_payment,*fixed_casts(m),
                            ('>',x.quantity,'0'),('>=',x.surplus,x.quantity)],path_only=True)
                values={key[1]:i for key,i in g.ids.items() if key[0]=='v' and i<len(base['graph']['terms'])}
                checks=[dict(site=c['at'],op=m.guards[i][0],operands=list(m.guards[i][1:])) for i,c in
                        enumerate(m.ir['conds'][1:],1) if c.get('at') and m.guards[i][0] in ('>=','>','<=','<')
                        and all(arg in values for arg in m.guards[i][1:])]
                records.append(dict(values=values,comparisons=checks,numeric=numeric,entry=m.entry, debit=x.debit['at'], credit=x.credit['at'],
                    origin=x.origin.role,recipient=x.recipient.role,scope=g.operands['scope'],quantity=x.quantity,
                    quantity_source=x.quantity_key,surplus=x.surplus,surplus_source=x.surplus_key,
                    surplus_evidence=source,pulls=[dict(site=p['at'],chain=call_chain(m,p),asset=m.val(p.get('asset')),payer=m.val(p.get('from')),
                                to=m.val(p.get('to')),amount=m.val(amount(p))) for p in x.funding],bases=g.provenance,
                    main=base,no_new_funds=skipped,caller_funded=covered,holder=own,prior_surplus=full,funded_no_debit=adequate))
    return dict(entries=len(data['rows']),analyzed=sum(map(len,groups.values())),skipped=errors,
                withdrawal_uses=proofs,movements=records)

def run(job):
    with TemporaryDirectory() as tmp:
        w=Path(tmp)
        root,binary=materialize(job,w,w/'cache')
        _,files,settings,_=read_project(root,w/'config.json')
        receipt=json.loads(gzip.decompress((EX/'313-role-graph-project-solve/runs'/job/'01-compile.json.gz').read_bytes()))
        groups=[]
        for group in receipt['groups']:
            sources=[dict(f,role='production' if f['path'] in group['production'] else 'dependency')
                     for f in files if f['path'] in group['files']]
            data=compiler(sources,settings,binary)
            scored=evaluate(data)
            stripped=evaluate(data,anchor_uses=False)
            scored['without_roles']={'entries':stripped['entries'],'movements':len(stripped['movements'])}
            groups.append(scored)
        return dict(config=receipt['config_sha256'],compiler_sha256=receipt['compiler_sha256'],
                    compiler=receipt['compiler'],sources={f['path']:f['sha256'] for f in files},
                    uncompiled=receipt['uncompiled'],groups=groups)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as pool:
        out=dict(zip(JOBS,pool.map(run,JOBS),strict=True))
    args.output.write_bytes(gzip.compress(json.dumps(out,sort_keys=True).encode(),mtime=0))

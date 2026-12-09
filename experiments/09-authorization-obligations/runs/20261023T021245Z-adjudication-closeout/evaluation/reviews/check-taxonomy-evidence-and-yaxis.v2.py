"""Read-only evidence identity/closure audit; writes new closeout records only."""
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

here=Path(__file__).parent
spec=importlib.util.spec_from_file_location('b_review_defs',here/'review-b-second.v1.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def ref(path,a,b,claim):
    p=Path(path); assert 1<=a<=b<=len(p.read_text().splitlines())
    return {'path':str(p),'sha256':m.sha(p),'line_start':a,'line_end':b,'claim':claim}

old=Path('experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot')
yaxis=[]
for op in (old/'inputs').glob('*/origin-v7*.json'):
    d=json.loads(op.read_text())
    if '/shared/yaxis/' not in d.get('source_root',''):continue
    root=Path(d['source_root']); files={x['source_path']:x for x in d['source_files']}
    seeds=[str(root/'contracts/v3/controllers/Controller.sol'),str(root/'contracts/v3/Manager.sol')]
    graph={}
    for x in d['import_resolution']:
        if isinstance(x.get('target'),dict) and x['target'].get('path'):
            graph.setdefault(x['file'],set()).add(x['target']['path'])
    closure=set(); todo=seeds[:]
    while todo:
        f=todo.pop()
        if f in closure:continue
        closure.add(f);todo.extend(graph.get(f,set())-closure)
    assert all(f in files for f in closure)
    for f in closure:assert m.sha(f)==files[f]['sha256']
    obstacles=[str(root/'contracts/v3/converters/StablesConverter.sol'),str(root/'contracts/v3/strategies/NativeStrategyCurve3Crv.sol')]
    assert all(f not in closure for f in obstacles)
    st=Path(obstacles[0]).read_text().splitlines();bad=[i for i,x in enumerate(st,1) if 'if (_output == address(_token) {' in x];assert len(bad)<=1
    nt=Path(obstacles[1]).read_text().splitlines();dec=[i for i,x in enumerate(nt,1) if 'IERC20(usdc).decimals()' in x];assert len(dec)<=1
    ctrl=Path(seeds[0]); ct=ctrl.read_text().splitlines()
    add=next(i for i,x in enumerate(ct,1) if 'function addStrategy(' in x)
    remove=next(i for i,x in enumerate(ct,1) if 'function removeStrategy(' in x)
    mgr=Path(seeds[1]);mt=mgr.read_text().splitlines();setallowed=next(i for i,x in enumerate(mt,1) if 'function setAllowedVault(' in x)
    yaxis.append({
      'input_id':d['input_id'],'revision':root.name,'source_root':str(root),
      'origin_manifest':str(op),'origin_sha256':m.sha(op),'body_sha256':d['prompt_sha256'],
      'qualification':'admit_local_target_with_limitations','whole_repository_build':'unknown_not_compiled',
      'target':'yaxis-m13 governance-approved vault precondition in Controller addStrategy/removeStrategy',
      'target_import_closure':{'seeds':seeds,'file_count':len(closure),
                              'files':[{'path':f,'sha256':m.sha(f)} for f in sorted(closure)],
                              'unrelated_concrete_modules_in_closure':False},
      'evidence':[ref(ctrl,1,24,'Target imports converter/strategy interfaces, not the malformed concrete converter or NativeStrategy.'),
                  ref(ctrl,add,min(add+31,len(ct)),'Add-strategy local role/policy/list update; no required concrete converter execution when timeout=0.'),
                  ref(ctrl,remove,min(remove+32,len(ct)),'Remove-strategy policy and local list mutation; downstream interface paths are conditional.'),
                  ref(mgr,setallowed,min(setallowed+10,len(mt)),'Governance owns the allowedVaults decision.')]
                  + ([ref(obstacles[0],bad[0]-3,bad[0]+4,'Static textual observation in this revision: malformed conditional parentheses in separate concrete module; no observed compiler rejection.')] if bad else [])
                  + ([ref(obstacles[1],dec[0]-4,dec[0]+3,'Static textual observation in this revision: decimals called through IERC20 in separate concrete strategy; no compiler invocation.')] if dec else []),
      'observed_static_obstacles_in_this_revision':{'malformed_StablesConverter_condition':bool(bad),'NativeStrategy_IERC20_decimals_call':bool(dec)},
      'reason':'The frozen target is a local authorization predicate before Controller list mutation; all of its actual static imports and Manager policy code are available. The fixed revision has two observed whole-scope syntax/type obstacles in concrete modules outside this target’s import closure. The corresponding buggy revision does not contain those two problematic lines. This supports source-level adjudication of the narrowly frozen target for both arms; it does not certify full-repository build success, deployed source correspondence or execution of those broken concrete modules.',
      'new_finding_limits':'Other Yaxis findings must preserve their own local storage/ownership proof or explicitly normal compatible interface component conditions. Do not silently use the malformed concrete module as a successful runtime dependency. Whole-system deployability is unknown.',
      'denominator_action':'Preserve frozen planned membership and both-arm treatment; no registry/input/target decision is silently changed by this appendix.'})
assert len(yaxis)==2, len(yaxis)
erc=old/'acquisition/dependencies/a5baa2d38d3715494980/token/ERC20/IERC20.sol'
assert 'function decimals' not in erc.read_text()
m.save('input-qualification.yaxis.local-target.v1.json',{
 'schema_version':'1','created_at':datetime.now(timezone.utc).isoformat(),'reviewer':'assistant/taxonomy_review',
 'scope':'Post-hoc source-qualification clarification of already known Yaxis observations; no new detection/corpus/input change.',
 'qualifications':yaxis,
 'dependency_evidence':ref(erc,1,len(erc.read_text().splitlines()),'Supplied IERC20 interface has no decimals member; actual compiler behavior was not tested.'),
 'correction_to_prior_generic_warning':'Earlier per-candidate generic Yaxis build warnings must not be read as saying both revisions contain these defects: the two precise observed lines occur in fixed f745 only; buggy cf7d lacks them. No actual compiler was run on either revision.',
 'not_performed':['Compilation','EVM replay','Deployed bytecode matching','Model or network calls'],
 'timing_limit':'Clarification follows prior frozen-output reviews and cannot be represented as a pre-inference qualification decision.'})

artifacts=[m.R/'val-supp-a-wave03.candidate-review.v1.json',
           m.OUT/'val-supp-b-wave02.second-review.taxonomy.v1.json',
           m.OUT/'val-supp-b.crosswave-second-review.taxonomy.v1.json']
checks=[]
for p in artifacts:
    count=[0]; problems=[]
    def visit(v):
        if isinstance(v,dict):
            path=v.get('path',v.get('file')); digest=v.get('sha256',v.get('source_sha256'))
            a=v.get('line_start',v.get('line')); b=v.get('line_end',v.get('end_line',a))
            if path and digest and a is not None:
                count[0]+=1
                if m.sha(path)!=digest:problems.append({'path':path,'problem':'hash'})
                elif not 1<=a<=b<=len(Path(path).read_text().splitlines()):problems.append({'path':path,'problem':'line_range','a':a,'b':b})
            for x in v.values():visit(x)
        elif isinstance(v,list):
            for x in v:visit(x)
    visit(json.loads(p.read_text()))
    checks.append({'path':str(p),'sha256':m.sha(p),'evidence_references_checked':count[0],'problems':problems})
assert not any(x['problems'] for x in checks), checks
m.save('taxonomy-review.evidence-integrity.closeout.v1.json',{
 'schema_version':'1','created_at':datetime.now(timezone.utc).isoformat(),'reviewer':'assistant/taxonomy_review',
 'checks':checks,'passed':True,'meaning':'Only actual source hashes and line bounds; not proof of semantic truth, compilation or dynamic reachability. Prior artifacts read-only.'})

"""Register explicit compile/context-only sections without changing source or GT."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import html
import hashlib
import json
import case_metadata
import metadata_layout
import source_target_scope as roles

POLICY = "explicit-dependency-only-target-sections-v1"


def prepare(wb, run, case_id, source_path, selected, request, evidence):
    run=Path(run).resolve();run.relative_to((wb.WORKBENCH/'source-scope-pruning-runs').resolve())
    if run.exists():raise ValueError('Use a new target-role transaction')
    manifest,_,rows=wb.load_state();row=rows[case_id];case=wb.case_directory(row);source=case/source_path
    if source.is_symlink() or source.resolve().parent != (case/'buggy').resolve():raise ValueError('Only direct registered buggy sources are supported')
    record=next(s for s in row['source_files'] if s['path']==wb.rel(source));raw=source.read_bytes()
    if record['sha256']!=wb.sha256(source):raise ValueError('Source binding differs')
    sections=roles.sections(raw);chosen=[s for s in sections if s['original_path'] in selected]
    if len(chosen)!=len(set(selected)) or set(evidence)!=set(selected) or not request:raise ValueError('Explicit role decision/evidence missing')
    scope={'schema_version':1,'source_sha256':record['sha256'],'dependency_only_sections':chosen}
    roles.validate_scope(raw,scope)
    meta=wb.read_json(case/'description/case.json')
    parents=[wb.DATA/'manifest.json',wb.DATA/'ac_categories.json',source,case/'description/case.json',case/'description/index.html']
    parents += [case/'description'/p for p in case_metadata.detail_paths(meta).values()]
    run.mkdir(parents=True)
    wb.atomic_write(run/'plan.json',wb.json_bytes({'policy_id':POLICY,'case_id':case_id,'source_path':source_path,
        'target_scope':scope,'user_decision':request,'scope_evidence':evidence,'parent_files_sha256':{wb.rel(p):wb.sha256(p) for p in parents}}))
    wb.atomic_write(run/'integrity.json',wb.json_bytes({'plan.json':wb.sha256(run/'plan.json')}))


def apply(wb,run,reason):
    run=Path(run).resolve();run.relative_to((wb.WORKBENCH/'source-scope-pruning-runs').resolve())
    if (run/'applied.json').exists() or (run/'failed.json').exists():raise ValueError('Role transaction already attempted')
    if wb.read_json(run/'integrity.json')!={'plan.json':wb.sha256(run/'plan.json')}:raise ValueError('Role plan seal differs')
    plan=wb.read_json(run/'plan.json')
    if plan['policy_id']!=POLICY or not plan['user_decision'] or not reason:raise ValueError('Role authorization missing')
    for p in plan['parent_files_sha256']:
        path=wb.ROOT/p
        if Path(p).is_absolute() or '..' in Path(p).parts or path.is_symlink() or not path.resolve().is_relative_to(wb.ROOT):raise ValueError('Unsafe role parent path')
    before={wb.ROOT/p:(wb.ROOT/p).read_bytes() for p in plan['parent_files_sha256']}
    if any(wb.sha256(p)!=plan['parent_files_sha256'][wb.rel(p)] for p in before):raise ValueError('Role parent changed')
    manifest,_,rows=wb.load_state();row=rows[plan['case_id']];case=wb.case_directory(row);source=case/plan['source_path']
    scope=roles.require_scope_coverage(source.read_bytes(),plan['target_scope'])
    meta_path=case/'description/case.json';raw_meta=wb.read_json(meta_path);metadata=case_metadata.expand_metadata(raw_meta,case,row)
    original_reference=deepcopy(metadata['evaluation_reference'])
    for f in original_reference['findings']:
        for loc in f['locations']+f['evidence']:
            if loc.get('path')!=plan['source_path']:continue
            if any(max(loc['start_line'],s['start_line'])<=min(loc['end_line'],s['end_line']) for s in scope['dependency_only_sections']):
                raise ValueError('Dependency role would exclude existing GT evidence')
    for collection,name in [(metadata['sources'],'../'+plan['source_path']),(row['source_files'],wb.rel(source))]:
        matches=[r for r in collection if r['path']==name]
        if len(matches)!=1 or matches[0].get('target_scope'):raise ValueError('Source role is ambiguous or already assigned')
        matches[0]['target_scope']=deepcopy(scope)
    event={'policy_id':POLICY,'case_id':plan['case_id'],'source_path':plan['source_path'],'run':wb.rel(run),
        'source_sha256':scope['source_sha256'],'dependency_only_sections':scope['dependency_only_sections'],'user_decision':plan['user_decision']}
    metadata['source_records'].setdefault('source_target_scope_runs',[]).append(event)
    compact,details=case_metadata.split_metadata(metadata,version=raw_meta['metadata_schema_version'])
    pending={meta_path:wb.json_bytes(compact)};pending.update({case/'description'/name:data for name,data in details.items()})
    case_metadata.register_details(row,case,wb.ROOT,details)
    page=case/'description/index.html';text=page.read_text();head,close,tail=text.rpartition('</article>')
    note='<section data-record-type="source-target-role"><h2>仅作编译与上下文依赖</h2><p>'+html.escape(reason)+'；'+str(len(scope['dependency_only_sections']))+'个依赖段保留原字节，不作为独立检测目标，不改变GT事实。</p></section>\n'
    pending[page]=metadata_layout.render_links(head+note+close+tail,compact).encode()
    for keys,p in [(['case_json_sha256','metadata_sha256'],meta_path),(['description_sha256','detail_sha256'],page)]:
        for key in keys:
            if key in row:row[key]=hashlib.sha256(pending[p]).hexdigest()
    manifest['registry_version']+=1;manifest['updated_at']=datetime.now(timezone.utc).date().isoformat()
    manifest.setdefault('source_target_scope_runs',[]).append(event);pending[wb.DATA/'manifest.json']=wb.json_bytes(manifest)
    if metadata['evaluation_reference']!=original_reference or not set(pending)<=set(before):raise ValueError('Role update changes protected reference or unbound paths')
    for p,data in before.items():
        if p.read_bytes()!=data:raise ValueError('Concurrent role parent change')
        wb.atomic_write(run/'before'/p.relative_to(wb.ROOT),data)
    for p,data in pending.items():wb.atomic_write(run/'after'/p.relative_to(wb.ROOT),data)
    journal={'event':event,'before_sha256':{wb.rel(p):hashlib.sha256(b).hexdigest() for p,b in before.items()},
        'after_sha256':{wb.rel(p):hashlib.sha256(b).hexdigest() for p,b in pending.items()},'new_model_calls':0,'source_or_gt_bytes_changed':False}
    try:
        for p,data in pending.items():wb.atomic_write(p,data)
        errors=wb.validate_dataset()
        if errors:raise ValueError('; '.join(errors[:20]))
        wb.atomic_write(run/'applied.json',wb.json_bytes(journal))
    except BaseException as exc:
        for p in pending:wb.atomic_write(p,before[p])
        wb.atomic_write(run/'failed.json',wb.json_bytes(dict(journal,error=str(exc))));raise
    return len(scope['dependency_only_sections'])

"""Apply one user-confirmed review locally, rebuild, validate and refresh preview.

Usage: uv run python vulnerability-atlas/tools/update_case.py --input review.json
This tool has no publishing, Git push or Sites credential code.
"""
import argparse
import copy
from datetime import date, datetime
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from preview import start as start_preview
from site_stats import progress
from classification import normalize_decision, pattern_ids
from repository_paths import find_repository_root

SITE = Path(__file__).resolve().parents[1]
REPO = find_repository_root(__file__)
FILES = {
    'cases': 'content/cases.json', 'details': 'content/detail-pages.json',
    'taxonomy': 'content/classification.json', 'catalog': 'content/catalog.json',
    'prepared': 'content/prepared-reports.json', 'generation': 'content/report-generation.json',
    'ledger': 'content/report-evidence/2026-10-15/c4-ledger.json',
    'history': 'content/review-history.json',
}
DETAIL_FIELDS = ('background', 'roles', 'description', 'steps', 'fix', 'primarySources')
CASE_FIELDS = ('id', 'project', 'audit', 'ref', 'severity', 'candidateKeys', 'dataset',
               'title', 'shortDescription', 'snippets')
STATUSES = ('classified', 'difficult', 'excluded', 'unclassified')


def load_content(site=SITE):
    result = {}
    for key, name in FILES.items():
        path = site / name
        result[key] = json.loads(path.read_text()) if path.exists() else {'version': 1, 'entries': []}
    return result


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_case(case, detail):
    for field in CASE_FIELDS:
        require(case.get(field) not in (None, '', []), f'缺少案例字段：{field}')
    require(case['dataset'] in ('Code4rena', 'DeFiHackLabsCVEs'), '未知 dataset')
    for field in DETAIL_FIELDS:
        require(isinstance(detail.get(field), list) and bool(detail[field]), f'缺少详情字段：{field}')
    for field in ('background', 'description', 'steps', 'fix'):
        require(all(text(x) for x in detail[field]), f'{field} 必须为非空段落数组')
    require(all(isinstance(x, dict) and text(x.get('actor')) and text(x.get('role')) for x in detail['roles']), '角色需要 actor 和 role')
    require(all(isinstance(x, dict) and text(x.get('label')) and str(x.get('url', '')).startswith(('https://', 'http://')) for x in detail['primarySources']), '一手来源需要 label 和 HTTP(S) URL')
    for snippet in case['snippets']:
        require(all(snippet.get(k) is not None for k in ('file', 'contract', 'start', 'end', 'notes')), '代码片段需要 file/contract/start/end/notes')
        require(isinstance(snippet['start'], int) and isinstance(snippet['end'], int) and 0 < snippet['start'] <= snippet['end'], '代码片段行号非法')
        require(isinstance(snippet['notes'], list), 'notes 必须为数组')
    require(isinstance(case['candidateKeys'], list) and len(case['candidateKeys']) == len(set(case['candidateKeys'])), 'candidateKeys 必须唯一')


def apply_review(content, review, day):
    """Pure transformation: all rejection paths leave the input untouched."""
    require(isinstance(review, dict), '输入必须为 JSON 对象')
    allowed = {'caseId', 'status', 'patternId', 'patternIds', 'patternSummaries', 'summary', 'reason', 'record', 'evidence', 'batchId'}
    require(not set(review) - allowed, '未知输入字段：' + ', '.join(sorted(set(review) - allowed)))
    case_id = review.get('caseId', '')
    require(isinstance(case_id, str) and bool(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', case_id)), 'caseId 必须为小写 URL 标识')
    require(review.get('status') in STATUSES, 'status 必须为 classified / difficult / excluded / unclassified')
    require(text(review.get('summary')) and text(review.get('reason')), '需要 summary 与 reason，脚本不自行推断漏洞归类')
    decision = normalize_decision({k: review[k] for k in ('status', 'summary', 'reason', 'patternId', 'patternIds', 'patternSummaries') if k in review}, content['taxonomy']['patterns'])
    require(isinstance(review.get('record', {}), dict), 'record 必须为对象')
    require(isinstance(review.get('evidence', {}), dict), 'evidence 必须为对象')
    require(not set(review.get('evidence', {})).intersection({'reportId', 'candidateKeys', 'classificationStatus', 'patternId', 'patternIds', 'patternSummaries'}), 'evidence 不可覆盖案例身份和分类状态')
    result = copy.deepcopy(content)
    existing = next((c for c in result['cases'] if c['id'] == case_id), None)
    report = next((r for r in result['prepared']['reports'] if r['id'] == case_id), None)
    require(existing or (report and report['reportState'] == 'prepared') or review.get('record'), '未知案例；请为暂缓／新条目提供完整 record')
    source = existing or report or {}
    case = {k: copy.deepcopy(v) for k, v in source.items() if k not in ('detail', 'caseId', 'reportState', 'sourceType')}
    detail = copy.deepcopy(result['details'].get(case_id, source.get('detail', {})))
    overrides = copy.deepcopy(review.get('record', {}))
    require(overrides.get('id', case_id) == case_id, 'record.id 必须与 caseId 一致')
    require(isinstance(overrides.get('detail', {}), dict), 'record.detail 必须为对象')
    detail.update(overrides.pop('detail', {}))
    case.update(overrides)
    case['id'] = case_id
    case['shortDescription'] = review['summary']
    linked_keys = [e['key'] for e in result['catalog']['entries'] if e['existingCaseId'] == case_id]
    # Early cases store candidate associations only in the catalog.
    if existing and 'candidateKeys' not in case:
        case['candidateKeys'] = linked_keys
    validate_case(case, detail)
    # External bookmarks use the snippet index and original line numbers.
    for index, old in enumerate(source.get('snippets', [])):
        require(index < len(case['snippets']), '不能删除已有源码片段；补充代码应追加')
        new = case['snippets'][index]
        require(all(old.get(k) == new.get(k) for k in ('file', 'origin', 'path'))
                and new['start'] <= old['start'] and new['end'] >= old['end'],
                '不能移动或缩小已有源码片段，须保留原代码锚点；补充代码应追加')
    entries = {e['key']: e for e in result['catalog']['entries']}
    require(set(case['candidateKeys']) <= set(entries), '包含未知冻结候选 key')
    if existing:
        require(set(existing.get('candidateKeys', linked_keys)) <= set(case['candidateKeys']), '不能移除已关联候选；合并／拆分案例需单独处理')
    if report:
        require(set(report['candidateKeys']) <= set(case['candidateKeys']), '不能丢失原报告关联候选')
    for key in case['candidateKeys']:
        entry = entries[key]
        require(entry['existingCaseId'] in (None, case_id), f'候选已属于其他案例：{key}')
        require(entry['audit'] == case['audit'] and entry['dataset'] == case['dataset'], '候选 audit / dataset 与案例不匹配')
    for other in result['prepared']['reports']:
        require(other['id'] == case_id or not set(other['candidateKeys']).intersection(case['candidateKeys']), '候选已属于其他报告')
    previous = result['taxonomy']['decisions'].get(case_id)
    # Identical input is a no-op, including dates and audit history.
    old_ledger = next((item for item in result['ledger'] if item['reportId'] == case_id), {})
    evidence_unchanged = all(old_ledger.get(k) == v for k, v in review.get('evidence', {}).items())
    if existing == case and result['details'].get(case_id) == detail and previous == decision and evidence_unchanged:
        return result, False
    confirmation = dict(detail.get('confirmation', {}))
    confirmation.update({'date': day, 'basis': 'user-decision', 'classification': review['status'], 'reason': review['reason']})
    if 'mechanism' in confirmation:
        confirmation['mechanism'] = review['reason']
    detail['confirmation'] = confirmation
    if existing:
        result['cases'][result['cases'].index(existing)] = case
    else:
        result['cases'].append(case)
    result['details'][case_id] = detail
    result['taxonomy']['decisions'][case_id] = decision
    result['taxonomy']['version'] += 1
    for name in ('taxonomy', 'catalog', 'prepared'):
        result[name]['updatedAt'] = day
    for key in case['candidateKeys']:
        entries[key].update({'existingCaseId': case_id, 'reviewStatus': 'reviewed'})
    # Reviewed reports refer to the canonical case/detail instead of duplicating prose.
    if report or not existing:
        reference = {'id': case_id, 'candidateKeys': case['candidateKeys'], 'reportState': 'reviewed', 'caseId': case_id}
        if report:
            result['prepared']['reports'][result['prepared']['reports'].index(report)] = reference
        else:
            result['prepared']['reports'].append(reference)
            batch_id = review.get('batchId')
            if not batch_id:
                requested = set(result['generation']['requestedCandidateKeys'])
                batch_id = ('all-remaining-c4' if case['dataset'] == 'Code4rena' else 'all-remaining-incidents') if set(case['candidateKeys']) <= requested else 'manual-review'
            batch = next((b for b in result['prepared']['batches'] if b['id'] == batch_id), None)
            if batch is None:
                require(batch_id == 'manual-review', 'batchId 不存在')
                batch = {'id': batch_id, 'title': '逐例人工复核', 'reportIds': []}
                result['prepared']['batches'].append(batch)
            batch['reportIds'].append(case_id)
    keys = set(case['candidateKeys'])
    held = result['generation']['heldCandidates']
    released = [item['key'] for item in held if item['key'] in keys]
    result['generation']['heldCandidates'] = [item for item in held if item['key'] not in keys]
    if set(case['candidateKeys']) <= set(result['generation']['requestedCandidateKeys']):
        completed = result['generation']['completedReportIds']
        if case_id not in completed:
            completed.append(case_id)
    if released:
        result['generation']['updatedAt'] = day
        result['generation'].setdefault('followupDecisions', []).append({'date': day, 'candidateKeys': released, 'reportId': case_id, 'status': review['status'], 'reason': review['reason']})
    if case['dataset'] == 'Code4rena':
        ledger = next((item for item in result['ledger'] if item['reportId'] == case_id), None)
        if ledger is None:
            ledger = {'reportId': case_id}
            result['ledger'].append(ledger)
        verification = ('用户确认内容修正，分类待定；自动同步记录，不代表脚本独立核实漏洞成立。'
                        if review['status'] == 'unclassified' else
                        '用户确认分类；自动同步记录，不代表脚本独立核实漏洞成立。')
        ledger.update({'candidateKeys': case['candidateKeys'], 'primary': detail['primarySources'][0]['url'],
                       'classificationStatus': review['status'], 'patternIds': decision['patternIds'],
                       'verification': verification})
        ledger.pop('patternId', None)
        ledger.update(review.get('evidence', {}))
    result['history']['entries'].append({'date': day, 'caseId': case_id, 'before': previous, 'after': decision,
                                       'recordFields': sorted(review.get('record', {}))})
    return result, True


def migrate_patterns(content, day):
    """Upgrade live decisions and evidence together, without changing historical reviews."""
    result = copy.deepcopy(content)
    taxonomy = result['taxonomy']
    taxonomy['decisions'] = {key: normalize_decision(value, taxonomy['patterns'])
                             for key, value in taxonomy['decisions'].items()}
    for entry in result['ledger']:
        if 'patternId' in entry or 'patternIds' in entry:
            converted = normalize_decision({'status': entry.get('classificationStatus', 'unclassified'),
                                           **{k: entry[k] for k in ('patternId', 'patternIds') if k in entry}}, taxonomy['patterns'])
            entry.pop('patternId', None)
            entry['patternIds'] = converted['patternIds']
    taxonomy['schemaVersion'] = 2
    changed = result != content
    if changed:
        taxonomy['version'] += 1
        taxonomy['updatedAt'] = day
        result['history'].setdefault('schemaMigrations', []).append({
            'date': day, 'schemaVersion': 2,
            'reason': '支持多个无主次 Pattern 标签；原单标签转换为单元素数组，历史复核快照保持原样。',
        })
    return result, changed


def atomic_write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.atlas-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(raw)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def run_checks(site=SITE, repo=REPO):
    log = site / '.sites-runtime/update.log'
    commands = [
        ['uv', 'run', '--offline', 'python', str(site / 'tools/build_content.py')],
        ['uv', 'run', '--offline', 'python', str(site / 'tools/check_site.py')],
        ['node', '--test', str(site / 'tools/test_database.cjs')],
    ]
    with log.open('w') as handle:
        for command in commands:
            outcome = subprocess.run(command, cwd=repo, stdout=handle, stderr=subprocess.STDOUT)
            if outcome.returncode:
                raise ValueError(f'构建或校验失败，详见 {log}')


def save_and_build(before, after, changed, site=SITE, repo=REPO):
    paths = [site / name for name in FILES.values()] + [site / 'README.md']
    paths += [site / f'content/{name}' for name in ('source-manifest.json', 'catalog-source-manifest.json', 'prepared-source-manifest.json', 'progress.json')]
    originals = {path: path.read_bytes() if path.exists() else None for path in paths}
    try:
        if changed:
            for key, name in FILES.items():
                if before[key] != after[key]:
                    atomic_write(site / name, (json.dumps(after[key], ensure_ascii=False, indent=2) + '\n').encode())
        run_checks(site, repo)
    except BaseException:
        for path, raw in originals.items():
            if raw is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, raw)
        # Restore the old generated preview as well as the authored records.
        outcome = subprocess.run(['uv', 'run', '--offline', 'python', str(site / 'tools/build_content.py')], cwd=repo, capture_output=True)
        # Rebuild can regenerate metadata; restore its exact previous bytes.
        for path, raw in originals.items():
            if raw is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, raw)
        if outcome.returncode:
            raise ValueError('数据已恢复，但旧页面重建也失败；请检查构建环境。')
        raise


def template(content, case_id):
    case = next((c for c in content['cases'] if c['id'] == case_id), None)
    report = next((r for r in content['prepared']['reports'] if r['id'] == case_id), None)
    require(case or report, '未知案例；暂缓条目需按文档提供完整 record')
    decision = content['taxonomy']['decisions'].get(case_id, {})
    return {**({'patternSummaries': copy.deepcopy(decision['patternSummaries'])} if 'patternSummaries' in decision else {}),
            'caseId': case_id, 'status': decision.get('status', 'classified'),
            'patternIds': pattern_ids(decision), 'summary': decision.get('summary', (case or report).get('shortDescription', '')),
            'reason': decision.get('reason', '')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--input', type=Path, help='用户确认的一条复核 JSON；只保存本地')
    group.add_argument('--template', metavar='CASE_ID', help='输出编辑模板，不修改文件')
    group.add_argument('--migrate-patterns', action='store_true', help='将已有单标签升级为多标签格式；保留历史快照')
    parser.add_argument('--date', default=datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat())
    parser.add_argument('--dry-run', action='store_true', help='只校验数据转换，不写文件或启动预览')
    parser.add_argument('--no-preview', action='store_true', help='检查环境使用；仍生成静态预览文件')
    parser.add_argument('--preview-port', type=int, default=8765)
    args = parser.parse_args()
    try:
        require(date.fromisoformat(args.date).isoformat() == args.date, '日期必须为 YYYY-MM-DD')
        require(1 <= args.preview_port <= 65535, '预览端口无效')
        runtime = SITE / '.sites-runtime'
        runtime.mkdir(exist_ok=True)
        with (runtime / 'update.lock').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            before = load_content()
            if args.template:
                print(json.dumps(template(before, args.template), ensure_ascii=False, indent=2))
                return
            review = json.loads(args.input.read_text()) if args.input else None
            after, changed = apply_review(before, review, args.date) if args.input else migrate_patterns(before, args.date)
            changed_files = [name for key, name in FILES.items() if before[key] != after[key]]
            if args.dry_run:
                print(json.dumps({'dryRun': True, 'caseId': review['caseId'] if review else None, 'wouldChange': changed_files, 'published': False}, ensure_ascii=False))
                return
            save_and_build(before, after, changed)
        compiled = json.loads((SITE / 'dist/assets/data.js').read_text().removeprefix('window.ATLAS = ').removesuffix(';\n'))
        url = f'http://127.0.0.1:{args.preview_port}/' + (f'cases/{review["caseId"]}.html' if review else 'index.html')
        preview = {'state': 'not-started'}
        if not args.no_preview:
            try:
                preview = start_preview(args.preview_port)
            except (ValueError, OSError) as error:
                preview = {'state': 'unavailable', 'reason': str(error)}
        print(json.dumps({'saved': True, 'changed': changed, 'caseId': review['caseId'] if review else None, 'published': False,
                          'changedFiles': changed_files, 'progress': progress(compiled), 'localUrl': url, 'preview': preview}, ensure_ascii=False))
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()

"""Build the pattern index and annotated case pages.
Run with: uv run python vulnerability-atlas/tools/build_content.py
"""
import copy
import hashlib
import html
import json
import re
import shutil
from pathlib import Path
from entry_index import build_entry_index
from site_stats import write_progress
from classification import normalize_decision
from repository_paths import find_repository_root

SITE = Path(__file__).resolve().parents[1]
REPO = find_repository_root(__file__)
DIST = SITE / 'dist'
for name in ('cases', 'patterns', 'candidates', 'reports', 'sources', 'annotations', 'evidence', 'assets', 'data'):
    if (DIST / name).exists():
        shutil.rmtree(DIST / name)
    (DIST / name).mkdir(exist_ok=True)
cases = json.loads((SITE / 'content/cases.json').read_text())
details = json.loads((SITE / 'content/detail-pages.json').read_text())
taxonomy = json.loads((SITE / 'content/classification.json').read_text())
catalog = json.loads((SITE / 'content/catalog.json').read_text())
prepared = json.loads((SITE / 'content/prepared-reports.json').read_text())
generation_path = SITE / 'content/report-generation.json'
generation = json.loads(generation_path.read_text()) if generation_path.exists() else {'heldCandidates': []}
held_keys = {item['key'] for item in generation['heldCandidates']}
report_by_key = {}
report_by_id = {report['id']: report for report in prepared['reports']}
assert len(report_by_id) == len(prepared['reports'])
for report in prepared['reports']:
    assert report['reportState'] in ('prepared', 'reviewed')
    if report['reportState'] == 'reviewed':
        assert report['caseId'] in {c['id'] for c in cases}
        assert set(report['candidateKeys']) == {entry['key'] for entry in catalog['entries'] if entry['existingCaseId'] == report['caseId'] and entry['reviewStatus'] == 'reviewed'}
        continue
    for key in report['candidateKeys']:
        assert key not in report_by_key, ('duplicate prepared report coverage', key)
        report_by_key[key] = report
assert set(report_by_key) <= {entry['key'] for entry in catalog['entries'] if entry['reviewStatus'] == 'pending'}
assert {c['id'] for c in cases} == set(taxonomy['decisions'])
assert set(details) == {c['id'] for c in cases}
assert len({entry['key'] for entry in catalog['entries']}) == len(catalog['entries'])
assert len({entry['id'] for entry in catalog['entries']}) == len(catalog['entries'])
assert {entry['existingCaseId'] for entry in catalog['entries'] if entry['reviewStatus'] == 'reviewed'} == set(details)
patterns = {p['id']: p for p in taxonomy['patterns']}
assert len(patterns) == len(taxonomy['patterns'])
manifest = []
compiled = []
favicon = 'data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 32 32%22%3E%3Crect width=%2232%22 height=%2232%22 rx=%228%22 fill=%22%232d5bdf%22/%3E%3Cpath d=%22M10 10h4v4h-4zm8 0h4v4h-4zm-8 8h4v4h-4zm8 0h4v4h-4z%22 fill=%22white%22/%3E%3C/svg%3E'


def document(body, title, base='./', page='index', current='', source=False):
    scripts = '' if source else f'<script src="{base}assets/data.js"></script><script src="{base}assets/database.js"></script><script src="{base}assets/workbench.js"></script><script src="{base}assets/app.js"></script>'
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="description" content="智能合约漏洞分类工作台：Pattern、归类进度、源码注释与来源追溯。">'
            f'<title>{html.escape(title)} · 权限的边界</title><link rel="icon" href="{favicon}">'
            f'<link rel="stylesheet" href="{base}assets/style.css"></head>'
            f'<body data-base="{base}" data-page="{page}" data-current="{current}">{body}{scripts}</body></html>')


def shell(base):
    return (f'<a class="skip" href="#main">跳到主要内容</a>'
            '<header class="site-header"><div class="site-header-inner">'
            f'<a class="brand" href="{base}index.html"><span class="brand-mark" aria-hidden="true">[ ]</span><strong>权限的边界</strong></a>'
            '<nav id="nav" aria-label="分类导航"></nav><span id="page-label" class="sr-only">Pattern 列表</span></div></header>'
            '<main id="main" tabindex="-1"></main><footer class="site-footer"><span>漏洞归类笔记</span><span id="footer-note"></span></footer>')


for authored in cases:
    c = copy.deepcopy(authored)
    reviewed_report = report_by_id.get(c['id'])
    if reviewed_report:
        assert reviewed_report['reportState'] == 'reviewed'
        c['markdownUrl'] = f'reports/{c["id"]}.md'
    decision = normalize_decision(taxonomy['decisions'][c['id']], taxonomy['patterns'])
    assert decision['status'] in ('classified', 'difficult', 'excluded', 'unclassified')
    c['classification'] = decision
    c['detail'] = details[c['id']]
    assert all(c['detail'].get(field) for field in ('background', 'roles', 'description', 'steps', 'fix', 'primarySources'))
    source_types = {entry['sourceType'] for entry in catalog['entries'] if entry['existingCaseId'] == c['id']}
    assert len(source_types) == 1, (c['id'], source_types)
    c['sourceType'] = source_types.pop()
    c['displayProject'] = {'wallet-v1': 'Wallet', 'liquidx-v1': 'LiquidX'}.get(c['id'], c['project'])
    c['displayRef'] = re.sub(r'^([HM])-?(\d+)$', lambda m: f'{m[1]}-{int(m[2]):02d}', c['ref'])
    root = REPO / 'datasets' / c['audit']
    raw = (root / 'ground_truth/ground_truth.md').read_text()
    slug = c['id']
    annotation_url = f'annotations/{slug}.html'
    annotation_body = (f'<main class="source-view"><a class="back" href="../cases/{slug}.html">← 返回漏洞详情</a>'
                       f'<h1>{html.escape(c["displayProject"])} · 数据集历史标注（模型生成）</h1>'
                       '<p>以下为研究数据集中保留的模型生成标注，属于历史辅助材料，不是漏洞原始报告。当前讲解以原报告、事件复现及对应源码为依据。</p>'
                       f'<pre>{html.escape(raw)}</pre></main>')
    (DIST / annotation_url).write_text(document(annotation_body, c['project'] + ' · 模型历史标注', '../', source=True))
    c['sources'] = [{**source, 'kind': 'primary'} for source in c['detail']['primarySources']]
    for s in c['snippets']:
        src = SITE / s['path'] if s.get('origin') == 'site' else root / 'source_code' / s['file']
        assert src.resolve().is_relative_to((SITE / 'content/supplemental-source').resolve()) if s.get('origin') == 'site' else src.resolve().is_relative_to(root.resolve())
        content = src.read_bytes()
        lines = content.decode().splitlines()
        start, end = s['start'], s.pop('end')
        assert 1 <= start <= end <= len(lines), (slug, s)
        s['lines'] = lines[start - 1:end]
        reconstructed = s.get('provenance') == 'reconstructed'
        report_excerpt = s.get('provenance') == 'report-excerpt'
        verified_contract = s.get('provenance') == 'verified-contract'
        s['provenanceLabel'] = '链上验证源码 · 固定实现' if verified_contract else ('原始漏洞报告代码摘录 · 非完整合约' if report_excerpt else ((s.get('provenanceLabel') or '用户提供反编译整理 · 已确认地址与历史代码') if reconstructed else ('审计仓库原始源码 · 固定版本' if s.get('origin') == 'site' else '数据集源码副本 · 原始行号')))
        if s.get('provenance') == 'public-reproduction':
            s['provenanceLabel'] = '公开攻击复现源码 · 原始 PoC'
        for note in s['notes']:
            assert start <= note['from'] <= note.get('to', note['from']) <= end, (slug, note)
            if note.get('contains'):
                assert note['contains'] in '\n'.join(lines[note['from'] - 1:note.get('to', note['from'])]), (slug, note)
        key = hashlib.sha256(str(src.relative_to(REPO)).encode()).hexdigest()[:16]
        s['source'] = f'sources/{key}.html'
        digest = hashlib.sha256(content).hexdigest()
        (DIST / 'sources' / (key + '.sol')).write_bytes(content)
        source_body = (f'<main class="source-view"><a class="back" href="../index.html">← 返回分类列表</a>'
                       f'<h1>{html.escape(s["file"])}</h1><p>{html.escape(str(src.relative_to(REPO)))}</p>'
                       f'<p>{s["provenanceLabel"]} · SHA-256：{digest}</p>'
                       f'<a class="back" href="{key}.sol" download>下载 Solidity 文件</a><pre>' +
                       ''.join(f'<span class="source-row" id="L{i}"><a href="#L{i}">{i}</a>{html.escape(line)}</span>' for i, line in enumerate(lines, 1)) + '</pre></main>')
        (DIST / s['source']).write_text(document(source_body, s['file'] + ' · 源码', '../', source=True))
        source_link = {'label': s['file'], 'url': s['source'] + f'#L{start}', 'local': True, 'kind': 'code', 'detail': s['provenanceLabel']}
        if not any(v.get('url', '').split('#')[0] == s['source'] for v in c['sources']):
            c['sources'].append(source_link)
        manifest.append({'case': slug, 'file': str(src.relative_to(REPO)), 'sha256': digest, 'start': start, 'end': end, 'provenance': 'public-reproduction' if s.get('provenance') == 'public-reproduction' else 'verified-contract' if verified_contract else ('report-excerpt' if report_excerpt else ('reconstructed' if reconstructed else ('audit-repository' if s.get('origin') == 'site' else 'dataset'))), 'copied_source': f'sources/{key}.sol'})
    for number, evidence in enumerate(c.get('evidenceFiles', []), 1):
        source = root / evidence['file']
        if not source.exists():
            # Some frozen checkouts omit user-supplied evidence. Retain the exact
            # archived copy in the Site rather than writing into the dataset.
            source = SITE / 'content/supplemental-evidence' / c['id'] / evidence['file']
        text = source.read_text()
        name = f'{slug}-{number}'
        (DIST / 'evidence' / (name + '.txt')).write_text(text)
        body = (f'<main class="source-view"><a class="back" href="../cases/{slug}.html">← 返回漏洞详情</a>'
                f'<h1>{html.escape(evidence["label"])}</h1><p>{html.escape(evidence["detail"])}</p>'
                f'<a class="back" href="{name}.txt" download>下载文本</a><pre>{html.escape(text)}</pre></main>')
        (DIST / 'evidence' / (name + '.html')).write_text(document(body, evidence['label'], '../', source=True))
        c['sources'].append({'label': evidence['label'], 'url': f'evidence/{name}.html', 'local': True, 'kind': 'evidence', 'detail': evidence['detail']})
    c['sources'].append({'label': '数据集历史标注（模型生成）', 'url': annotation_url, 'local': True, 'kind': 'model', 'detail': '辅助参考 · 非原始报告'})
    compiled.append(c)
    (DIST / 'cases' / (slug + '.html')).write_text(document(shell('../'), c['displayProject'] + ' ' + c['displayRef'], '../', 'case', slug))

order = {case_id: i for i, case_id in enumerate(taxonomy['decisions'])}
compiled.sort(key=lambda c: order[c['id']])
case_by_id = {c['id']: c for c in compiled}
catalog_sources = {}
compiled_catalog = []
for authored_entry in catalog['entries']:
    entry = copy.deepcopy(authored_entry)
    root = REPO / 'datasets' / entry['audit']
    known = case_by_id.get(entry['existingCaseId'])
    ready_report = report_by_key.get(entry['key'])
    entry['reportId'] = ready_report['id'] if ready_report else None
    entry['reportPreparation'] = 'reviewed' if known else 'prepared' if ready_report else 'held' if entry['key'] in held_keys else 'missing'
    assert entry['reviewStatus'] == ('reviewed' if known else 'pending')
    entry['classificationStatus'] = known['classification']['status'] if known else 'unclassified'
    entry['patternIds'] = known['classification']['patternIds'] if known else []
    if known:
        if known.get('functionDisplay'):
            entry['metadataFunction'] = entry['function']
            entry['function'] = known['functionDisplay']
        if known.get('verifiedContract'):
            # A reviewed deployment correction must not rewrite the frozen key.
            entry['verifiedContract'] = copy.deepcopy(known['verifiedContract'])
            entry['datasetSourceFiles'] = copy.deepcopy(entry['sourceFiles'])
            entry['sourceFiles'] = copy.deepcopy(known['verifiedContract']['sourceFiles'])
        if entry['ref'] != known['displayRef']:
            entry['datasetRef'] = entry['ref']
            entry['ref'] = known['displayRef']
        if entry['severity'] != known['severity']:
            entry['datasetSeverity'] = entry['severity']
            entry['severity'] = known['severity']
        entry['title'] = known['title']
        entry['originalSources'] = [{k: value for k, value in s.items() if k != 'kind'} for s in known['sources'] if s['kind'] == 'primary']
        entry['annotationUrl'] = next(s['url'] for s in known['sources'] if s['kind'] == 'model')
        entry['url'] = f'cases/{known["id"]}.html'
        if entry['key'] in {key for report in prepared['reports'] if report['reportState'] == 'reviewed' for key in report['candidateKeys']}:
            alias = f'candidates/{entry["id"]}.html'
            (DIST / alias).write_text(document(shell('../'), known['displayProject'] + ' ' + known['displayRef'], '../', 'case', known['id']))
            shutil.copyfile(DIST / entry['annotationUrl'], DIST / 'annotations' / (entry['id'] + '.html'))
    else:
        assert entry['originalSources']
        entry['url'] = f'candidates/{entry["id"]}.html'
        entry['annotationUrl'] = f'annotations/{entry["id"]}.html'
        if ready_report:
            entry['reportTitle'] = ready_report['title']
            entry['reportProject'] = ready_report['project']
            if ready_report.get('recordType'):
                entry['recordType'] = ready_report['recordType']
            entry['originalSources'] = ready_report['detail']['primarySources']
            if entry['ref'] != ready_report['ref']:
                entry['datasetRef'] = entry['ref']
                entry['ref'] = ready_report['ref']
            if entry['severity'] != ready_report['severity']:
                entry['datasetSeverity'] = entry['severity']
                entry['severity'] = ready_report['severity']
            if ready_report.get('functionDisplay'):
                entry['metadataFunction'] = entry['function']
                entry['function'] = ready_report['functionDisplay']
        gt_path = REPO / entry['groundTruthPath']
        assert gt_path.resolve().is_relative_to(root.resolve())
        raw = gt_path.read_text()
        annotation_body = (f'<main class="source-view"><a class="back" href="../{entry["url"]}">← 返回候选资料</a>'
                           '<h1>项目历史标注（模型生成）</h1>'
                           '<p>本候选尚未复核。以下为数据集中保留的整个项目历史模型标注，属于辅助材料，不是原始漏洞报告。</p>'
                           f'<p>{html.escape(entry["audit"])}</p><pre>{html.escape(raw)}</pre></main>')
        (DIST / entry['annotationUrl']).write_text(document(annotation_body, '项目历史模型标注', '../', source=True))
        (DIST / entry['url']).write_text(document(shell('../'), entry['project'] + ' ' + entry['ref'] + ' · 待复核', '../', 'candidate', entry['id']))
    for source in entry['sourceFiles']:
        src = REPO / source['path']
        supplemental = source.get('origin') == 'site'
        source_root = SITE / 'content/supplemental-source' if supplemental else root
        assert src.resolve().is_relative_to(source_root.resolve()) and src.is_file()
        if supplemental:
            assert source.get('provenance') == 'verified-contract' and source.get('url')
        source_label = '链上验证源码 · 固定实现' if supplemental else '数据集源码副本 · 原始行号'
        key = hashlib.sha256(str(src.relative_to(REPO)).encode()).hexdigest()[:16]
        source['localUrl'] = f'sources/{key}.html'
        if key not in catalog_sources:
            content = src.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            lines = content.decode().splitlines()
            if not (DIST / source['localUrl']).exists():
                (DIST / 'sources' / (key + '.sol')).write_bytes(content)
                body = (f'<main class="source-view"><a class="back" href="../catalog.html">← 返回全量索引</a>'
                        f'<h1>{html.escape(source["file"])}</h1><p>{html.escape(source["path"])}</p>'
                        f'<p>{source_label} · SHA-256：{digest}</p>'
                        + (f'<p>实现地址：{html.escape(source["implementation"])} · '
                           f'<a href="{html.escape(source["url"], quote=True)}" target="_blank" rel="noopener">链上源码来源</a></p>' if supplemental else '') +
                        f'<a class="back" href="{key}.sol" download>下载 Solidity 文件</a><pre>' +
                        ''.join(f'<span class="source-row" id="L{i}"><a href="#L{i}">{i}</a>{html.escape(line)}</span>' for i, line in enumerate(lines, 1)) + '</pre></main>')
                (DIST / source['localUrl']).write_text(document(body, source['file'] + ' · 源码', '../', source=True))
            catalog_sources[key] = {'file': source['path'], 'sha256': digest, 'copied_source': f'sources/{key}.sol', 'lines': len(lines)}
            if supplemental:
                catalog_sources[key].update({k: source[k] for k in ('provenance', 'implementation', 'verificationUrl', 'provenancePath')})
    compiled_catalog.append(entry)
compiled_reports = []
report_manifest = []
catalog_by_key = {entry['key']: entry for entry in compiled_catalog}
for authored_report in prepared['reports']:
    is_reviewed = authored_report['reportState'] == 'reviewed'
    report = copy.deepcopy(case_by_id[authored_report['caseId']] if is_reviewed else authored_report)
    report['reportState'] = authored_report['reportState']
    report['displayProject'] = report.get('displayProject', report['project'])
    report['displayRef'] = report.get('displayRef', report['ref'])
    report['url'] = f'reports/{report["id"]}.html'
    report['markdownUrl'] = f'reports/{report["id"]}.md'
    if not is_reviewed:
        report['sources'] = [{**source, 'kind': 'primary'} for source in report['detail']['primarySources']]
    root = REPO / 'datasets' / report['audit']
    assert all(report['detail'].get(field) for field in ('background', 'roles', 'description', 'steps', 'fix', 'primarySources'))
    for s in report['snippets'] if not is_reviewed else []:
        supplemental = s.get('origin') == 'site'
        src = SITE / s['path'] if supplemental else root / 'source_code' / s['file']
        assert src.resolve().is_relative_to((SITE / 'content/supplemental-source').resolve()) if supplemental else src.resolve().is_relative_to(root.resolve())
        lines = src.read_text().splitlines()
        start, end = s['start'], s.pop('end')
        assert 1 <= start <= end <= len(lines)
        for note in s['notes']:
            assert start <= note['from'] <= note.get('to', note['from']) <= end
            assert note['contains'] in '\n'.join(lines[note['from'] - 1:note.get('to', note['from'])])
        s['lines'] = lines[start - 1:end]
        key = hashlib.sha256(str(src.relative_to(REPO)).encode()).hexdigest()[:16]
        s['source'] = f'sources/{key}.html'
        report_excerpt = s.get('provenance') == 'report-excerpt'
        verified_contract = s.get('provenance') == 'verified-contract'
        reconstructed = s.get('provenance') == 'reconstructed'
        s['provenanceLabel'] = '链上验证源码 · 固定实现' if verified_contract else ('原始漏洞报告代码摘录 · 非完整合约' if report_excerpt else ((s.get('provenanceLabel') or '用户提供反编译整理 · 已确认地址与历史代码') if reconstructed else ('审计仓库原始源码 · 固定版本' if supplemental else '数据集源码副本 · 原始行号')))
        if s.get('provenance') == 'public-reproduction':
            s['provenanceLabel'] = '公开攻击复现源码 · 原始 PoC'
        if not (DIST / s['source']).exists():
            content = src.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            (DIST / 'sources' / (key + '.sol')).write_bytes(content)
            source_body = (f'<main class="source-view"><a class="back" href="../reports/{report["id"]}.html">← 返回分析报告</a>'
                           f'<h1>{html.escape(s["file"])}</h1><p>{html.escape(str(src.relative_to(REPO)))}</p>'
                           f'<p>{s["provenanceLabel"]} · SHA-256：{digest}</p>'
                           f'<a class="back" href="{key}.sol" download>下载 Solidity 文件</a><pre>' +
                           ''.join(f'<span class="source-row" id="L{i}"><a href="#L{i}">{i}</a>{html.escape(line)}</span>' for i, line in enumerate(lines, 1)) + '</pre></main>')
            (DIST / s['source']).write_text(document(source_body, s['file'] + ' · 源码', '../', source=True))
        assert (DIST / s['source']).exists()
        if not any(source['url'].split('#')[0] == s['source'] for source in report['sources']):
            report['sources'].append({'label': s['file'], 'url': s['source'] + f'#L{start}', 'local': True, 'kind': 'code', 'detail': s['provenanceLabel']})
        report_manifest.append({'report': report['id'], 'file': str(src.relative_to(REPO)), 'start': start, 'end': end, 'sha256': hashlib.sha256(src.read_bytes()).hexdigest(), 'copied_source': f'sources/{key}.sol', 'provenance': 'public-reproduction' if s.get('provenance') == 'public-reproduction' else 'verified-contract' if verified_contract else ('report-excerpt' if report_excerpt else ('reconstructed' if reconstructed else ('audit-repository' if supplemental else 'dataset')))})
    if not is_reviewed:
        entry = catalog_by_key[report['candidateKeys'][0]]
        report['sources'].append({'label': '项目历史标注（模型生成）', 'url': entry['annotationUrl'], 'local': True, 'kind': 'model', 'detail': '历史辅助材料 · 原报告与源码优先'})
    (DIST / report['url']).write_text(document(shell('../'), report['displayProject'] + ' ' + report['displayRef'] + ' · 复核报告', '../', 'case' if is_reviewed else 'prepared', report['id']))
    source_review = report.get('recordType') == 'source-review'
    if is_reviewed:
        decision = report['classification']
        if decision['status'] == 'classified':
            status = '已复核，归类为 ' + '、'.join(patterns[pid]['name'] for pid in decision['patternIds']) + '。'
        else:
            status = {'excluded': '已复核，已剔除出访问控制 GroundTruth。', 'difficult': '已复核，归入疑难问题。', 'unclassified': '已复核，待归类。'}[decision['status']]
        if source_review:
            status += '独立源码复核记录。'
    else:
        status = '独立源码复核记录，保留待复核状态，不据此确认原报告危害。' if source_review else '报告已准备，等待用户复核与分类。'
    md = [f'# {report["displayProject"]} {report["displayRef"]}：{report["title"]}', '', '状态：' + status, '', '## 1. 背景：正常规则与角色关系', '']
    if report.get('verifiedContract'):
        verified = report['verifiedContract']
        md += [f'核验合约：[{verified["address"]}]({verified["url"]})；函数：`{report.get("functionDisplay", "")}`。', '',
               f'原数据集地址 `{verified["originalAddress"]}` 已确认错配，仅保留用于追溯。', '']
    if is_reviewed:
        md += [report['classification']['summary'], '']
        summaries = report['classification'].get('patternSummaries', {})
        if summaries:
            md += [f'- **{patterns[pid]["name"]}**：{summaries[pid]}'
                   for pid in report['classification']['patternIds'] if pid in summaries] + ['']
        if report['classification']['status'] == 'excluded' and report['classification'].get('reason'):
            md += ['复核依据：' + report['classification']['reason'], '']
    for paragraph in report['detail']['background']:
        md += [paragraph, '']
    for role in report['detail']['roles']:
        md.append(f'- **{role["actor"]}**：{role["role"]}')
    md += ['', '## 2. ' + ('源码核对：执行路径与回滚行为' if source_review else '漏洞描述：触发过程与关键代码'), '']
    comparison = report['detail'].get('operationComparison')
    if comparison:
        def table_cell(value):
            return str(value).replace('|', '\\|').replace('\n', ' ')

        md += ['### ' + comparison['title'], '', comparison['context'], '',
               '| ' + ' | '.join(map(table_cell, comparison['columns'])) + ' |',
               '| ' + ' | '.join('---' for _ in comparison['columns']) + ' |']
        for row in comparison['rows']:
            evidence = []
            for ref in row['evidence']:
                snippet = report['snippets'][ref['snippet']]
                source_url = prepared['publicationOrigin'] + '/' + snippet['source'].removesuffix('.html') + f'#L{ref["line"]}'
                evidence.append(f'[{table_cell(ref["label"])}]({source_url})')
            md.append('| ' + ' | '.join([*map(table_cell, row['values']), ' · '.join(evidence)]) + ' |')
        md.append('')
    for paragraph in report['detail']['description']:
        md += [paragraph, '']
    md += [f'{i}. {step}' for i, step in enumerate(report['detail']['steps'], 1)] + ['']
    for s in report['snippets']:
        source_url = prepared['publicationOrigin'] + '/' + s['source'].removesuffix('.html') + f'#L{s["start"]}'
        md += [f'**{s["contract"]} · [{s["file"]}:L{s["start"]}–L{s["start"]+len(s["lines"])-1}]({source_url})**', '', '```solidity', *s['lines'], '```', '']
        for n in s['notes']:
            md.append(f'- **L{n["from"]}' + (f'–L{n["to"]}' if n.get('to') else '') + f' · {n["title"]}**：{n["text"]}')
        md.append('')
    md += ['## 3. ' + ('防御性修复与验证建议' if source_review else '修复方案'), '']
    for paragraph in report['detail']['fix']:
        md += [paragraph, '']
    if report['detail'].get('fixCode'):
        md += ['修复思路示例（非原始漏洞代码）：', '', '```solidity', report['detail']['fixCode'], '```', '']
    md += ['---', '', '**原始来源**', '']
    md += [f'- [{source["label"]}]({source["url"]})：{source.get("detail", "")}' for source in report['detail']['primarySources']]
    md += ['', '**对应候选标识**', '', *[f'- `{key}`' for key in report['candidateKeys']], '']
    (DIST / report['markdownUrl']).write_text('\n'.join(md))
    compiled_reports.append(report)
(SITE / 'content/prepared-source-manifest.json').write_text(json.dumps(report_manifest, ensure_ascii=False, indent=2) + '\n')
queue = [entry for entry in compiled_catalog if entry['reviewStatus'] == 'pending']
(DIST / 'data/catalog.json').write_text(json.dumps({'version': catalog['version'], 'classificationSchemaVersion': 2, 'updatedAt': catalog['updatedAt'], 'entries': compiled_catalog}, ensure_ascii=False, indent=2) + '\n')
(DIST / 'data/review-queue.json').write_text(json.dumps({'classificationSchemaVersion': 2, 'updatedAt': catalog['updatedAt'], 'count': len(queue), 'entries': queue}, ensure_ascii=False, indent=2) + '\n')
(SITE / 'content/catalog-source-manifest.json').write_text(json.dumps(list(catalog_sources.values()), ensure_ascii=False, indent=2) + '\n')
for pattern in taxonomy['patterns']:
    (DIST / 'patterns' / (pattern['id'] + '.html')).write_text(document(shell('../'), pattern['name'], '../', 'pattern', pattern['id']))
    for alias in pattern.get('aliases', []):
        (DIST / 'patterns' / (alias + '.html')).write_text(document(shell('../'), pattern['name'], '../', 'pattern', pattern['id']))
retired_ids = set()
active_routes = set(patterns) | {alias for p in taxonomy['patterns'] for alias in p.get('aliases', [])}
for retired in taxonomy.get('retiredPatterns', []):
    assert retired['id'] not in active_routes | retired_ids
    retired_ids.add(retired['id'])
    replacements = retired['replacementPatternIds']
    assert replacements and set(replacements) <= set(patterns)
    links = ''.join(
        f'<li><a href="{pid}.html">{html.escape(patterns[pid]["name"])} · {html.escape(patterns[pid]["label"])}</a></li>'
        for pid in replacements
    )
    body = ('<main class="source-view"><a class="back" href="../index.html">← 返回 Pattern 列表</a>'
            f'<h1>{html.escape(retired["name"])}（已取消）</h1>'
            f'<p>{html.escape(retired["reason"])}</p><h2>相关分类</h2><ul>{links}</ul></main>')
    (DIST / 'patterns' / (retired['id'] + '.html')).write_text(
        document(body, retired['name'] + ' · 已取消', '../', 'retired-pattern', retired['id'], source=True)
    )
(DIST / 'index.html').write_text(document(shell('./'), '漏洞模式与对应案例'))
(DIST / 'entries.html').write_text(document(shell('./'), '漏洞条目', page='entries'))
(DIST / 'catalog.html').write_text(document(shell('./'), '全量候选索引', page='catalog'))
(DIST / 'pending.html').write_text(document(shell('./'), '待复核清单', page='pending'))
(DIST / 'reports.html').write_text(document(shell('./'), '复核报告', page='reports'))
for asset in ('app.js', 'database.js', 'workbench.js', 'style.css'):
    shutil.copyfile(SITE / 'web' / asset, DIST / 'assets' / asset)
data = {'cases': compiled, 'catalog': compiled_catalog, 'reports': compiled_reports, 'preparedReports': [report for report in compiled_reports if report['reportState'] == 'prepared'], 'reportBatches': prepared['batches'], 'patterns': taxonomy['patterns'], 'updatedAt': catalog['updatedAt'], 'classificationVersion': taxonomy['version'], 'classificationSchemaVersion': 2}
data['entries'] = build_entry_index(compiled, compiled_catalog, compiled_reports, generation['heldCandidates'], prepared['batches'])
(DIST / 'data/entries.json').write_text(json.dumps({'version': 2, 'updatedAt': catalog['updatedAt'], 'entries': data['entries']}, ensure_ascii=False, indent=2) + '\n')
(DIST / 'assets/data.js').write_text('window.ATLAS = ' + json.dumps(data, ensure_ascii=False, indent=2) + ';\n')
(SITE / 'content/source-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
write_progress(SITE, DIST, data)
print(f'Built {len(compiled_reports)} reports ({len(data["preparedReports"])} pending); {len(compiled_catalog)} catalog entries, {len(queue)} pending entries, {len(compiled)} reviewed cases, {len(patterns)} patterns.')

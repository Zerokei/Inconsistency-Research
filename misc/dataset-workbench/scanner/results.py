"""Read the selected frozen evaluation and render its web and Markdown tables."""
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import shutil
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TOOL_HEADERS = ('工具', 'TP', '独立 FP', 'FN', 'Precision', 'Recall')
DETECTOR_HEADERS = ('Detector', '目标数', '目标 TP', '补录 TP', '其他 GT 命中', 'FP', '目标 FN', '家族 Precision', '目标 Recall')
TOOL_NOTE = 'TP 和 FN 按独立根因计数，FP 按纳入案例中已裁决的误报去重。Scanner 整体合并各 Detector 的重复命中和误报。'
DETECTOR_NOTE = '家族 Precision 的分子为目标 TP 加补录 TP，目标 Recall 的分母为该 Detector 的目标数。其他 GT 命中单列。'
BEAN_NOTE = 'Bean V-1 已计入 E1。该案补测覆盖 E1 目标入口和 E3 静态筛选，其余在用 Detector 未逐项运行。'


def load_results(root=ROOT, *, evaluation=None):
    config = json.loads((root / 'misc/dataset-workbench/coverage-versions.json').read_bytes())
    selection = config[evaluation or ('site_evaluation' if 'site_evaluation' in config else 'paper_evaluation')]

    def verified(pin, key):
        data = (root / pin[key]).read_bytes()
        if sha256(data).hexdigest() != pin[key + '_sha256']:
            raise ValueError(f'{key} 与冻结的 SHA-256 不一致')
        return json.loads(data)

    cohort_selection = (json.loads((root / selection['cohort_selection']).read_bytes())
                        if 'cohort_selection' in selection else selection)
    cohort, scores = verified(cohort_selection, 'cohort'), verified(selection, 'results')
    included, rows = cohort['included'], scores['roots']
    findings = [alias for r in included.values() for alias in r['findings']]
    counts = cohort['counts']
    if (scores['registry_version'] != cohort['registry_version'] or scores['cohort'] != cohort_selection['cohort']
            or included.keys() != rows.keys() or len(rows) != scores['count'] or len(rows) != counts['included_roots']
            or len(findings) != len(set(findings)) or len(findings) != counts['included_findings']
            or len({f.rsplit('/', 1)[0] for f in findings}) != counts['included_cases']):
        raise ValueError('成绩与清单的版本、根因身份或样本数不一致')
    return cohort, scores, config


def ratio(value):
    if value is None:
        return '—'
    n, d = value
    return f'{n/d:.2%} ({n}/{d})'


def tables(scores):
    tools, detectors = {}, {}
    for key, tool in scores['tools'].items():
        if key == 'trace-luna':
            continue
        title = 'TRACE · GPT-6 Luna' if key == 'trace-luna-json' else tool['title']
        tools[key] = (title, tool['tp'], tool['fp'], tool['fn'], ratio(tool['precision']), ratio(tool['recall']))
    for key, detector in scores['detectors'].items():
        detectors[key] = (detector['title'], detector['targets'], detector['target_tp'], detector['discovery_tp'],
                          detector['other_tp'], detector['fp'], detector['fn'], ratio(detector['precision']), ratio(detector['recall']))
    tool_headers, detector_headers, tool_note = TOOL_HEADERS, DETECTOR_HEADERS, TOOL_NOTE
    if project := scores.get('project_evaluation'):
        tool_headers = (*TOOL_HEADERS[:3], '未确认 GT', *TOOL_HEADERS[4:])
        detector_headers = (*DETECTOR_HEADERS[:6], '目标未确认', *DETECTOR_HEADERS[7:])
        tool_note = (f'Scanner {project["scanner"]} 按 {project["projects"]} 个完整项目审计场景离线复算。'
                     f'{project["pending"]} 个待核主张单列，已裁 Precision 为 TP 除以 TP 与独立 FP 之和。'
                     'ACTaint 和 TRACE 沿用同一 GT 清单上的历史成绩，各工具的实际扫描范围有差别。')
    return [('tools', '工具对比', tool_headers, tools, tool_note),
            ('detectors', 'Scanner 各 Detector 表现', detector_headers, detectors, DETECTOR_NOTE)]


def scope(cohort):
    count = cohort['counts']
    revision = f' · 清单修订 {cohort["cohort_revision"]}' if "cohort_revision" in cohort else ""
    return (f'registry_version {cohort["registry_version"]}{revision} · {count["included_cases"]} 个案例 · '
            f'{count["included_findings"]} 条 finding · {count["included_roots"]} 个独立根因')


def markdown(cohort, scores, config):
    lines = ['# 操作级越权检测结果', '', scope(cohort), '']
    for section, title, headers, rows, note in tables(scores):
        if section == 'detectors' and 'authorization_graph_summary' in config:
            lines.extend(['## 研发版统一授权图', '', config['authorization_graph_summary'], ''])
        lines.extend([f'## {title}', '', '| ' + ' | '.join(headers) + ' |', '|---' + '|---:' * (len(headers) - 1) + '|'])
        lines.extend('| ' + ' | '.join(map(str, row)) + ' |' for row in rows.values())
        lines.extend(['', note, ''])
    selection = config.get('site_evaluation', config['paper_evaluation'])
    experiment = Path(selection['results']).parent.relative_to('experiments')
    if 'project_evaluation' not in scores:
        lines += [BEAN_NOTE, '']
    lines += [f'[样本清单](../{scores["cohort"]}) · [逐根因成绩]({experiment}/results.json) · '
              f'[冻结证据与统计口径]({experiment}/REPORT.md)', '',
              f'从仓库根目录运行 `uv run --offline python experiments/{experiment}/rescore.py` 可离线复算。', '']
    return '\n'.join(lines)


def root_groups(kind, key, scores):
    rows = scores['roots']
    if kind == 'tools':
        groups = {'tp': [], 'fn': []}
        for root, row in rows.items():
            groups['tp' if key in row['hit_by'] else 'fn'].append(root)
        labels = {'tp': '命中', 'fn': '未确认' if key == 'scanner' and 'project_evaluation' in scores else '漏报'}
        expected = scores['tools'][key]
    else:
        groups = {'target_tp': [], 'discovery_tp': [], 'other_tp': [], 'fn': []}
        labels = {'target_tp': '目标命中', 'discovery_tp': '补录命中', 'other_tp': '其他 GT 命中',
                  'fn': '目标未确认' if 'project_evaluation' in scores else '目标漏报'}
        expected = scores['detectors'][key]
        for root, row in rows.items():
            status = row['detector_hits'].get(key)
            if status:
                groups[status + '_tp'].append(root)
            if key in row['detector_targets'] and status != 'target':
                groups['fn'].append(root)
    for field, roots in groups.items():
        if len(roots) != expected[field]:
            raise ValueError(f'{key} 的 {field} 明细与总数不一致')
        if roots:
            yield field, labels[field], roots


def root_item(root, included, case_base):
    row = included[root]
    aliases = []
    for stable_id in row['findings']:
        case, finding = stable_id.rsplit('/', 1)
        label = stable_id if len(row['findings']) > 1 else finding
        aliases.append(f'<a data-case="{escape(case)}" title="{escape(stable_id)}" '
                       f'href="{case_base}{quote(case, safe="")}.html">{escape(label)}</a>')
    title = ('#' + root + ' · ' if root.isdecimal() else '') + row['project']
    return f'<li data-root="{escape(root)}"><strong>{escape(title)}</strong><span>{" · ".join(aliases)}</span></li>'


def render_table(section, cohort, scores, case_base):
    kind, title, headers, rows, note = section
    header = ''.join(f'<th scope="col">{escape(col)}</th>' for col in headers)
    body = []
    for key, (name, *cells) in rows.items():
        anchor = ('tool-' if kind == 'tools' else 'detector-') + key
        detail = []
        if kind == 'detectors':
            detail.append(f'<p>选定版本 {escape(scores["detectors"][key]["version"])}</p>')
        if key in ('debit', 'scanner') and 'project_evaluation' not in scores:
            detail.append(f'<p>{BEAN_NOTE}</p>')
        for index, (field, label, roots) in enumerate(root_groups(kind, key, scores)):
            def sort_key(value):
                return (0, int(value)) if value.isdecimal() else (1, cohort['included'][value]['project'].casefold(), value)
            items = ''.join(root_item(r, cohort['included'], case_base) for r in sorted(roots, key=sort_key))
            detail.append(f'<details data-field="{field}"{" open" if index == 0 else ""}><summary>{label}（{len(roots)}）</summary>'
                          f'<ul tabindex="0" aria-label="{escape(name)} {label}">{items}</ul></details>')
        body.append(f'<tr class="score" id="{anchor}"><th scope="row"><button type="button" aria-expanded="false" '
                    f'aria-controls="detail-{anchor}">{escape(name)}</button></th>'
                    + ''.join(f'<td>{escape(str(cell))}</td>' for cell in cells) + '</tr>'
                    + f'<tr hidden id="detail-{anchor}"><td colspan="{len(headers)}"><div class="details">{"".join(detail)}</div></td></tr>')
    return (f'<section id="{kind}"><h2 id="title-{kind}">{title}</h2><div class="scroll" tabindex="0" role="region" '
            f'aria-labelledby="title-{kind}"><table aria-labelledby="title-{kind}"><thead><tr>{header}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div><p class="note">{note}</p></section>')


def write_page(out, cohort, scores, config, *, workbench=False):
    assets = out / 'assets'
    assets.mkdir(parents=True, exist_ok=True)
    for filename in ('results.css', 'results.js'):
        shutil.copyfile(HERE / filename, assets / filename)
    brand = '权限的边界' if workbench else 'Scanner'
    case_base = 'cases/' if workbench else 'https://access-control-fieldnotes.chritch.chatgpt.site/cases/'
    nav = '' if workbench else '<a href="presentation.html">研究汇报</a>'
    sections = ''.join(render_table(s, cohort, scores, case_base) for s in tables(scores))
    groups = {alias: group['members'][0] for group in config['groups'] for alias in [group['key'], *group.get('aliases', [])]}
    html = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>操作级越权检测结果 · Scanner</title><link rel="stylesheet" href="assets/results.css"><script defer src="assets/results.js"></script></head>
<body data-groups="{escape(json.dumps(groups))}"><header><div><a class="brand" href="index.html">{brand}</a>{nav}</div></header>
<main><h1>操作级越权检测结果</h1><p class="scope">{scope(cohort)}</p><p id="route-note" hidden></p>{sections}</main></body></html>\n'''
    (out / 'coverage.html').write_text(html, encoding='utf-8')
    if not workbench:
        (out / 'index.html').write_text(html, encoding='utf-8')

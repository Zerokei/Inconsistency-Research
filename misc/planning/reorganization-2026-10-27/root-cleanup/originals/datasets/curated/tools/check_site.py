"""Check classification, routes, annotations, and copied source integrity."""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import hashlib
import json
from site_stats import progress
from repository_paths import find_repository_root

SITE = Path(__file__).resolve().parents[1]
REPO = find_repository_root(__file__)
DIST = SITE / 'dist'
data = json.loads((DIST / 'assets/data.js').read_text().removeprefix('window.ATLAS = ').removesuffix(';\n'))
assert data['classificationSchemaVersion'] == 2
cases, patterns = data['cases'], data['patterns']
catalog = data['catalog']
prepared_reports = data['preparedReports']
reports = data['reports']
expected_progress = progress(data)
assert json.loads((DIST / 'data/progress.json').read_text()) == expected_progress
assert json.loads((SITE / 'content/progress.json').read_text()) == expected_progress
authored = json.loads((SITE / 'content/classification.json').read_text())
authored_cases = json.loads((SITE / 'content/cases.json').read_text())
reviewed_count = sum(entry['reviewStatus'] == 'reviewed' for entry in catalog)
pending_count = len(catalog) - reviewed_count
registry = json.loads((SITE / 'content/catalog.json').read_text())['entries']
assert len(catalog) == len(registry) == 159
assert len({entry['id'] for entry in catalog}) == len({entry['key'] for entry in catalog}) == 159
assert Counter(entry['dataset'] for entry in catalog) == {'Code4rena': 82, 'DeFiHackLabsCVEs': 77}
# A completed queue has no 'pending' key; Counter treats its missing count as zero.
assert Counter(entry['reviewStatus'] for entry in catalog) == Counter({'pending': pending_count, 'reviewed': reviewed_count})
assert Counter(entry['dataset'] for entry in catalog if entry['reviewStatus'] == 'pending') == Counter(entry['dataset'] for entry in registry if entry['reviewStatus'] == 'pending')
assert len({entry['audit'] for entry in catalog}) == 130
assert {entry['audit'] for entry in catalog if entry['reviewStatus'] == 'pending'} == {entry['audit'] for entry in registry if entry['reviewStatus'] == 'pending'}
assert len(cases) == len(authored_cases) and len({c['id'] for c in cases}) == len(cases)
assert {c['id'] for c in cases} == set(authored['decisions'])
assert len(patterns) == len(authored['patterns']) and len({p['id'] for p in patterns}) == len(patterns)
assert {c['audit'] for c in cases} == {c['audit'] for c in authored_cases}
assert {c['sourceType'] for c in cases} == {entry['sourceType'] for entry in catalog if entry['reviewStatus'] == 'reviewed'}
pattern_ids = {p['id'] for p in patterns}
for case in cases:
    decision = case['classification']
    assert 'patternId' not in decision and isinstance(decision['patternIds'], list)
    assert len(decision['patternIds']) == len(set(decision['patternIds']))
    assert set(decision['patternIds']) <= pattern_ids
    assert bool(decision['patternIds']) == (decision['status'] == 'classified')
    summaries = decision.get('patternSummaries', {})
    assert isinstance(summaries, dict) and set(summaries) <= set(decision['patternIds'])
    assert all(isinstance(value, str) and value.strip() for value in summaries.values())

class HTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()
        self.attrs = {}
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if 'id' in d:
            assert d['id'] not in self.ids, ('duplicate ID', d['id'])
            self.ids.add(d['id'])
        if tag == 'body':
            self.attrs = d
        for key in ('href', 'src'):
            if d.get(key):
                self.links.append(d[key])

parsed = {}
for path in DIST.rglob('*.html'):
    parser = HTML()
    parser.feed(path.read_text())
    parsed[path.resolve()] = parser
checks = 0
for path, parser in parsed.items():
    for link in parser.links:
        url = urlsplit(link)
        if url.scheme or url.netloc:
            assert url.scheme not in ('javascript', 'file'), (path, link)
            continue
        dest = (path.parent / unquote(url.path)).resolve() if url.path else path
        assert dest.is_relative_to(DIST.resolve()) and dest.exists(), (path, link)
        if url.fragment:
            assert url.fragment in parsed[dest].ids, (path, link)
        checks += 1
assert parsed[(DIST / 'index.html').resolve()].attrs['data-page'] == 'index'
assert parsed[(DIST / 'catalog.html').resolve()].attrs['data-page'] == 'catalog'
assert parsed[(DIST / 'pending.html').resolve()].attrs['data-page'] == 'pending'
assert parsed[(DIST / 'reports.html').resolve()].attrs['data-page'] == 'reports'
assert parsed[(DIST / 'entries.html').resolve()].attrs['data-page'] == 'entries'
entry_rows = data['entries']
row_keys = [key for row in entry_rows for key in row['candidateKeys']]
assert len(row_keys) == len(set(row_keys)) == len(catalog)
assert set(row_keys) == {entry['key'] for entry in catalog}
assert len({row['id'] for row in entry_rows}) == len(entry_rows)
assert json.loads((DIST / 'data/entries.json').read_text())['entries'] == entry_rows
assert json.loads((DIST / 'data/entries.json').read_text())['version'] == 2
for row in entry_rows:
    assert (DIST / row['url']).exists()
    assert row['reportStatus'] in ('complete', 'review')
    assert row['classificationStatus'] in ('classified', 'unclassified', 'difficult', 'excluded')
    assert row['hasReport'] == (row['reportStatus'] == 'complete')
    if row['reportStatus'] == 'review':
        assert row['reportReason'] and row['classificationStatus'] == 'unclassified'
    if row['classificationStatus'] == 'classified':
        assert row['patternIds'] and set(row['patternIds']) <= pattern_ids
    else:
        assert row['patternIds'] == []
    assert 'patternId' not in row
prepared_by_id = {report['id']: report for report in prepared_reports}
assert len(prepared_by_id) == len(prepared_reports)
covered_keys = [key for report in prepared_reports for key in report['candidateKeys']]
assert len(set(covered_keys)) == len(covered_keys)
for entry in catalog:
    target = (DIST / entry['url']).resolve()
    assert target.exists()
    assert entry['sourceFiles'] and entry['originalSources']
    assert all(urlsplit(source['url']).scheme in ('http', 'https') for source in entry['originalSources'])
    for source in entry['sourceFiles']:
        assert (DIST / source['localUrl']).exists()
        if source.get('origin') == 'site':
            src = REPO / source['path']
            assert src.resolve().is_relative_to((SITE / 'content/supplemental-source').resolve())
            assert source['provenance'] == 'verified-contract'
            assert urlsplit(source['url']).scheme == 'https'
            assert urlsplit(source['verificationUrl']).scheme == 'https'
            provenance_path = REPO / source['provenancePath']
            assert provenance_path.resolve().is_relative_to((SITE / 'content/supplemental-source').resolve())
            provenance = json.loads(provenance_path.read_text())
            assert provenance['implementation'] == source['implementation']
            registered_source = next(s for s in provenance['sourceFiles'] if s['originalPath'] == source['originalPath'])
            assert hashlib.sha256(src.read_bytes()).hexdigest() == registered_source['sha256']
            assert '链上验证源码 · 固定实现' in (DIST / source['localUrl']).read_text()
    assert (DIST / entry['annotationUrl']).exists()
    if entry['reviewStatus'] == 'pending':
        assert parsed[target].attrs['data-page'] == 'candidate'
        assert parsed[target].attrs['data-current'] == entry['id']
        assert entry['classificationStatus'] == 'unclassified' and entry['patternIds'] == []
        assert not entry['existingCaseId'] and 'detail' not in entry and 'title' not in entry
        if entry['reportId']:
            assert entry['key'] in prepared_by_id[entry['reportId']]['candidateKeys']
            assert entry['reportTitle'] == prepared_by_id[entry['reportId']]['title']
            assert entry['ref'] == prepared_by_id[entry['reportId']]['ref']
            assert entry['severity'] == prepared_by_id[entry['reportId']]['severity']
    else:
        assert parsed[target].attrs['data-page'] == 'case'
        case = next(c for c in cases if c['id'] == entry['existingCaseId'])
        assert entry['dataset'] == case['dataset'] and entry['audit'] == case['audit']
        assert entry['sourceType'] == case['sourceType']
        assert entry['ref'] == case['displayRef']
        assert entry['severity'] == case['severity']
        assert entry['classificationStatus'] == case['classification']['status']
        assert entry['patternIds'] == case['classification']['patternIds']
        if case.get('verifiedContract'):
            verified = case['verifiedContract']
            assert entry['verifiedContract'] == verified
            assert [{k: v for k, v in source.items() if k != 'localUrl'} for source in entry['sourceFiles']] == verified['sourceFiles']
            assert entry['datasetSourceFiles'] == next(e for e in registry if e['key'] == entry['key'])['sourceFiles']
            assert all(source['implementation'].lower() == verified['address'].lower() for source in entry['sourceFiles'])
            assert entry['metadataFunction'] == next(e for e in registry if e['key'] == entry['key'])['function']
            assert entry['function'] == case['functionDisplay']
            assert verified['originalAddress'].lower() in entry['key'].lower()
reviewed_keys = {c['id']: {entry['key'] for entry in catalog if entry['existingCaseId'] == c['id'] and entry['reviewStatus'] == 'reviewed'} for c in cases}
assert all(reviewed_keys.values())
assert {entry['existingCaseId'] for entry in catalog if entry['reviewStatus'] == 'reviewed'} == {c['id'] for c in cases}
for c in cases:
    if c.get('candidateKeys'):
        assert reviewed_keys[c['id']] == set(c['candidateKeys'])
queue = json.loads((DIST / 'data/review-queue.json').read_text())
assert queue['count'] == len(queue['entries']) == pending_count
assert queue['entries'] == [entry for entry in catalog if entry['reviewStatus'] == 'pending']
assert json.loads((DIST / 'data/catalog.json').read_text())['entries'] == catalog
assert {entry['key'] for entry in catalog if entry['reportId']} == set(covered_keys)
generation_path = SITE / 'content/report-generation.json'
if generation_path.exists():
    generation = json.loads(generation_path.read_text())
    held_keys = {item['key'] for item in generation['heldCandidates']}
    assert len(held_keys) == len(generation['heldCandidates'])
    assert not held_keys.intersection(covered_keys)
    assert held_keys <= {entry['key'] for entry in catalog if entry['reviewStatus'] == 'pending'}
    new_reports = [report for report in reports if report['id'] in generation['completedReportIds']]
    assert len(new_reports) == len(generation['completedReportIds'])
    completed_keys = {key for report in new_reports for key in report['candidateKeys']}
    assert set(generation['requestedCandidateKeys']) == completed_keys | held_keys
    assert not completed_keys.intersection(held_keys)
    for entry in catalog:
        expected = 'reviewed' if entry['reviewStatus'] == 'reviewed' else 'prepared' if entry['reportId'] else 'held' if entry['key'] in held_keys else 'missing'
        assert entry['reportPreparation'] == expected
assert prepared_reports == [report for report in reports if report['reportState'] == 'prepared']
assert len({report['id'] for report in reports}) == len(reports)
report_ids = {report['id'] for report in reports}
assert len({batch['id'] for batch in data['reportBatches']}) == len(data['reportBatches'])
assert set().union(*(set(batch['reportIds']) for batch in data['reportBatches'])) == report_ids
for batch in data['reportBatches']:
    assert len(batch['reportIds']) == len(set(batch['reportIds']))
    assert set(batch['reportIds']) <= report_ids
for report in reports:
    reviewed = report['reportState'] == 'reviewed'
    assert report['reportState'] in ('prepared', 'reviewed')
    assert report.get('recordType', 'vulnerability') in ('vulnerability', 'source-review')
    if report.get('recordType') == 'source-review':
        if reviewed:
            assert report['classification']['status'] == 'excluded'
            assert report['detail']['confirmation']['basis'] == 'user-decision'
            assert report['detail']['confirmation']['classification'] == 'excluded'
        else:
            assert report['detail']['confirmation']['record'] == '独立生成源码复核记录，不作为已成立漏洞分析。'
    if reviewed:
        assert report['candidateKeys'] == next(c['candidateKeys'] for c in cases if c['id'] == report['id'])
        assert report['classification'] == authored['decisions'][report['id']]
        assert set(report['candidateKeys']) == reviewed_keys[report['id']]
        for key in report['candidateKeys']:
            entry = next(entry for entry in catalog if entry['key'] == key)
            alias = (DIST / 'candidates' / (entry['id'] + '.html')).resolve()
            assert parsed[alias].attrs['data-page'] == 'case'
            assert parsed[alias].attrs['data-current'] == report['id']
    else:
        assert 'classification' not in report
    assert all(report['detail'].get(field) for field in ('background', 'roles', 'description', 'steps', 'fix', 'primarySources'))
    assert not any(word in json.dumps(report['detail'], ensure_ascii=False) for word in ('待核实', '待核对', '相互矛盾'))
    target = (DIST / report['url']).resolve()
    assert parsed[target].attrs['data-page'] == ('case' if reviewed else 'prepared')
    assert parsed[target].attrs['data-current'] == report['id']
    markdown = (DIST / report['markdownUrl']).read_text()
    assert markdown.count('\n## ') == 3
    if report.get('recordType') == 'source-review':
        assert '独立源码复核记录' in markdown
        assert '源码核对：执行路径与回滚行为' in markdown
    if reviewed:
        assert '等待用户复核' not in markdown
        assert report['classification']['summary'] in markdown
        assert all(summary in markdown for summary in report['classification'].get('patternSummaries', {}).values())
        if report['classification']['status'] == 'classified':
            assert all(next(p['name'] for p in patterns if p['id'] == pid) in markdown for pid in report['classification']['patternIds'])
        if report['classification']['status'] == 'excluded':
            assert '已剔除出访问控制 GroundTruth' in markdown
            assert report['classification']['reason'] in markdown
    for s in report['snippets']:
        src = SITE / s['path'] if s.get('origin') == 'site' else REPO / 'datasets' / report['audit'] / 'source_code' / s['file']
        assert src.resolve().is_relative_to((SITE / 'content/supplemental-source').resolve()) if s.get('origin') == 'site' else src.resolve().is_relative_to((REPO / 'datasets' / report['audit']).resolve())
        assert s['lines'] == src.read_text().splitlines()[s['start']-1:s['start']-1+len(s['lines'])]
        if s.get('provenance') == 'report-excerpt':
            assert s.get('origin') == 'site' and s.get('sourceUrl', '').startswith('https://')
            assert s['provenanceLabel'] == '原始漏洞报告代码摘录 · 非完整合约'
        for note in s['notes']:
            assert s['start'] <= note['from'] <= note.get('to', note['from']) < s['start'] + len(s['lines'])
    for source in report['sources']:
        if source.get('local'):
            url = urlsplit(source['url'])
            assert (DIST / url.path).exists()
            if url.fragment:
                assert url.fragment in parsed[(DIST / url.path).resolve()].ids
        else:
            assert urlsplit(source['url']).scheme == 'https'
for pattern in patterns:
    page = (DIST / 'patterns' / (pattern['id'] + '.html')).resolve()
    assert parsed[page].attrs['data-page'] == 'pattern'
    assert parsed[page].attrs['data-current'] == pattern['id']
    for alias in pattern.get('aliases', []):
        page = (DIST / 'patterns' / (alias + '.html')).resolve()
        assert parsed[page].attrs['data-page'] == 'pattern'
        assert parsed[page].attrs['data-current'] == pattern['id']
for retired in authored.get('retiredPatterns', []):
    assert retired['id'] not in pattern_ids
    assert set(retired['replacementPatternIds']) <= pattern_ids
    page = (DIST / 'patterns' / (retired['id'] + '.html')).resolve()
    assert parsed[page].attrs['data-page'] == 'retired-pattern'
    assert parsed[page].attrs['data-current'] == retired['id']
    assert all(retired['id'] not in c['classification']['patternIds'] for c in cases)
for c in cases:
    page = (DIST / 'cases' / (c['id'] + '.html')).resolve()
    assert parsed[page].attrs['data-current'] == c['id']
    assert c['classification'] == authored['decisions'][c['id']]
    if c['sourceType'] == 'audit':
        assert c['severity'] in ('H', 'M')
    else:
        assert c['severity'] == '—'
    detail = c['detail']
    assert all(detail.get(field) for field in ('background', 'roles', 'description', 'steps', 'fix', 'primarySources'))
    assert not {'caveat', 'conditions', 'statusLabel', 'expected', 'actual', 'impact'} & c.keys()
    assert all(role['actor'] and role['role'] for role in detail['roles'])
    assert not any(word in json.dumps(detail, ensure_ascii=False) for word in ('待核对', '待确认', '待核实'))
    kinds = [source['kind'] for source in c['sources']]
    assert kinds[0] == 'primary' and kinds[-1] == 'model'
    assert kinds == sorted(kinds, key={'primary': 0, 'code': 1, 'evidence': 2, 'model': 3}.get)
    assert all(urlsplit(source['url']).scheme == 'https' for source in c['sources'] if source['kind'] == 'primary')
    for source in c['sources']:
        if source.get('local'):
            url = urlsplit(source['url'])
            dest = (DIST / url.path).resolve()
            assert dest.exists()
            if url.fragment:
                assert url.fragment in parsed[dest].ids
    for s in c['snippets']:
        src = SITE / s['path'] if s.get('origin') == 'site' else REPO / 'datasets' / c['audit'] / 'source_code' / s['file']
        assert s['lines'] == src.read_text().splitlines()[s['start'] - 1:s['start'] - 1 + len(s['lines'])]
        for note in s['notes']:
            assert s['start'] <= note['from'] <= note.get('to', note['from']) < s['start'] + len(s['lines'])
for item in cases + prepared_reports:
    for snippet in item['snippets']:
        if snippet.get('provenance') == 'public-reproduction':
            assert snippet.get('origin') == 'site' and snippet.get('sourceUrl', '').startswith('https://')
            assert snippet['provenanceLabel'] == '公开攻击复现源码 · 原始 PoC'
        if snippet.get('provenance') == 'verified-contract':
            assert snippet.get('origin') == 'site' and snippet.get('sourceUrl', '').startswith('https://')
            assert snippet['provenanceLabel'] == '链上验证源码 · 固定实现'
    comparison = item['detail'].get('operationComparison')
    if not comparison:
        continue
    assert comparison['title'] and comparison['context'] and comparison['rows']
    for row in comparison['rows']:
        assert len(row['values']) + 1 == len(comparison['columns'])
        assert row['evidence']
        for ref in row['evidence']:
            assert ref['label'] and isinstance(ref['snippet'], int) and 0 <= ref['snippet'] < len(item['snippets'])
            snippet = item['snippets'][ref['snippet']]
            assert isinstance(ref['line'], int) and snippet['start'] <= ref['line'] < snippet['start'] + len(snippet['lines'])
            assert f'L{ref["line"]}' in parsed[(DIST / snippet['source']).resolve()].ids

for entry in json.loads((SITE / 'content/source-manifest.json').read_text()):
    assert hashlib.sha256((DIST / entry['copied_source']).read_bytes()).hexdigest() == entry['sha256']
for entry in json.loads((SITE / 'content/catalog-source-manifest.json').read_text()):
    assert hashlib.sha256((REPO / entry['file']).read_bytes()).hexdigest() == entry['sha256']
    assert hashlib.sha256((DIST / entry['copied_source']).read_bytes()).hexdigest() == entry['sha256']
for entry in json.loads((SITE / 'content/prepared-source-manifest.json').read_text()):
    assert hashlib.sha256((DIST / entry['copied_source']).read_bytes()).hexdigest() == entry['sha256']
land = next(c for c in cases if c['id'] == 'landnft-v1')
assert any(s['file'] == 'Minter.readable.sol' and s['provenance'] == 'reconstructed' for s in land['snippets'])
assert land['detail']['confirmation']['historyMatches'] is True
assert sum('evidence/' in s['url'] for s in land['sources']) == 1
lybra = next(c for c in cases if c['id'] == 'lybra-h3')
assert any(s['file'] == 'GovernanceTimelock.sol' and s['origin'] == 'site' for s in lybra['snippets'])
m11 = next(c for c in cases if c['id'] == 'stader-m11')
assert m11['detail']['confirmation']['interpretation'] == '按裁判认定讲解'
assert all('历史' in ' '.join(c['detail']['description']) and 'selfdestruct' in ' '.join(c['detail']['description']) for c in cases if c['id'] in ('wallet-v1', 'stader-h1'))
print(json.dumps({'catalog_entries': len(catalog), 'pending_pages': pending_count, 'prepared_reports': len(prepared_reports), 'prepared_candidates': len(covered_keys), 'reviewed_candidates': reviewed_count, 'reviewed_pages': len(cases), 'pattern_pages': len(patterns), 'classification': dict(Counter(c['classification']['status'] for c in cases)), 'source_excerpts': sum(len(c['snippets']) for c in cases), 'line_annotations': sum(len(s['notes']) for c in cases for s in c['snippets']), 'local_links_checked': checks, 'source_integrity': 'passed'}, ensure_ascii=False))

"""Compare the canonical flat dataset with the frozen pre-migration bytes."""
from __future__ import annotations

import hashlib
import json
import tarfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
ARCHIVE = ROOT / 'misc/archives/datasets-before-flat-20261029.tar.gz'


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def contains(container, expected):
    if container == expected:
        return True
    if isinstance(container, dict):
        return any(contains(value, expected) for value in container.values())
    if isinstance(container, list):
        return any(contains(value, expected) for value in container)
    return False


class Records(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values = set()
        self.kinds = Counter()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('data-record-type'):
            self.kinds[attrs['data-record-type']] += 1
        if 'data-legacy-json' in attrs:
            self.values.add(canonical(json.loads(attrs['data-legacy-json'])))


def main():
    failures = []
    manifest = json.loads((ROOT / 'datasets/manifest.json').read_text())
    new_cases = {case['case_id']: case for case in manifest['cases']}
    categories = json.loads((ROOT / 'datasets/ac_categories.json').read_text())
    with tarfile.open(ARCHIVE, 'r:gz') as archive:
        def old_json(name):
            return json.loads(archive.extractfile('datasets/curated/content/' + name).read())

        old_cases = old_json('cases.json')
        old_details = old_json('detail-pages.json')
        old_taxonomy = old_json('classification.json')
        old_history = old_json('review-history.json')['entries']
        catalog = old_json('catalog.json')['entries']
        registry = json.loads(archive.extractfile('datasets/curated/registry.v1.json').read())
        raw_rows = {}
        for dataset, name in [('Code4rena', 'code4rena.json'), ('DeFiHackLabsCVEs', 'defi_hack_labs_cves.json')]:
            rows = json.loads(archive.extractfile('datasets/raw/2021-2024/metadata/' + name).read())
            raw_rows[dataset] = {row['No.']: row for row in rows}
        covered_rows = {'Code4rena': set(), 'DeFiHackLabsCVEs': set()}
        verified = Counter()
        old_ids = {case['id'] for case in old_cases}
        for case in old_cases:
            cid = case['id']
            row = new_cases[cid]
            html_path = row.get('description_html', row.get('detail_path'))
            metadata_path = row.get('case_json', row.get('metadata_path'))
            metadata = json.loads((ROOT / metadata_path).read_text())
            parser = Records()
            parser.feed((ROOT / html_path).read_text())
            decision = old_taxonomy['decisions'][cid]
            if row['status'] != decision['status']:
                failures.append(f'{cid}: changed membership')
            if set(row['pattern_ids']) != set(decision['patternIds']):
                failures.append(f'{cid}: changed categories')
            wanted = [('shortDescription', case['shortDescription'])]
            wanted += [(key, value) for key, value in old_details[cid].items()]
            wanted += [(key, decision[key]) for key in ('summary', 'reason') if key in decision]
            wanted += [('snippet', value) for value in case['snippets']]
            wanted += [('snippet_note', note) for snippet in case['snippets'] for note in snippet['notes']]
            wanted += [('review-history', event) for event in old_history if event['caseId'] == cid]
            for field, value in wanted:
                if canonical(value) not in parser.values:
                    failures.append(f'{cid}: HTML lost {field}')
                else:
                    verified[field] += 1
            records = metadata.get('source_records', {})
            rows = records.get('raw_metadata', [])
            if not isinstance(rows, list):
                failures.append(f'{cid}: raw metadata must be an array')
                rows = []
            for original in rows:
                number = original['No.']
                dataset = metadata['dataset']
                if original != raw_rows[dataset].get(number):
                    failures.append(f'{cid}: changed original metadata row {number}')
                covered_rows[dataset].add(number)
            if metadata['dataset'] == 'Code4rena':
                expected_rows = {number for entry in catalog if entry['existingCaseId'] == cid
                                 for number in entry.get('metadataRows', [])}
                if {row['No.'] for row in rows} != expected_rows:
                    failures.append(f'{cid}: original metadata attached to wrong finding')
            for key in ('cveId', 'functionDisplay', 'verifiedContract', 'recordType'):
                if key in case and not contains(records, case[key]):
                    failures.append(f'{cid}: source metadata lost {key}')
            for entry in catalog:
                if entry['existingCaseId'] == cid:
                    if not contains(records, entry):
                        failures.append(f'{cid}: lost catalog candidate {entry["key"]}')
                    else:
                        verified['catalog_candidate'] += 1
            for field in ('status', 'categories', 'patternIds', 'finding_ref', 'buggy_path', 'fixed_path'):
                if field in metadata:
                    failures.append(f'{cid}: redundant case.json {field}')
            if contains(records, old_details[cid].get('confirmation', {'unmatchable': True})):
                failures.append(f'{cid}: review conclusion leaked into case.json')
        for case in registry['cases']:
            new_sources = new_cases[case['case_id']]['source_files']
            if [s['sha256'] for s in case['source_files']] != [s['sha256'] for s in new_sources]:
                failures.append(f'{case["case_id"]}: changed source order/content')
            for source in new_sources:
                if hashlib.sha256((ROOT / source['path']).read_bytes()).hexdigest() != source['sha256']:
                    failures.append(f'{case["case_id"]}: corrupt source')
                verified['registered_source'] += 1
        # Every category definition, association, and label-specific summary survives.
        for pattern in old_taxonomy['patterns']:
            item = categories[pattern['name']]
            if item.get('description') != pattern['definition']:
                failures.append(f'{pattern["id"]}: changed category definition')
            wanted = {cid for cid, decision in old_taxonomy['decisions'].items()
                      if pattern['id'] in decision['patternIds']}
            if set(item['cases']) != wanted:
                failures.append(f'{pattern["id"]}: changed category association')
            for cid in wanted:
                decision = old_taxonomy['decisions'][cid]
                summary = decision.get('patternSummaries', {}).get(pattern['id'], decision['summary'])
                if item['cases'][cid]['summary'] != summary:
                    failures.append(f'{cid}: changed per-category summary')
                verified['category_association'] += 1
        new_only = set(new_cases) - old_ids
        if len(new_only) != 17:
            failures.append(f'expected 17 missing-source cases, got {len(new_only)}')
        for cid in new_only:
            if new_cases[cid]['status'] != 'excluded' or new_cases[cid]['source_files']:
                failures.append(f'{cid}: missing-source case incorrectly included')
            row = new_cases[cid]
            metadata = json.loads((ROOT / row.get('case_json', row.get('metadata_path'))).read_text())
            original = metadata['source_records']['raw_metadata']
            if len(original) != 1 or original[0]['SourceCode'] != 'NA':
                failures.append(f'{cid}: missing-source metadata was changed')
            covered_rows['DeFiHackLabsCVEs'].update(record['No.'] for record in original)
        for dataset, rows in raw_rows.items():
            if covered_rows[dataset] != set(rows):
                failures.append(f'{dataset}: original metadata coverage incomplete')
            verified[dataset + '_original_rows'] = len(covered_rows[dataset])
        asset_hashes = {hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in (ROOT / 'datasets').glob('*_cases/*/description/assets/**/*') if path.is_file()}
        research_images = [member for member in archive.getmembers()
                           if '/evidence/' in member.name
                           and (member.name.endswith('.jpg') or '/spec/whitepaper-page-' in member.name)]
        for member in research_images:
            digest = hashlib.sha256(archive.extractfile(member).read()).hexdigest()
            if digest not in asset_hashes:
                failures.append(f'lost research image: {member.name}')
            else:
                verified['research_image'] += 1
    report = {'success': not failures, 'counts': dict(verified), 'case_count': len(new_cases),
              'membership': dict(Counter(row['status'] for row in new_cases.values())), 'failures': failures}
    (HERE / 'preservation-verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False))
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())

"""Build the Scanner results site or regenerate the local results summary."""
import argparse
from html import escape
import json
from pathlib import Path
import shutil
from urllib.parse import urlencode

import presentation
import results


def redirect(path, target):
    href = escape('../coverage.html' + target)
    path.write_text(f'<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                    f'<meta http-equiv="refresh" content="0;url={href}"><title>Scanner 检测结果</title>'
                    f'<a href="{href}">查看检测结果</a></html>\n', encoding='utf-8')


def render(out):
    cohort, scores, config = results.load_results()
    results.write_page(out, cohort, scores, config)
    _, examples, _ = results.load_results(evaluation='paper_evaluation')
    presentation.render(out, cohort, examples, config['groups'], results.ROOT)
    for filename in ('presentation.css', 'architecture.svg'):
        shutil.copyfile(results.HERE / filename, out / 'assets' / filename)

    # These static URLs were shared before the two tables replaced the matrix.
    folder = out / 'coverage'
    folder.mkdir(exist_ok=True)
    retired = folder / 'init.html'
    if retired.is_file() and 'url=../coverage.html#detector-init' in retired.read_text(encoding='utf-8'):
        retired.unlink()
    for key in scores['detectors']:
        redirect(folder / f'{key}.html', '#detector-' + key)
    for key in scores['tools']:
        target = '#tools' if key == 'trace-luna' else '#tool-' + key
        redirect(folder / f'precision-{key}.html', target)
    for item in config.get('case_supplements', []):
        supplement = json.loads((results.ROOT / 'experiments' / item['results']).read_bytes())
        redirect(folder / (item['slug'] + '.html'), '?' + urlencode({'gt': supplement['case'] + '/' + supplement['finding']}))
    cases = out / 'cases'
    cases.mkdir(exist_ok=True)
    entries = [*cohort['included'].values(), *cohort['excluded_roots'].values()]
    case_ids = {f.rsplit('/', 1)[0] for row in entries for f in row['findings']}
    for stale in cases.glob('*.html'):
        if stale.stem not in case_ids and 'url=../coverage.html?case=' in stale.read_text(encoding='utf-8'):
            stale.unlink()
    for case in case_ids:
        redirect(cases / (case + '.html'), '?' + urlencode({'case': case}))
    for path in [out / 'progress.json', out / 'site.js', out / 'flow.html', *out.glob('progress-*.html'),
                 *(out / 'assets' / name for name in ('coverage-data.js', 'coverage.js', 'coverage.css',
                                                      'flow-data.js', 'flow.js', 'flow.css'))]:
        path.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument('directory', nargs='?', type=Path, help='Scanner 静态站点输出目录')
    output.add_argument('--summary', action='store_true', help='生成 experiments/RESULTS.md')
    args = parser.parse_args()
    if args.summary:
        summary = results.markdown(*results.load_results())
        (results.ROOT / 'experiments/RESULTS.md').write_text(summary, encoding='utf-8')
    else:
        render(args.directory)

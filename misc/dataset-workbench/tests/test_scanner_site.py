from argparse import Namespace
import json
from html import unescape
import re
from pathlib import Path
import sys

SCANNER = Path(__file__).resolve().parents[1] / "scanner"
sys.path.insert(0, str(SCANNER))
from checkpoint import record
import importlib.util

spec = importlib.util.spec_from_file_location("scanner_site_build", SCANNER / "build.py")
scanner_build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scanner_build)


def test_hosted_routes(tmp_path):
    (tmp_path / 'assets').mkdir()
    retired = [tmp_path / name for name in ('progress.json', 'site.js', 'progress-pair.html', 'flow.html',
                                             'assets/flow.css', 'assets/flow-data.js', 'assets/flow.js')]
    for path in retired:
        path.write_text("old build")
    (tmp_path / 'coverage').mkdir()
    retired_page = tmp_path / 'coverage/init.html'
    scanner_build.redirect(retired_page, '#detector-init')
    scanner_build.render(tmp_path)
    assert not retired_page.exists()
    home = (tmp_path / 'index.html').read_text()
    assert home == (tmp_path / 'coverage.html').read_text()
    assert home.count('<table ') == 2 and home.count('class="score"') == 15
    assert all(label not in home for label in ('原全库对比', '全库 Detector 明细', '单案补测', '论文评测'))
    assert 'href="presentation.html"' in home
    cohort, scores, config = scanner_build.results.load_results()
    assert 'id="detector-init"' not in home and "init" not in scores["detectors"]
    assert scanner_build.results.scope(cohort) in home
    summary = (SCANNER.parents[2] / 'experiments/RESULTS.md').read_text()
    assert summary == scanner_build.results.markdown(cohort, scores, config)
    assert '| TRACE · GPT-6 Luna |' in summary
    assert summary.count('Luna') == 1
    assert re.findall(r'<tr class="score" id="tool-([^"]+)">', home) == ['scanner', 'actaint', 'trace-4o', 'trace-luna-json']
    assert 'TRACE · Luna 原版' not in home and '裸 JSON 兼容' not in home
    for kind, _, _, rows, _ in scanner_build.results.tables(scores):
        for key, expected in rows.items():
            anchor = ('tool-' if kind == 'tools' else 'detector-') + key
            row = home.split(f'<tr class="score" id="{anchor}">', 1)[1].split('</tr>', 1)[0]
            assert [unescape(s) for s in re.findall(r'>([^<>]+)</(?:td|button)>', row)] == list(map(str, expected))
            panel = home.split(f'<tr hidden id="detail-{anchor}">', 1)[1].split('</tr>', 1)[0]
            for field, _, roots in scanner_build.results.root_groups(kind, key, scores):
                group = panel.split(f'<details data-field="{field}"', 1)[1].split('</details>', 1)[0]
                assert sorted(re.findall(r'<li data-root="([^"]+)"', group)) == sorted(roots)
    assert scanner_build.results.ratio(scores['tools']['scanner']['recall']) in home
    assert '100.00% (7/7)' in home
    assert 'data-root="109"' not in home
    assert scores['roots']['dc-eth-0x8189afbe7b0e81dae735ef027cd31371b3974feb-01-report/V-1']['detector_hits'] == {'debit': 'target'}
    assert 'Scanner 0.3.10 按 91 个完整项目审计场景离线复算' in home
    assert '19 个待核主张单列' in home
    assert 'gt=' in (tmp_path / 'coverage/bean-v1.html').read_text()
    assert '#tool-actaint' in (tmp_path / 'coverage/precision-actaint.html').read_text()
    assert '../coverage.html#tools"' in (tmp_path / 'coverage/precision-trace-luna.html').read_text()
    assert '#detector-debit' in (tmp_path / 'coverage/debit.html').read_text()
    assert '?case=mimo-m6' in (tmp_path / 'cases/mimo-m6.html').read_text()
    assert all(not path.exists() for path in retired)
    talk = (tmp_path / 'presentation.html').read_text()
    assert (tmp_path / 'assets/architecture.svg').read_bytes() == (SCANNER / 'architecture.svg').read_bytes()
    assert talk.count('<details id="rule-') == 11 and '173 个独立' not in talk
    assert 'coverage.html#tools' in talk and 'coverage.html#detectors' in talk
    assert f'{cohort["counts"]["included_cases"]} 个案例' in talk and f'{len(cohort["included"])} 个独立根因' in talk
    assert all(text in talk for text in ('factory.deployFor(owner)', 'IVisor(from).owner()', 'coverage.html?gt=69'))


def test_local_workbench_uses_same_results(tmp_path):
    data = scanner_build.results.load_results()
    scanner_build.results.write_page(tmp_path, *data, workbench=True)
    page = (tmp_path / 'coverage.html').read_text()
    assert '权限的边界' in page and 'href="cases/axelar-m6.html"' in page
    assert scanner_build.results.ratio(data[1]['tools']['scanner']['recall']) in page
    assert not (tmp_path / 'index.html').exists()


def test_update_one_line(tmp_path):
    (tmp_path / "progress.json").write_text('[{"key":"other"}]')
    args = Namespace(key="test", name="测试", stage="运行中", experiment="173", summary="两项已完成",
                     next="核对结果", source="experiments/173-receiver-virtual-implementation/README.md", done=2,total=4)
    record(args,tmp_path)
    args.done = 3
    record(args,tmp_path)
    row, other = json.loads((tmp_path / "progress.json").read_text())
    assert row["done"] == 3 and row["updated"].endswith("+08:00")
    assert other == {"key":"other"}

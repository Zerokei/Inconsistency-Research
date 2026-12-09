"""Freeze decisions and sources before evaluating the new default."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
PREV = EX / '358-decision-influence'
AUDIT = EX / '359-three-project-alert-review'
sys.path.insert(0, str(PREV))
from freeze import cli, canonical, digest, identity, read, write
from review import panel


def freeze():
    if (HERE/'manifest.json').exists():
        raise SystemExit('该面板已经冻结。复核运行请使用 evaluate.py 或 verify.py。')
    prev = read(PREV/'manifest.json')
    audit = read(AUDIT/'manifest.json')
    paths = [AUDIT/'rows.json', PREV/'results.json', PREV/'manifest.json', PREV/'baseline.json',
             cli.ROOT/'datasets/manifest.json', cli.ROOT/'datasets/cohorts/overgrant-r412-v2.json']
    write(HERE/'manifest.json', dict(experiment=360, version='1.0.0.dev18',
        registry_version=audit['registry_version'], cohort_sha256=audit['cohort_sha256'],
        cohort_revision=audit['cohort_revision'], profiles=prev['profiles'], model=prev['model'],
        detectors=prev['detectors'], prior_implementation=audit['implementation_sha256'],
        solver_sha256=audit['solver_sha256'], inputs={str(p.relative_to(cli.ROOT)):digest(p.read_bytes()) for p in paths},
        question='能否用共享的、限定作用域的身份与资金依据解释已裁误报，同时保留同一根因？',
        scoring='复用359全部48条稳定决定，核对旧FP、其余7行、同入口新报警；358预定10个GT按同根因精确匹配。',
        budget=dict(profiles=12, online_requests=0)))
    write(HERE/'checkpoint.json', dict(stage='selected', reviewed=48, confirmed_fp=41, control_roots=10))


if __name__ == '__main__':
    freeze()

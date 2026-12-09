"""Freeze the two source-size strata before invoking TRACE."""
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
UPSTREAM = Path('/private/tmp/trace179-upstream')
SNAPSHOT = 'experiments/260-wildcat-controller-binding/registry.json.gz'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cohort():
    data = gzip.decompress((ROOT / SNAPSHOT).read_bytes())
    registry = json.loads(data)
    groups = [[], []]
    for case in registry['cases']:
        if '/test_cases/' not in case['directory']:
            continue
        files = []
        for source in case['source_files']:
            if 'public-reproduction' in source['source_flags']:
                continue
            if source.get('target_scope'):
                break
            path = Path(source['path'])
            content = (ROOT / path).read_bytes()
            assert digest(content) == source['sha256']
            files.append(dict(path=str(path), name=str(path.relative_to(Path(case['directory']) / 'buggy')),
                              sha256=digest(content), bytes=len(content), target_scope=None))
        else:
            if files:
                groups[int(len(files) > 1)].append(dict(case=case['case_id'], project=case['project'],
                                                        bytes=sum(f['bytes'] for f in files), files=files))
    samples = []
    for index, group in enumerate(groups, 1):
        selected = min(group, key=lambda row: (row['bytes'], row['case']))
        samples.append(dict(alias=f'p{index:02}', stratum_population=len(group), **selected))
    return dict(experiment=266, registry_version=registry['registry_version'], snapshot=SNAPSHOT,
                registry_sha256=digest(data), question='TRACE 仓库模式在固定生产源码上能否完成并定位现有授权 GT？',
                selection='单文件和多文件各取生产源码总字节数最小的一案，同大小按 case ID。排除公开复现文件和有仅依赖源码段的案例；开发试跑。',
                samples=samples, upstream='https://github.com/BugmakerCC/Trace',
                commit='4260215b5330293db7739d9fadeecf014ef97816',
                upstream_sources={p.name:digest(p.read_bytes()) for p in sorted((UPSTREAM / 'src').glob('*.py'))},
                mode='repo', model='gpt-4o', provider='OpenAI Responses', max_output_tokens=4096,
                call_limits={'p01':20, 'p02':80}, max_input_bytes_per_call=100000,
                network='仅向 api.openai.com 发送上游原始单条用户提示。每次派发和回执本地归档。',
                evaluation='逐条登记作者最终结果。区分入口定位、根因匹配、额外报警、unknown 和流程失败；全部案例均纳入端到端分母。')


if __name__ == '__main__':
    with (HERE / 'manifest.json').open('x') as out:
        json.dump(cohort(), out, indent=2, ensure_ascii=False)
        out.write('\n')

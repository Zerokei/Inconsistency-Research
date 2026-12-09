"""Run frozen TRACE on one source; the format control shares its native identification receipt."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

import settings
sys.path.insert(1,str(settings.PARENT))
import identify
import transport


def identify_source():
    transport.init()
    pair, = settings.PLAN['sources'].items()
    if settings.ARM.name != 'luna-json':
        identify.one(pair)
        return
    from importlib.util import spec_from_file_location, module_from_spec
    spec = spec_from_file_location('format_control', settings.ROOT/'experiments/269-trace-luna-json/replay.py')
    replay = module_from_spec(spec)
    spec.loader.exec_module(replay)
    parent = settings.HERE/'gpt-6-luna'
    original = transport.read(parent/'files'/(pair[0]+'.json.gz'))
    key = original['request']
    receipt = transport.read(parent/'receipts'/key[:2]/(key+'.json.gz'))
    def cached(stage, prompt):
        request = receipt['request']
        assert receipt['stage'] == stage == 'SensFuncIdentify' and receipt['http'] == 200
        assert request['input'] == [dict(role='user',content=prompt)]
        assert request['model'] == settings.MODEL and request['reasoning']['effort']=='high'
        assert key == hashlib.sha256(json.dumps([stage,0,request],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        return key,replay.accept_raw_json(transport.response_text(receipt['response']))
    with patch.object(identify,'call',cached):
        identify.one(pair)


if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('stage',choices=['identify','generate','classify'])
    stage = args.parse_args().stage
    if stage == 'identify':
        identify_source()
    elif stage == 'generate':
        import generate
        transport.init()
        jobs = generate.jobs()
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(generate.generate_one,jobs.items()))
    else:
        import classify
        import importlib.metadata
        assert importlib.metadata.version('slither-analyzer') == '0.10.4'
        classify.VENV = Path(sys.prefix)
        for path in sorted((settings.ARM/'generated').glob('*.json.gz')):
            classify.classify(path)

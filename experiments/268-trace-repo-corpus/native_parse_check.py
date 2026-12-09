"""Independently replay Luna's raw answers through TRACE's unmodified file extractor."""
import contextlib
import gzip
import hashlib
import io
import json
import sys
import tempfile
from pathlib import Path
from evaluation import HERE,ROOT,read

if __name__=='__main__':
    src=Path('/private/tmp/trace179-upstream/src')
    plan=read(HERE/'manifest.json')
    assert hashlib.sha256((src/'sens_func_extract4dapp.py').read_bytes()).hexdigest()==plan['upstream_sources']['sens_func_extract4dapp.py']
    sys.path.insert(0,str(src))
    from sens_func_extract4dapp import SensFuncExtract
    arm=HERE/'gpt-6-luna'
    count=0
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        for path in sorted((arm/'files').glob('*.gz')):
            row=read(path)
            if 'request' not in row:continue
            key=row['request']
            response=read(arm/'receipts'/key[:2]/(key+'.json.gz'))['response']
            text=''.join(p['text'] for m in response['output'] if m['type']=='message' for p in m['content'] if p['type']=='output_text')
            rel=Path('repo')/row['id']/row['name']
            target=work/'target'/rel
            target.parent.mkdir(parents=True)
            target.write_bytes((ROOT/plan['sources'][row['id']]['path']).read_bytes())
            output=(work/'sens_sig_res'/rel).with_suffix('.txt')
            output.parent.mkdir(parents=True)
            output.write_text(text)
            count+=1
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):SensFuncExtract(str(work/'sens_sig_res/repo'))
        record=dict(input_answers=count,no_json_start=buf.getvalue().count('No JSON start marker'),extracted=len(list((work/'sens_code').rglob('*.code'))))
    print(json.dumps(record))
    assert record['input_answers']==record['no_json_start'] and record['extracted']==0

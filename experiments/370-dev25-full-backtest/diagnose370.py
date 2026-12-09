"""Capture locals from the unhandled exception, without changing the Scanner or its path."""
import os
from pathlib import Path
import sys
import tempfile
import traceback
from types import SimpleNamespace
sys.dont_write_bytecode = True
from backtest import HERE, ROOT, read, run, write

NAME = 'deployment-f544d0a6eb18055f--1'

def exception_hook(kind, exc, tb):
    if kind is AttributeError and 'references' in str(exc):
        frames = [(f,ln) for f,ln in traceback.walk_tb(tb) if str(ROOT/'Scanner/scanner') in f.f_code.co_filename]
        evaluation, = [f.f_locals for f,_ in frames if f.f_code.co_name=='evaluate']
        payment, = [f.f_locals for f,_ in frames if f.f_code.co_name=='success_at']
        main, view = evaluation['model'],payment['model']
        row = evaluation['row']
        result = dict(profile=NAME,entry=evaluation['entry'],family=evaluation['family'],decision=evaluation['kind'],
                      effect_site=payment['effect']['at'],payment_site=payment['payment']['at'],
                      main_has_references=hasattr(main,'references'),temporary_has_references=hasattr(view,'references'),
                      main_uses_row_ir=main.ir is row['ir'],temporary_uses_row_wire=view.ir is row.get('wire'),
                      same_instance=main is view,wire_issue=row.get('wireIssue'),row_reference_fields=sorted(k for k in row if 'ref' in k.lower()),
                      stack=[dict(file=str(Path(f.f_code.co_filename).relative_to(ROOT)),line=ln,function=f.f_code.co_name) for f,ln in frames],
                      error=str(exc))
        write(HERE/'seven-live/crash-trace.json',result)
    sys.__excepthook__(kind,exc,tb)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        startup = Path(temp)/'sitecustomize.py'
        startup.write_text('import sys\nfrom diagnose370 import exception_hook\nsys.excepthook = exception_hook\n')
        os.environ['PYTHONPATH']=os.pathsep.join((temp,str(HERE),str(ROOT/'Scanner')))
        # The original offline cache remains isolated from every new online receipt.
        run(SimpleNamespace(work=Path('/tmp/exp370-cache'),phase='seven-live/diagnostic-run',profiles=[NAME],workers=1))
    result=read(HERE/'seven-live/crash-trace.json')
    assert result['main_has_references'] and not result['temporary_has_references'] and result['temporary_uses_row_wire']

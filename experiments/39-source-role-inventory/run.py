"""Prepare neutral full-source inventories or run a single isolated model turn."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[1]
exp34 = next((root / "experiments").glob("34-*"))
sys.path.insert(0, str(exp34 / "tools"))
from run_model import CODEX, DISABLED, SAFE_ENV

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(name, data):
    (here / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

def prepare():
    manifest = (root / "datasets/manifest.json").read_bytes()
    registry = json.loads(manifest)
    spec = dict(model="gpt-6-luna", effort="high", max_completed_turns=2,
                context=872000, tools=False, retries_after_turn_start=0,
                prompt_sha256=sha((here/"prompt.txt").read_bytes()),
                manifest_sha256=sha(manifest), projects={},
                grading="Contrast implementation edges in experiment 22 with cited roles. Separate documentation paraphrase, inferred cross-function connection and unsupported expectation. Score first-turn anchors against archived experiment 38 evidence gaps after output. No downstream detector run.")
    for label, case in [('A','curves-h4'),('B','pooltogether-draw-h2')]:
        row = next(c for c in registry["cases"] if c["case_id"] == case)
        parts, files = [], []
        for i, src in enumerate(row["source_files"], 1):
            raw = (root/src["path"]).read_bytes()
            assert sha(raw) == src["sha256"] and not src.get("target_scope")
            parts.append(f'\n=== Source {i} ===\n'.encode()+raw)
            files.append({"id":i, "path":src["path"], "sha256":sha(raw)})
        data = b''.join(parts)
        (here/f'{label}.input').write_bytes(data)
        spec['projects'][label] = dict(files=files, input_sha256=sha(data), case=case)
    save('manifest.json',spec)

def run(label):
    spec = json.loads((here/'manifest.json').read_text())
    data = (here/f'{label}.input').read_bytes()
    prompt = (here/'prompt.txt').read_bytes()
    assert sha(data)==spec['projects'][label]['input_sha256'] and sha(prompt)==spec['prompt_sha256']
    if (here/f'{label}.events').exists():
        raise RuntimeError('existing attempt')
    with tempfile.TemporaryDirectory(prefix='inventory-') as tmp:
        instr = Path(tmp)/'instructions'
        instr.write_bytes(prompt)
        command = [str(CODEX),'exec','--strict-config','--ignore-user-config','--ignore-rules','--skip-git-repo-check','--ephemeral','--sandbox','read-only','--json','--model',spec['model'],'--cd',tmp,'--output-last-message',str(Path(tmp)/'answer')]
        for k,v in dict(model_reasoning_effort='high',model_context_window=872000,approval_policy='never',web_search='disabled',project_doc_max_bytes=0,model_instructions_file=str(instr),mcp_servers={},developer_instructions='',check_for_update_on_startup=False).items():
            command.extend(['-c', f'{k}={json.dumps(v)}'])
        for feature in DISABLED:
            command.extend(['--disable',feature])
        with (here/f'{label}.events').open('xb') as out,(here/f'{label}.stderr').open('xb') as err:
            status=subprocess.run(command+['-'],cwd=tmp,input=data,stdout=out,stderr=err,env={k:v for k,v in os.environ.items() if k in SAFE_ENV},timeout=1200)
        if status.returncode:
            raise SystemExit(status.returncode)
        (here/f'{label}.md').write_bytes((Path(tmp)/'answer').read_bytes())
if sys.argv[1]=='prepare':
    prepare()
else:
    run(sys.argv[1])

"""Replay the archived Carrot task once with its registered downstream view."""
from pathlib import Path
import hashlib
import json
import os
import sys

here = Path(__file__).resolve().parent
experiments = here.parents[1]
root = experiments.parent
prior = experiments / "86-full-detector-e2e"
def read(path):
    return json.loads(path.read_bytes())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def freeze(path, data):
    if path.exists():
        assert path.read_bytes() == data
    else:
        path.write_bytes(data)
cfg = read(here.parent / "manifest.json")
case = root / "datasets/test_cases" / cfg["case"]
index = case / "description/assets/source-views.json"
view, = read(index)["views"]
source = index.parent / view["path"]
assert sha(source) == view["sha256"] and sha(case/view["source_path"]) == view["source_sha256"] == cfg["pool_sha256"]
key = cfg["original_task"]
assert sha(prior/"inputs.json") == cfg["original_inputs_sha256"]
task = read(prior/"inputs.json")[key]
task["documents"].append({"file":"downstream-01","scope":view["scope"],"lines":[f"{n} {line.strip()}" for n,line in enumerate(source.read_text().splitlines(),1) if line.strip()]})
assert task == read(here.parent/"task.json")
def encode(data):
    return (json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode()
freeze(here/"inputs.json",encode({key:task}))
freeze(here/"prompt.txt",(prior/"prompt.txt").read_bytes())
m=read(prior/"manifest.json")
assert sha(here/"prompt.txt")==m["prompt_sha256"]
freeze(here/"manifest.json",encode({**{k:m[k] for k in ("model","effort","max_output_tokens","prompt_sha256")},"tasks_sha256":sha(here/"inputs.json"),"registry_version":cfg["registry_version"],"registry_sha256":cfg["registry_sha256"],"view_index_sha256":sha(index),"source_view_sha256":sha(source),"max_turns":1,"question":"历史单例下游补证后能否恢复登记根因及其条件"}))
if __name__=="__main__":
    sys.path.insert(0,str(experiments/"82-external-identity-taint"))
    import run
    os.environ["OPENAI_API_KEY"]=run.api_key()
    run.HERE=here
    run.main()

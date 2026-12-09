import json
from pathlib import Path
from runpy import run_path
HERE=Path(__file__).resolve().parent
score=run_path(str(HERE.parent/"163-receiver-normal-tests/score.py"))
rows=score["read"](HERE/"decisions.json")
labels=score["read"](HERE/"adjudications.json")
summary={}
for key in ("actions","unguarded"):
    r=[{**v,"actions":v[key]} for v in rows]
    summary[key]=score["evaluate"](r,labels)
print(json.dumps(summary,ensure_ascii=False,indent=2))

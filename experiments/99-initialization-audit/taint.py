"""One model judgement per pinned historical entry. No tools or network targets from input."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import sys
import time
import urllib.request
import urllib.error
from freeze import HERE, read, digest
from hashlib import sha256

sys.path.insert(0, str(HERE.parent / "82-external-identity-taint"))
from run import api_key

def main():
    args = argparse.ArgumentParser()
    args.add_argument("--first", action="store_true")
    args.add_argument("--retry-transport", action="store_true")
    opts = args.parse_args()
    m = read(HERE/"manifest.json")
    for f in ("inputs.json","prompt.txt","taint.py"):
        assert digest(HERE/f) == m["artifacts"][f]
    tasks = read(HERE/"inputs.json")
    receipts = HERE/"receipts"
    receipts.mkdir(exist_ok=True)
    props = {k:{"type":"string"} for k in ("effect","authorization","deployment_evidence")}
    props["source"] = {"type":"string","enum":["gap","protected","outside","unknown"]}
    props["deployment"] = {"type":"string","enum":["atomic","separate","unknown"]}
    props["lines"] = {"type":"array","items":{"type":"integer"}}
    schema = {"type":"object","properties":props,"required":list(props),"additionalProperties":False}
    def one(key):
        p = receipts/(key+".json")
        payload = dict(model=m["model"],reasoning={"effort":m["effort"]},tools=[],store=False,
                       max_output_tokens=m["output_cap"],instructions=(HERE/"prompt.txt").read_text(),
                       input=json.dumps(tasks[key], ensure_ascii=False),
                       text={"format":{"type":"json_schema","name":"initialization_audit","strict":True,"schema":schema}})
        body=json.dumps(payload,ensure_ascii=False).encode()
        sha=sha256(body).hexdigest()
        if p.exists():
            old=read(p)
            assert old["request_sha256"]==sha
            if not(opts.retry_transport and old["status"]=="transport" and not p.with_suffix(".retry-log").exists()):
                return
            p.rename(p.with_suffix(".retry-log"))
        r=dict(request_sha256=sha,status="started")
        try:
            with p.open("x") as f:
                json.dump(r,f)
        except FileExistsError:
            return
        start=time.monotonic()
        req=urllib.request.Request("https://api.openai.com/v1/responses",data=body,headers={"Content-Type":"application/json","Authorization":"Bearer "+api_key()})
        try:
            with urllib.request.urlopen(req,timeout=240) as reply:
                data=json.load(reply)
            r.update(response=data,status=data["status"])
            if data["status"]=="completed":
                out=[v["text"] for msg in data["output"] for v in msg.get("content",[]) if v["type"]=="output_text"]
                r["judgment"]=json.loads("".join(out))
        except urllib.error.HTTPError as err:
            r.update(status="http_failure",http=err.code,error=err.read(800).decode(errors="replace"))
        except urllib.error.URLError as err:
            r.update(status="transport" if any(s in str(err) for s in ("nodename","Name or service","resolve","not known")) else "unknown",error=str(err))
        except (ValueError,OSError) as err:
            r.update(status="unknown",error=str(err))
        r["seconds"]=round(time.monotonic()-start,2)
        tmp=p.with_suffix(".tmp")
        tmp.write_text(json.dumps(r,ensure_ascii=False)+"\n")
        tmp.replace(p)
        if "judgment" not in r:
            print(key[:8],r["status"],r.get("http"),flush=True)
    with ThreadPoolExecutor(max_workers=m["workers"]) as pool:
        list(pool.map(one,list(tasks)[:1] if opts.first else tasks))
if __name__=="__main__":
    main()

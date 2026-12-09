"""Transport the Scanner's original request bytes and journal the upload outcome."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from scanner.review import ENDPOINTS, atomic, cached, TAINT_MAX_OUTPUT_TOKENS
from scanner.source import canonical, digest
from scanner.routing_review import request_bytes


def submit(stage, body, cache, live):
    raw = request_bytes(stage, body)
    wire, identity = digest(raw), digest(canonical(body))
    path = cache/identity/(wire+".json")
    pending = path.with_suffix(".pending")
    meta = dict(stage=stage, model=body["model"], request_sha256=wire, cache_key=identity,
                transport="curl")
    if stage=="taint":
        assert body["max_output_tokens"] == TAINT_MAX_OUTPUT_TOKENS
        meta.update(max_output_tokens=body["max_output_tokens"],reasoning=body["reasoning"])
    path.parent.mkdir(parents=True,exist_ok=True)
    hit = cached(path,body,wire)
    if hit is not None:
        return hit,dict(meta,source="cache")
    endpoint, name = ENDPOINTS[stage]
    key = os.environ.get(name)
    if not key:
        return None,dict(meta,status="missing_credentials")
    try:
        pending.touch(exist_ok=False)
    except FileExistsError:
        return None,dict(meta,status="awaiting_receipt")
    hit = cached(path,body,wire)
    if hit is not None:
        pending.unlink()
        return hit,dict(meta,source="cache")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        req, res = folder/"body",folder/"response"
        req.write_bytes(raw)
        args=["curl","--disable","--silent","--show-error","--proto","=https","--max-redirs","0",
              "--max-time","360","--connect-timeout","15","--url",endpoint,"--request","POST",
              "--header","@-","--header","Content-Type: application/json","--data-binary","@"+str(req),
              "--output",str(res),"--write-out","%{http_code} %{size_upload} %{time_appconnect}"]
        attempts=[]
        for attempt in range(4):
            action=subprocess.run(args,input="Authorization: Bearer "+key+"\n",text=True,capture_output=True)
            status, uploaded, tls = action.stdout.strip().split()
            http=int(status); size=int(float(uploaded))
            attempts.append(dict(curl_exit=action.returncode,http=http,uploaded=size,tls=float(tls)))
            # DNS/TCP/TLS failure before a body upload cannot have submitted this request.
            before_upload = (action.returncode in {5,6,7,28,35,60} and http==size==0 and float(tls)==0)
            if not before_upload:
                break
            if attempt<3:
                time.sleep(2**attempt+1)
        meta["transport_attempts"]=attempts
        if before_upload:
            pending.unlink()
            return None,dict(meta,status="not_sent")
        if action.returncode:
            return None,dict(meta,status="transport_unknown")
        if not 200<=http<300:
            if 400<=http<500 and http!=408:
                pending.unlink()
            # Keep only provider error classification. Raw error messages may quote input.
            try:
                problem=json.loads(res.read_bytes()).get("error")
                if isinstance(problem,dict):
                    meta["error_code"]=problem.get("code")
            except (OSError, ValueError, AttributeError):
                pass
            return None,dict(meta,status="provider_error",http_status=http)
        try:
            response=json.loads(res.read_bytes())
            if not isinstance(response,dict):
                raise ValueError("Expected object")
        except (OSError,ValueError):
            return None,dict(meta,status="transport_unknown")
        atomic(path,canonical({"request":body,"response":response,"wire_sha256":wire}))
        pending.unlink()
        return response,dict(meta,source="live")

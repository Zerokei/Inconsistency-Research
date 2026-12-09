"""Dispatch only the anonymous, hash-locked credit classification requests."""
import fcntl
import os
import httpx
from dotenv import dotenv_values
from pack import HERE, ROOT, MODEL, read, sha, wire, put

def main():
    lock=read(HERE/"manifest.json")
    packets=read(HERE/"requests.json")
    assert sha((HERE/"requests.json").read_bytes())==lock["request_set_sha256"]
    assert len(packets)==lock["request_limit"]
    assert lock["endpoint"]=="https://openrouter.ai/api/alpha/decisions"
    keyname="OPENROUTER_DECISION_MODEL_API_KEY"
    key=os.getenv(keyname) or dotenv_values(ROOT/".env",interpolate=False).get(keyname)
    if not key: raise RuntimeError("Missing Decisions credential")
    folder=HERE/"receipts"
    folder.mkdir(exist_ok=True)
    with (folder/".lock").open("a") as gate, httpx.Client(timeout=60,follow_redirects=False) as client:
        fcntl.flock(gate,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for k,b in packets.items():
            assert sha(wire(b))==k and b["model"]==MODEL
            path=folder/(k+".json")
            if path.exists():
                assert read(path)["request_sha256"]==k
                continue
            response=client.post(lock["endpoint"],content=wire(b),headers={"Content-Type":"application/json","Authorization":"Bearer "+key})
            if response.status_code!=200:
                raise RuntimeError(f"HTTP {response.status_code}: {response.text[:220]}")
            body=response.json()
            assert body["answers"]["credit"]["choice"] in ("yes","no")
            put(path,dict(request_sha256=k,response=body))
            print(k[:10],flush=True)
if __name__=="__main__": main()

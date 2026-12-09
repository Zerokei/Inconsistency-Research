"""One compact supplementary decision on a neutral, archived receiver packet."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"148-receiver-origin-authority"))
from detector import api,taint


def request(packet):
    fields={name:{"type":"string"} for name in ("right","normal_service","direct_service","applicability","conditions")}
    fields["decision"]={"type":"string","enum":["confirmed","open","clear"]}
    fields["evidence"]={"type":"array","items":{"type":"string","enum":[e["id"] for e in packet["evidence"]]}}
    settings={"model":"gpt-6-luna","effort":"high","max_output_tokens":10_000}
    return api.encode(api.payload(packet,(HERE/"prompt.txt").read_text(),settings,taint.record(fields)))


def assess(packet, directory, live=False):
    body=request(packet)
    key=api.sha(body)
    api.HERE=directory
    receipt=api.request(key,"omission",body,not live)
    result={"status":receipt["status"],"request_sha256":key}
    if receipt["status"]!="completed":
        return result
    a=receipt["answer"]
    strings={"right","normal_service","direct_service","applicability","conditions"}
    available={e["id"] for e in packet["evidence"]}
    if (not isinstance(a,dict) or set(a)!=strings|{"decision","evidence"}
            or any(not isinstance(a[k],str) or not a[k].strip() for k in strings)
            or a["decision"] not in {"confirmed","open","clear"} or not isinstance(a["evidence"],list)
            or not a["evidence"] or any(i not in available for i in a["evidence"])):
        return {**result,"status":"invalid_answer"}
    if a["decision"]=="confirmed":
        refs=set(a["evidence"])
        sites={i for edge in packet["edges"] for i in edge["site"]["evidenceIds"]}
        if not refs.intersection(packet["entry"]["evidenceIds"]) or not refs.intersection(sites):
            return {**result,"status":"invalid_answer"}
    return {**result,"answer":a}

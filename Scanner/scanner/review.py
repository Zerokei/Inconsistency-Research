"""Pinned model requests, offline receipt replay and optional explicit live review."""
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import tempfile
from urllib import request, error

from . import identity_review, pair_review, receiver_review
from .source import canonical, digest
from .routing_review import taint_request, request_bytes
from .downstream import missing_downstream

CONFIG = Path(__file__).parent / "config"
DEC_MODEL = "perplexity/pplx-decider-v1.3:free"
DEC_VERSION = "perplexity/pplx-decider-v1.3-20261112"
ENDPOINTS = {"taint": ("https://api.openai.com/v1/responses", "OPENAI_API_KEY"),
             "decider": ("https://openrouter.ai/api/alpha/decisions", "OPENROUTER_DECISION_MODEL_API_KEY")}


def load(name):
    return json.loads((CONFIG / name).read_text())


TAINT_MAX_OUTPUT_TOKENS = load("taint-budget.json")["max_output_tokens"]
TAINT_SETTINGS = load("models.json")["taint"]
FROZEN_TAINT_MODELS = frozenset(load(p.name)["model"] for p in CONFIG.glob("[A-E][1-3]*.json"))


def model_settings(detectors, replay_frozen):
    profiles = [*detectors, *(["A3_V1"] if "A3" in detectors else [])]
    taint = {}
    for profile in profiles:
        config = load(profile + ".json") if replay_frozen else TAINT_SETTINGS
        taint[profile] = {field:config[field] for field in ("model", "reasoning")}
    decider = {"model": DEC_MODEL, "response_model": DEC_VERSION} if {"A1","A2","B3"}.intersection(detectors) else None
    return {"taint": taint, "decider": decider}


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def parsed_response(r):
    if isinstance(r.get("response"),dict):
        return r["response"]
    for attempt in reversed(r.get("attempts", [])):
        if attempt.get("state") == "received" and isinstance(attempt.get("raw_response"), str):
            return json.loads(attempt["raw_response"])
    raise ValueError("回执没有完整响应")


def import_receipt(cache, raw, record):
    if digest(raw) != record.get("request_sha256"):
        raise ValueError("请求原文 SHA-256 与回执登记值不同")
    body=json.loads(raw)
    if body.get("model") not in {DEC_MODEL, TAINT_SETTINGS["model"], *FROZEN_TAINT_MODELS}:
        raise ValueError("模型不在定稿配置中")
    response=parsed_response(record)
    target=cache / digest(canonical(body)) / (digest(raw)+".json")
    atomic(target, canonical({"request":body,"response":response,"wire_sha256":digest(raw)}))
    return target


def cached(path, body, wire):
    if path and path.is_file():
        record = json.loads(path.read_bytes())
        if record.get("request") != body or record.get("wire_sha256") != wire:
            raise ValueError("缓存的请求内容或原文字节指纹不一致")
        return record["response"]
    return None


def ask(stage, body, cache, live):
    if stage == "taint" and live:
        cap = body.get("max_output_tokens")
        if type(cap) is not int or cap != TAINT_MAX_OUTPUT_TOKENS:
            raise ValueError(f"新 Taint 请求的 max_output_tokens 必须为 {TAINT_MAX_OUTPUT_TOKENS}")
    identity=digest(canonical(body))
    wire=digest(request_bytes(stage,body))
    path=cache / identity / (wire+".json") if cache else None
    log={"stage":stage,"request_sha256":wire,"cache_key":identity,"model":body["model"]}
    if stage == "taint":
        log["max_output_tokens"] = body["max_output_tokens"]
        log["reasoning"] = body.get("reasoning")
    hit = cached(path, body, wire)
    if hit is not None:
        return hit, dict(log,source="cache")
    if not live:
        return None,dict(log,status="missing_receipt")
    endpoint,key=ENDPOINTS[stage]
    token=os.getenv(key)
    if not token:
        return None,dict(log,status="missing_credentials")
    raw=request_bytes(stage,body)
    req=request.Request(endpoint,raw,{"Content-Type":"application/json","Authorization":"Bearer "+token})
    # Do not forward credentials or contract sources to a redirect target.
    class NoRedirect(request.HTTPRedirectHandler):
        def redirect_request(self,*args): return None
    if path is None:
        raise ValueError("在线运行需要可保存回执的目录")
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".pending")
    try:
        pending.touch(exist_ok=False)
    except FileExistsError:
        return None, dict(log,status="awaiting_receipt")
    hit = cached(path, body, wire)
    if hit is not None:
        pending.unlink()
        return hit, dict(log,source="cache")
    try:
        with request.build_opener(NoRedirect).open(req,timeout=360) as action:
            response=json.load(action)
        atomic(path,canonical({"request":body,"response":response,"wire_sha256":wire}))
    except error.HTTPError as exc:
        if 400 <= exc.code < 500 and exc.code != 408:
            pending.unlink()
        return None, dict(log,status="provider_error",http_status=exc.code)
    except (OSError, ValueError) as exc:
        return None, dict(log,status="transport_unknown",detail=str(exc))
    pending.unlink()
    return response,dict(log,source="live")


def validate(value,schema):
    kind=schema.get("type")
    types={"object":dict,"string":str,"array":list,"integer":int,"boolean":bool}
    if kind in types and type(value) is not types[kind]:
        raise ValueError("输出字段类型不符")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError("未知裁决值")
    if kind=="object":
        props=schema["properties"]
        if set(schema["required"])-set(value) or schema.get("additionalProperties") is False and set(value)-set(props):
            raise ValueError("输出字段不符")
        for k,v in value.items():
            if k in props: validate(v,props[k])
    if kind=="array":
        for item in value: validate(item,schema["items"])


def route(response):
    if response.get("model") != DEC_VERSION:
        raise ValueError("分流模型版本不符")
    a=response["answers"]["route"]
    p=a["probabilities"]
    usage=response["usage"]
    if (a["type"]!="choice" or set(p)!={"concern","insufficient","compliant","out_of_scope"}
            or any(type(x) not in (float,int) or not 0<=x<=1 for x in p.values())
            or not math.isclose(sum(p.values()),1,abs_tol=.001) or a["choice"] not in p or p[a["choice"]]!=max(p.values())
            or any(type(usage[k]) not in (float,int) or not math.isfinite(usage[k]) or usage[k]<0
                   for k in ("input_tokens","output_tokens","cost"))):
        raise ValueError("分流结果无效")
    return a["choice"]


def verdict(key,task,answer):
    if "task_id" in answer and answer["task_id"]!=task.get("task_id",task.get("id")):
        raise ValueError("终审返回的 task_id 不匹配")
    if key=="D1" and (not set(answer["evidence_ids"])<={x["id"] for x in task["source"]} or answer["verdict"]=="confirmed" and ("s1" not in answer["evidence_ids"] or not answer["root"].strip() or not answer["effect"].strip())):
        raise ValueError("终审引用了证据包以外的编号")
    if key=="A2":
        receiver_review.validate_answer(task,answer)
        statuses=[e["verdict"] for e in answer["effects"]]
    elif key.startswith("A3"):
        statuses=[pair_review.pair_verdict(task,answer)]
    elif key=="C2":
        statuses=[identity_review.summarize(task,answer["decisions"])["entry_verdict"]]
    else:
        statuses=[answer["verdict"]]
        if "source_lines" in answer:
            visible={int(line.split(" ",1)[0]) for doc in task["documents"] for line in doc["lines"]}
            if any(type(n) is not int or n not in visible for n in answer["source_lines"]) or (answer["verdict"]!="unresolved" and not answer["source_lines"]):
                raise ValueError("终审行号未绑定到输入源码")
    if any(s in {"confirmed","established","report"} for s in statuses): return "confirmed"
    if statuses and all(s in {"excluded","refuted","out_of_scope","dismiss"} for s in statuses): return "excluded"
    return "unresolved"


def guard_request(task, config):
    fmt=config["text"]["format"]
    schema=fmt["schema"]
    properties={k:{field:schema["properties"][k][field] for field in ("type","enum","items") if field in schema["properties"][k]}
                for k in schema["required"]}
    return dict(model=config["model"],instructions=config["instructions"],input=json.dumps(task,ensure_ascii=False),
                reasoning=config["reasoning"],tools=[],store=False,max_output_tokens=config["max_output_tokens"],
                text={"format":dict(type="json_schema",name="review",strict=True,schema=dict(
                    type="object",properties=properties,required=list(properties),additionalProperties=False))})


def review(key,item,cache,live,*,replay_frozen=False,static_only=False):
    if replay_frozen and live:
        raise ValueError("冻结预算仅用于离线回放")
    trail=[]
    try:
        if item.get("disposition"):
            return item["disposition"],trail,None
        if not replay_frozen and key in {"A1","C1"}:
            gaps = missing_downstream(item)
            if gaps:
                return "incomplete_task_context",[{"stage":"evidence","status":"needs_evidence","reason":g} for g in gaps],None
        if key == "A2" and (not replay_frozen or not item.get("decision")):
            gap = pair_review.receiver_evidence_gap(item)
            if gap:
                return "incomplete_task_context",[{"stage":"evidence","status":"needs_evidence","reason":gap}],None
        if static_only:
            return "static_candidate",trail,None
        if "decision" in item and (key=="A2" or item.get("route")!="taint"):
            q={"A1":"209","A2":"118","B3":"206"}[key]
            body=dict(model=DEC_MODEL,state=item["decision"],questions=load(f"decider-{q}.json"))
            resp,log=ask("decider",body,cache,live)
            trail.append(log)
            if resp is None: return log["status"],trail,None
            choice=route(resp)
            log["choice"]=choice
            defer=choice in {"compliant","out_of_scope"}
            if key=="A2" and replay_frozen:
                defer=pair_review.defers_receiver(choice,item["task"],resp)
            coverage=item["task"].get("coverage",{}) if key=="A2" else {}
            checks_downstream = key=="A1" and not replay_frozen and bool(item.get("downstream"))
            if checks_downstream:
                coverage = {"incomplete":not item["downstream"]["complete"]}
            log["gate"]={"action":"defer" if defer else "review", "requires_complete_context":key=="A2" or checks_downstream,
                         "context_incomplete":coverage.get("incomplete"), "context_truncated":coverage.get("truncated")}
            if defer: return "filtered_decider",trail,None
        task=item.get("task")
        if task is None:
            return "incomplete_task_context",trail,None
        profile="A3_V1" if key=="A3" and item["evidence"].get("branch")=="v1" else key
        body=load(profile+".json")
        # The per-profile cap belongs to the frozen release. Set the scan budget before hashing or cache lookup.
        if not replay_frozen:
            body["model"] = TAINT_SETTINGS["model"]
            body["reasoning"] = TAINT_SETTINGS["reasoning"]
            body["max_output_tokens"] = TAINT_MAX_OUTPUT_TOKENS
        if key in {"A2","A3"}:
            body=pair_review.taint_body(body,task)
        elif key in {"A1","B2","B3","C1"}:
            body=taint_request(key,task,body)
        else:
            body["input"]=json.dumps(task,ensure_ascii=False)
        if key=="D1":
            body=guard_request(task,body)
        if key=="C2":
            body=identity_review.request({"model":body["model"],"effort":body["reasoning"]["effort"],"max_output_tokens":body["max_output_tokens"]},item["instructions"],task)
        response,log=ask("taint",body,cache,live)
        trail.append(log)
        if response is None: return log["status"],trail,None
        if response.get("model")!=body["model"]: raise ValueError("终审模型版本不符")
        if response.get("status")!="completed":
            return (response.get("incomplete_details") or {}).get("reason") or "incomplete_response",trail,None
        outputs=[p["text"] for x in response["output"] for p in x.get("content",[]) if p["type"]=="output_text"]
        if len(outputs)!=1: raise ValueError("终审缺少唯一文本输出")
        answer=json.loads(outputs[0])
        validate(answer,body["text"]["format"]["schema"])
        return verdict(key,task,answer),trail,answer
    except (ValueError,TypeError,KeyError,IndexError,OSError,error.URLError) as exc:
        return "review_failed",trail,{"error":str(exc)}

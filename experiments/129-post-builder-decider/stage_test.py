import json

from stage import PREVIOUS, QUESTIONS, VERSION, api, inspect_packet, receipt_for


def test_receipt_requires_matching_request_and_model(tmp_path):
    item=next(p for p in sorted((PREVIOUS/"decider-receipts").glob("*.json")) if api.read(p)["status"]=="answered")
    row=api.read(item)
    receipt,origin=receipt_for(row["task_id"],row["request_sha256"],tmp_path)
    assert origin=="118" and receipt["response"]["model"]==VERSION
    assert receipt_for(row["task_id"],"bad",tmp_path)[0]["status"]=="not_attempted"
    row["response"]["model"]="another-model"
    (tmp_path/item.name).write_text(json.dumps(row))
    assert receipt_for(row["task_id"],row["request_sha256"],tmp_path)[0]["status"]=="invalid_receipt"


def test_truncated_packet_and_transport_failure_forward(tmp_path):
    old=next(api.read(p) for p in sorted((PREVIOUS/"decider-receipts").glob("*.json"))
             if api.read(p).get("response",{}).get("answers",{}).get("route",{}).get("choice")=="compliant")
    task="xcc116-"+"f"*24
    packet={"id":task,"receiver":"Unit","signature":"act()","entry":{"path":"S1","startLine":1,"endLine":3},
            "edges":[],"evidence":[],"coverage":{"incomplete":False,"truncated":False}}
    for truncated,route in [(False,"defer"),(True,"taint")]:
        packet["coverage"].update(truncated=truncated,incomplete=truncated)
        digest=api.digest(api.encoded(api.request(packet,QUESTIONS)))
        rec={**old,"task_id":task,"request_sha256":digest}
        (tmp_path/(task+".json")).write_text(json.dumps(rec))
        assert inspect_packet(packet,tmp_path)[1]["route"]==route
    rec.update(status="uncertain_transport")
    (tmp_path/(task+".json")).write_text(json.dumps(rec))
    assert inspect_packet(packet,tmp_path)[1]["route"]=="taint"

"""Build and grade two independent judgments on the 210 state packets."""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "210-pair-task-builder"
sys.path.insert(0, str(PARENT))
import pair_review as parent

OPTIONS = {"implementation": ["different", "equivalent", "unknown"],
           "applicability": ["applicable", "inapplicable", "unproven"]}


def obj(fields):
    return {"type":"object","properties":fields,"required":list(fields),"additionalProperties":False}


def enum(values):
    return {"type":"string","enum":values}


CITATION = obj({"side":enum(["A","B","context"]), "unit":{"type":"string"},"line":{"type":"integer"}})
SCHEMA = obj({key:obj({"status":enum(values),"reason":{"type":"string"},"missing":{"type":"string"},
                       "evidence":{"type":"array","items":CITATION}}) for key,values in OPTIONS.items()})


def verdict(implementation, applicability):
    if implementation == "different" and applicability == "applicable":
        return "confirmed"
    if implementation == "equivalent" or applicability == "inapplicable":
        return "refuted"
    return "unresolved"


def classify(packet, answer):
    positions=parent.lines(packet)
    if not isinstance(answer,dict) or set(answer)!=set(OPTIONS):
        raise ValueError("expected both judgments")
    for key,values in OPTIONS.items():
        item=answer[key]
        if not isinstance(item,dict) or set(item)!={"status","reason","missing","evidence"}:
            raise ValueError("invalid judgment fields")
        status=item["status"]
        if status not in values or not isinstance(item["reason"],str) or not item["reason"].strip():
            raise ValueError("missing reason or invalid status")
        uncertain=status==values[-1]
        if not isinstance(item["missing"],str) or (uncertain and not item["missing"].strip()):
            raise ValueError("unresolved issue requires a specific gap")
        evidence=item["evidence"]
        if not isinstance(evidence,list) or (not uncertain and not evidence):
            raise ValueError("determinate judgment needs source evidence")
        for c in evidence:
            if (not isinstance(c,dict) or set(c)!={"unit","line","side"} or not isinstance(c["unit"],str)
                    or type(c["line"]) is not int or (c["unit"],c["line"]) not in positions
                    or c["side"] not in ("A","B","context")):
                raise ValueError("invalid source anchor")
        if key=="implementation" and not uncertain and not {"A","B"} <= {c["side"] for c in evidence}:
            raise ValueError("implementation comparison needs evidence on both sides")
    imp,app=(answer[k]["status"] for k in OPTIONS)
    return {"implementation":imp,"applicability":app,"verdict":verdict(imp,app),"answer":answer}


def jobs():
    prompt=(HERE/"prompt.txt").read_text()
    for row,packet,_ in parent.materials():
        if row["arm"]=="state":
            body=parent.transport.encode(parent.transport.payload(packet,prompt,parent.old["CFG"],SCHEMA))
            yield row["pair"],packet,body


def main(action, selected):
    records=list(jobs())
    config=parent.read(PARENT/"manifest.json")
    manifest=dict(experiment=213,registry_version=config["registry_version"],registry_sha256=config["registry_sha256"],
                  source_manifest=config["source_manifest"],source_manifest_sha256=config["source_manifest_sha256"],
                  parent_manifest_sha256=parent.transport.digest(PARENT/"manifest.json"),
                  selection="210 state arm, 17 ordered pairs, unchanged frozen input JSON",
                  parent_packets_sha256=config["packet_sha256"],queue_sha256=config["queue_sha256"],
                  **parent.old["CFG"],prompt_sha256=parent.transport.digest(HERE/"prompt.txt"),
                  schema_sha256=parent.transport.sha(parent.transport.encode(SCHEMA)),
                  requests=[parent.transport.sha(body) for _,_,body in records],
                  budget="local preparation and receipt verification, no network submissions",
                  scoring="different AND applicable => confirmed; equivalent OR inapplicable => refuted; else unresolved. Report both axes.")
    path=HERE/"manifest.json"
    if action=="freeze" and not path.exists():
        parent.transport.write_once(path,manifest)
    assert parent.read(path)==manifest and len(set(manifest["requests"]))==len(records)==17
    if action=="request":
        sys.stdout.buffer.write(records[selected-1][2])
    elif action=="grade":
        # Read a local archived response from stdin, bound to its actual request SHA.
        record=json.load(sys.stdin)
        i=selected-1
        if record["request_sha256"] != manifest["requests"][i]:
            raise ValueError("receipt/request mismatch")
        attempt=record["attempts"][-1]
        if attempt["state"]!="received":
            raise ValueError("missing model response")
        raw=json.loads(attempt["raw_response"])
        if raw["status"]!="completed":
            raise ValueError("incomplete model response")
        result=classify(records[i][1],parent.transport.unpack(raw))
        print(json.dumps({"pair":selected,**result},ensure_ascii=False))
    else:
        print("17 two-criterion request hashes verified")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=["freeze","verify","request","grade"])
    cli.add_argument("--pair",type=int,choices=range(1,18))
    args=cli.parse_args()
    if args.action in ("request","grade") and args.pair is None:
        cli.error("--pair is required")
    main(args.action,args.pair)

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scanner import review
from scanner.instance_state import load_state
from scanner.source import read_project
from test_scanner import cli, receiver_response


SOURCE = """pragma solidity ^0.8.20;
contract Registry {
    mapping(uint => address) public locations;
}
contract StorageBase {address public owner;}
contract Reader is StorageBase {
    Registry public immutable registry;
    address public backup; uint public counter;
    constructor(Registry r) {registry = r;}
    function current() public returns(address) {
        require(msg.sender == owner);
        counter++;
        return registry.locations(7);
    }
    function lookup(uint id) public view returns(address) {return registry.locations(id);}
    modifier checked(address expected) {require(msg.sender==expected);_;}
    function checkedValue() external view checked(owner) returns(address) {return backup;}
    function settle() external returns(address) {require(msg.sender == owner); return current();}
}
"""

def sha(content):
    return hashlib.sha256(content).hexdigest()


class StateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "View.sol").write_text(SOURCE)
        (self.root / "deploy.txt").write_text("Local deployment configuration.")
        origin = dict(kind="deployment_script", path="deploy.txt", sha256=sha((self.root/"deploy.txt").read_bytes()))
        self.spec = dict(schema="scanner-instance-state/v1", scenario="normal", phase="after_deploy",
                         sources={"View.sol": sha(SOURCE.encode())},
                         instances={"reader":{"source":"View.sol","contract":"Reader"},
                                    "registry":{"source":"View.sol","contract":"Registry"},
                                    "account":{"account":True}, "proxy":{"code":"reader","evidence":"d"}},
                         evidence={"d":origin}, facts=[
                             dict(instance="reader", kind="immutable", member="registry", target="registry", evidence="d"),
                             dict(instance="reader", kind="storage", member="owner", target="account", evidence="d"),
                             dict(instance="registry", kind="getter", member="locations(uint256)", arguments=[7],
                                  target="account", evidence="d"),
                             dict(instance="proxy", kind="storage", member="backup", target="0x"+"0"*40, evidence="d")])
        self.path = self.root/"state.json"

    def load(self):
        self.path.write_text(json.dumps(self.spec))
        root, files, settings, _ = read_project(self.root,None)
        return load_state(self.path,root,files,settings)

    def test_exact_read_and_execution_context(self):
        state = self.load()
        def read(i,k,m,*args):
            return state.read(i,k,m,list(args))
        self.assertEqual(read("reader","storage","owner")["target"],"account")
        self.assertEqual(read("proxy","storage","owner")["status"],"unknown")
        self.assertEqual(read("proxy","storage","backup")["address"],"0x"+"0"*40)
        self.assertEqual(read("reader","storage","backup")["status"],"unknown")
        self.assertEqual(read("reader","immutable","registry")["target_code"]["contract"],"Registry")
        self.assertEqual(read("proxy","immutable","registry")["value_instance"],"reader")
        self.assertEqual(read("registry","getter","locations(uint256)","0x07")["target"],"account")
        self.assertEqual(read("registry","getter","locations(uint256)",8)["status"],"unknown")
        self.assertRaises(ValueError, read, "registry","getter","locations(uint256)",-1)
        args = ["state",self.root,"--instance-state",self.path]
        queries=self.root/"queries.json"
        queries.write_text(json.dumps([dict(instance="proxy",kind="storage",member="owner")]))
        result = cli(*args,"--queries",queries)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)["reads"][0]["status"],"unknown")
        self.spec["phase"]="before_transfer"
        self.spec["facts"].pop(1)
        earlier = self.load()
        self.assertEqual(earlier.addresses,state.addresses)
        self.assertEqual(earlier.read("reader","storage","owner")["status"],"unknown")

    def test_real_packets_scope_to_referenced_fields(self):
        state = self.load()
        def packet(name):
            line=next(i for i,s in enumerate(SOURCE.splitlines(),1) if "function "+name+"(" in s)
            return state.context(dict(path="View.sol",contract="Reader",entry=name,line=line))
        data=packet("settle")
        by_alias={i["storage_instance"]:i for i in data["instances"]}
        reads=by_alias["reader"]["reads"]
        self.assertEqual({r["member"] for r in reads},{"owner","registry","locations(uint256)"})
        self.assertEqual([r["target"] for r in reads if r["kind"]=="getter"],["account"])
        proxy = {r["member"]:r for r in by_alias["proxy"]["reads"]}
        self.assertEqual(proxy["owner"]["status"],"unknown")
        self.assertEqual(proxy["registry"]["value_instance"],"reader")
        dynamic=packet("lookup")
        r=next(r for i in dynamic["instances"] for r in i["reads"] if r["kind"]=="getter")
        self.assertEqual(r["reason"],"arguments_not_statically_known")
        checked=next(i for i in packet("checkedValue")["instances"] if i["storage_instance"]=="reader")
        self.assertEqual({r["member"] for r in checked["reads"]},{"owner","backup"})
        baseline=cli("scan",self.root,"--static-only","--output",self.root/"plain")
        result=cli("scan",self.root,"--instance-state",self.path,"--static-only","--output",self.root/"run")
        self.assertEqual(result.returncode,baseline.returncode,result.stderr)
        report=json.loads((self.root/"run/report.json").read_bytes())
        plain=json.loads((self.root/"plain/report.json").read_bytes())
        self.assertNotIn("instance_state",plain)
        self.assertEqual(len(report["detectors"]),11)
        self.assertEqual({k:v["candidates"] for k,v in plain["detectors"].items()},
                         {k:v["candidates"] for k,v in report["detectors"].items()})
        item,=report["detectors"]["A1"]["items"]
        self.assertEqual(item["task"]["instance_state"],item["decision"]["instance_state"])
        self.assertEqual(item["task"]["instance_state"],packet("current"))
        self.assertNotIn("deploy.txt",json.dumps(item["task"]["instance_state"]))
        self.assertNotEqual(item["review_task_id"],plain["detectors"]["A1"]["items"][0]["review_task_id"])
        captured = {}
        def observe(stage, body, cache, live):
            self.assertFalse(live)
            captured[stage] = body
            if stage == "decider":
                return receiver_response("concern"), {"status":"offline_test"}
            return None, {"status":"missing_receipt"}
        with patch.object(review, "ask", side_effect=observe):
            outcome, _, _ = review.review("A1",item,None,False)
        self.assertEqual(outcome,"missing_receipt")
        self.assertEqual(captured["decider"]["state"]["instance_state"],packet("current"))
        self.assertEqual(json.loads(captured["taint"]["input"])["instance_state"],packet("current"))

    def test_reject_unproven_or_conflicting_facts(self):
        self.spec["facts"].append(self.spec["facts"][1].copy())
        with self.assertRaisesRegex(ValueError,"冲突"):
            self.load()
        self.spec["facts"].pop()
        self.spec["facts"][0]["kind"]="storage"
        with self.assertRaisesRegex(ValueError,"唯一声明"):
            self.load()
        self.spec["facts"][0]["kind"]="immutable"
        self.spec["evidence"]["d"]["sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"指纹"):
            self.load()
        self.spec["sources"]["View.sol"]="0"*64
        with self.assertRaisesRegex(ValueError,"源码"):
            self.load()

    def test_historical_read_checks_packed_word_and_block(self):
        at = dict(chain_id=137, block_hash="0x"+"3"*64, position="block_end")
        real = "0x" + "a"*40
        slot = dict(instance="reader", slot="0x"+"0"*64, word="0x"+"00"*11+real[2:]+"ff",
                    fields=[dict(source_unit="View.sol",declaring_contract="StorageBase",name="owner",
                                 offset_bytes=1,type="address")])
        snapshot = dict(at=at,instances={"reader":dict(source_unit="View.sol",contract="Reader"),
                                         "account":{"address":real}}, storage=[slot])
        path = self.root/"snapshot.json"
        path.write_text(json.dumps(snapshot))
        self.spec["evidence"]["block"] = dict(kind="historical_state",path=path.name,sha256=sha(path.read_bytes()),**at)
        self.spec["facts"][1]["evidence"]="block"
        result=self.load().read("reader","storage","owner")
        self.assertEqual(result["status"],"known")
        self.assertNotEqual(result["address"],real)
        at.update(position="before_tx", transaction_hash="0x"+"4"*64)
        path.write_text(json.dumps(snapshot))
        self.spec["evidence"]["block"].update(**at, sha256=sha(path.read_bytes()))
        self.assertEqual(self.load().read("reader","storage","owner")["status"],"known")
        snapshot["storage"][0]["word"]="0x"+"0"*64
        path.write_text(json.dumps(snapshot))
        self.spec["evidence"]["block"]["sha256"]=sha(path.read_bytes())
        with self.assertRaisesRegex(ValueError,"读数"):
            self.load()
        self.spec["evidence"]["block"]["transaction_hash"]="0x"+"5"*64
        with self.assertRaisesRegex(ValueError,"时点"):
            self.load()

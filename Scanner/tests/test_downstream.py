"""Regression tests for binding the callee of the reviewed call, before review."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from scanner.evidence import SourceIndex, citations
from scanner.review import review
from scanner.__main__ import main
from test_scanner import cli


LIB = """pragma solidity ^0.8.20;
interface IBook { function record(address who) external; }
contract Ledger {
    mapping(address=>uint) public entries;
    address public registrar;
    modifier accepted() { require(msg.sender == registrar); _; }
    function record(address who) public virtual accepted { _record(who); }
    function record(uint count) external pure returns(uint) { return count; }
    function _record(address who) internal { entries[who]++; }
}
contract Book is Ledger {}
contract Spare { function record(address) external pure { } }
"""
HOST = """pragma solidity ^0.8.20;
import "./Book.sol";
contract Reader {
    IBook public book;
    uint public count;
    IBook public immutable fixedBook;
    constructor(){ fixedBook=IBook(address(new Book())); }
    function own() external { recordFor(msg.sender); }
    function recordFor(address who) public { book.record(who); }
    function ownFixed() external { fixedFor(msg.sender); }
    function fixedFor(address who) public { fixedBook.record(who); }
    function plain() external { local(); }
    function local() public { count++; }
}
"""
FORWARD = """pragma solidity ^0.8.20;
import "./Book.sol";
contract Directory {
    mapping(uint=>address) public at;
    mapping(uint=>mapping(uint=>address)) public pair;
}
contract Desk {
    Directory public immutable directory;
    address public destination;
    bool public enabled;
    constructor(Directory d){ directory=d; }
    function select(uint id, bytes calldata data) external { require(enabled); address target=directory.at(id); target.call(data); }
    function fixedKey(bytes calldata data) external { require(enabled); address target=directory.at(8); target.call(data); }
    function repeated(uint k, bytes calldata data) external { require(enabled); address target=directory.pair(k,k); target.call(data); }
    function unrelated(bytes calldata data) external { require(enabled); directory.at(7); destination.call(data); }
    function ambiguous(bool first, bytes calldata data) external {
        require(enabled);
        address target=first ? directory.at(7) : destination;
        target.call(data);
    }
    function overwritten(address value, bytes calldata data) external { require(enabled); destination=value; destination.call(data); }
    function move(address value) internal {destination=value;}
    function afterMove(address value, bytes calldata data) external {require(enabled); move(value); destination.call(data);}
}
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


class DownstreamTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        texts={"Book.sol":LIB, "Reader.sol":HOST, "Desk.sol":FORWARD}
        self.sources=[dict(path=name,text=text,sha256=digest(text.encode())) for name,text in texts.items()]
        for entry in self.sources:
            (self.root/entry["path"]).write_text(entry["text"])
        (self.root/"scope.txt").write_text("Reader.sol\nDesk.sol\n")
        (self.root/"conditions.txt").write_text("Local configuration")
        self.state=dict(schema="scanner-instance-state/v1",scenario="example",phase="after_setup",
                        sources={s["path"]:s["sha256"] for s in self.sources},
                        instances={alias:dict(source=path,contract=contract) for alias,path,contract in [
                            ("reader","Reader.sol","Reader"),("book","Book.sol","Book"),
                            ("desk","Desk.sol","Desk"),("directory","Desk.sol","Directory")]},
                        evidence={"setup":dict(kind="local_fixture",path="conditions.txt",sha256=digest(b"Local configuration"))},
                        facts=[dict(instance="reader",kind="storage",member="book",target="book",evidence="setup"),
                               dict(instance="desk",kind="immutable",member="directory",target="directory",evidence="setup"),
                               dict(instance="directory",kind="getter",member="at(uint256)",arguments=[7],target="book",evidence="setup"),
                               dict(instance="directory",kind="getter",member="pair(uint256,uint256)",arguments=[7,8],target="book",evidence="setup")])

    def scan(self, name, detector, state):
        args=["scan",self.root,"--audit-scope",self.root/"scope.txt","--static-only","--detectors",detector,"--output",self.root/name]
        if state:
            path=self.root/(name+".json")
            path.write_text(json.dumps(self.state))
            args += ["--instance-state",path]
        if detector == "C1":
            # Exercise the historical pre-review adapter directly; production C1 uses the graph.
            with patch("scanner.__main__.authorization.FAMILIES", ()), patch.object(sys, "argv", ["scanner", *map(str,args)]):
                self.assertIn(main(), (0,2))
        else:
            run=cli(*args)
            self.assertIn(run.returncode,(0,2),run.stderr)
        report=json.loads((self.root/name/"report.json").read_bytes())
        self.assertFalse(report["detectors"][detector]["issues"],report["detectors"][detector]["issues"])
        return {r["entry"].split("(")[0]:r for r in report["detectors"][detector]["items"]}

    def test_source_or_deployment_can_bind_the_same_body(self):
        bound=self.scan("bound","A1",True)
        plain=self.scan("plain","A1",False)
        self.assertEqual(set(bound),set(plain))
        self.assertEqual(plain["recordFor"]["status"],"incomplete_task_context")
        self.assertEqual(bound["recordFor"]["status"],"static_candidate")
        self.assertEqual(plain["fixedFor"]["status"],"static_candidate")
        self.assertNotIn("downstream",plain["local"])
        self.assertNotEqual(plain["recordFor"]["review_task_id"],bound["recordFor"]["review_task_id"])
        row=bound["recordFor"]
        self.assertEqual(row["decision"]["downstream"],row["task"]["downstream"])
        result=row["downstream"]["sites"][0]["outcomes"][0]
        self.assertEqual((result["target_code"]["contract"],result["methods"][0]["contract"]),("Book","Ledger"))
        for text in ("modifier accepted()", "entries[who]++"):
            self.assertIn(text,str(row["decision"]["downstream_documents"]))
            self.assertIn(text,str(row["task"]["documents"]))
        self.assertNotIn("contract Spare",str(row["task"]["documents"]))
        self.assertNotIn("function record(uint",str(row["task"]["documents"]))
        saved=next(line for d in row["task"]["documents"] for line in d["lines"] if "entries[who]++" in line)
        number=int(saved.split()[0])
        citation,=citations("A1",dict(row,answer={"source_lines":[number]}),SourceIndex(self.sources))
        self.assertEqual(citation["resolution"],"resolved")
        self.assertEqual(citation["locations"][0]["path"],"Book.sol")
        self.assertIn("entries[who]++",LIB.splitlines()[citation["locations"][0]["start_line"]-1])
        with patch("scanner.review.ask",side_effect=AssertionError("unexpected model request")):
            self.assertEqual(review("A1",plain["recordFor"],None,True)[0],"incomplete_task_context")

    def test_getter_must_feed_the_terminal_receiver_with_matching_arguments(self):
        rows=self.scan("lookup","C1",True)
        selected=rows["select"]
        outcome=selected["downstream"]["sites"][0]["outcomes"][0]
        self.assertEqual((outcome["status"],outcome["when"]["arguments"]),("conditional",["7"]))
        self.assertEqual(outcome["target_code"]["contract"],"Book")
        for name,code in (("fixedKey","missing_lookup_arguments"),("unrelated","missing_instance_binding"),
                          ("repeated","missing_lookup_arguments"),("ambiguous","missing_receiver_origin"),
                          ("overwritten","receiver_written_before_read"),("afterMove","receiver_written_before_read")):
            row=rows[name]
            self.assertEqual(row["status"],"incomplete_task_context")
            self.assertIn(code,str(row["stages"]))
            self.assertNotIn("entries[who]++",str(row["task"]["documents"]))
            with patch("scanner.review.ask",side_effect=AssertionError("unexpected model request")):
                self.assertEqual(review("C1",row,None,True)[0],"incomplete_task_context")

    def test_known_address_with_opaque_code_stays_pending(self):
        self.state["instances"]["book"]={"opaque":True}
        row=self.scan("opaque","A1",True)["recordFor"]
        self.assertEqual(row["status"],"incomplete_task_context")
        self.assertIn("missing_target_code",str(row["stages"]))
        self.assertNotIn("entries[who]++",str(row["task"]["documents"]))

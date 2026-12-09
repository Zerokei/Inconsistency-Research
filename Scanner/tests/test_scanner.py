"""Exercise the installed directory through the same CLI used for a local audit."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scanner import review
from scanner.source import load_audit_scope, read_project

PACKAGE = Path(__file__).resolve().parents[1]
BOOK = """pragma solidity ^0.8.20;
import "./Limits.sol";
contract FeeBook {
    address public immutable owner;
    uint256 public fee;
    constructor() { owner = msg.sender; }
    function settle() external {
        require(msg.sender == owner);
        update();
    }
    function update() public {
        require(msg.sender == owner);
        fee = Limits.cap();
    }
}
"""
LIMITS = """pragma solidity ^0.8.20;
library Limits { function cap() internal pure returns(uint) { return 5; } }
"""


def receiver_input():
    site = {"path": "source-0001.sol", "startLine": 1, "endLine": 1}
    fragment = {**site, "source": "function read() external view {}"}
    coverage = {"incomplete": False, "truncated": False,
                "edges": {"included": 1, "total": 1}, "ancestors": {"included": 0, "total": 0},
                "dependencies": {"included": 0, "total": 0},
                "locations": {"partial": 0, "omitted": 0, "unavailable": 0}}
    return {"task": {"coverage": coverage, "entry": site, "edges": [{"site": site}], "evidence": [fragment]},
            "decision": {"context_incomplete": False, "production_calls": [{"site": site}], "source_fragments": [fragment]}}


def receiver_response(choice):
    options = ("compliant", "out_of_scope", "concern", "insufficient")
    return {"model": review.DEC_VERSION, "usage": dict(input_tokens=1, output_tokens=1, cost=0),
            "answers": {"route": {"type": "choice", "choice": choice,
                                  "probabilities": {v: int(v == choice) for v in options}}}}


def cli(*arguments):
    return subprocess.run([sys.executable, "-m", "scanner", *map(str,arguments)],
                          cwd=PACKAGE, capture_output=True, text=True, timeout=120)


class ScannerCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.project = cls.root / "contracts"
        cls.project.mkdir()
        (cls.project / "FeeBook.sol").write_text(BOOK)
        (cls.project / "Limits.sol").write_text(LIMITS)
        tests = cls.project / "tests"
        tests.mkdir()
        (tests / "Ignored.sol").write_text("intentionally invalid")
        result = cli("scan", cls.project, "--static-only", "--output", cls.root / "all")
        if result.returncode:
            raise AssertionError((result.stderr, (cls.root / "all/report.md").read_text()))
        cls.all = json.loads((cls.root / "all/report.json").read_bytes())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_catalog_and_combined_static_run(self):
        listing = cli("list")
        ids = [line.split()[0] for line in listing.stdout.splitlines()]
        self.assertEqual(ids, list(self.all["detectors"]))
        self.assertEqual(ids, ["A1","A2","A3","B2","B3","C1","C2","D1","E1","E2","E3"])
        self.assertEqual(self.all["run_config"]["taint_max_output_tokens"], 20_000)
        self.assertEqual(self.all["run_config"]["taint_budget_policy"], "unified")
        self.assertEqual({s["path"] for s in self.all["sources"]}, {"FeeBook.sol", "Limits.sol"})
        self.assertEqual(next(s for s in self.all["sources"] if s["path"]=="FeeBook.sol")["sha256"],
                         hashlib.sha256(BOOK.encode()).hexdigest())
        for row in self.all["detectors"].values():
            self.assertEqual((row["findings"], row["status"]), (0, "static_only"))
        item, = self.all["detectors"]["A1"]["items"]
        self.assertIn("function update()", BOOK.splitlines()[item["line"]-1])
        self.assertIn("FeeBook.sol", (self.root / "all/report.md").read_text())

    def test_subset_and_file_input_match_combined_run(self):
        folder = self.root / "subset"
        result = cli("scan", self.project, "--detectors", "A3,A2,A1", "--static-only", "--output", folder)
        self.assertEqual(result.returncode, 0, result.stderr)
        actual=json.loads((folder / "report.json").read_bytes())["detectors"]
        self.assertEqual(actual, {k:self.all["detectors"][k] for k in actual})
        folder = self.root / "file"
        result = cli("scan", self.project/"FeeBook.sol", "--detectors", "A1", "--output", folder)
        self.assertEqual(result.returncode, 2)
        report=json.loads((folder / "report.json").read_bytes())
        self.assertEqual(report["detectors"]["A1"]["statuses"], {"missing_receipt":1})
        self.assertEqual({s["path"]:s["role"] for s in report["sources"]},
                         {"FeeBook.sol":"production","Limits.sol":"dependency"})

    def test_missing_import_retains_disconnected_source(self):
        source=self.root / "partial"
        source.mkdir()
        (source/"Good.sol").write_text(LIMITS)
        (source/"Broken.sol").write_text('pragma solidity ^0.8.20; import "./Absent.sol"; contract Broken {}')
        folder=self.root / "partial-result"
        self.assertEqual(cli("scan",source,"--detectors","E1,D1","--static-only","--output",folder).returncode,2)
        report=json.loads((folder/"report.json").read_bytes())
        self.assertIn("Good.sol",report["compiled"])
        self.assertEqual(report["detectors"]["E1"]["status"],"incomplete")
        d1 = report["detectors"]["D1"]
        self.assertEqual(d1["frontend_status"], "partial")
        self.assertEqual(d1["status"], "incomplete")
        self.assertEqual(d1["review_status"], "not_requested")
        self.assertTrue(report["diagnostics"])

    def test_duplicate_files_share_a_review_task(self):
        project=self.root/"copies"
        project.mkdir()
        (project/"Limits.sol").write_text(LIMITS)
        for path in ("One.sol","Two.sol"):
            (project/path).write_text(BOOK)
        output=self.root/"copy-report"
        result=cli("scan",project,"--detectors","A1","--static-only","--output",output)
        self.assertEqual(result.returncode,0,result.stderr)
        report=json.loads((output/"report.json").read_bytes())
        self.assertEqual(report["schema"],"scanner-run/v2")
        self.assertEqual(report["counts"],{"source_locations":2,"unique_review_tasks":1,
                         "confirmed_tasks":0,"unfinished_review_tasks":0})
        a1=report["detectors"]["A1"]
        self.assertEqual(report["counts"],a1["counts"])
        self.assertEqual(a1["candidates"],2)
        self.assertEqual(len({i["review_task_id"] for i in a1["items"]}),1)

    def test_scoped_remapping_and_path_boundary(self):
        source=self.root / "scoped"
        source.mkdir()
        (source/"Book.sol").write_text(BOOK.replace("./Limits.sol","@util/Limits.sol"))
        vendor=source/"vendor"
        vendor.mkdir()
        (vendor/"Limits.sol").write_text(LIMITS)
        cfg=self.root / "scope.json"
        cfg.write_text(json.dumps({"production":["Book.sol"],"dependencies":["vendor/Limits.sol"],
                                   "remappings":["@util/=vendor/"],"contracts":{"Book.sol":["FeeBook"]}}))
        folder=self.root/"scoped-run"
        result=cli("scan",source,"--config",cfg,"--detectors","A1","--static-only","--output",folder)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads((folder/"report.json").read_bytes())["detectors"]["A1"]["candidates"],1)
        cfg.write_text(json.dumps({"production":["../contracts/FeeBook.sol"]}))
        with self.assertRaises(ValueError):
            read_project(source,cfg)

    def test_output_reuse_and_unknown_name(self):
        before=(self.root/"all/report.json").read_bytes()
        self.assertEqual(cli("scan",self.project,"--output",self.root/"all").returncode,2)
        self.assertEqual(before,(self.root/"all/report.json").read_bytes())
        self.assertEqual(cli("scan",self.project,"--detectors","Z9","--output",self.root/"unknown").returncode,2)
        conflict = cli("scan", self.project, "--live", "--replay-frozen", "--output", self.root/"conflict")
        self.assertEqual(conflict.returncode, 2)
        self.assertFalse((self.root/"conflict").exists())

    def test_file_scope_inherited_entries_and_overrides(self):
        project = self.root / "inherited"
        for sub in ("src/tests", "deps"):
            (project/sub).mkdir(parents=True)
        (project/"deps/Roles.sol").write_text("""pragma solidity ^0.8.20;
abstract contract Roles {
    address internal admin;
    function setRole(address who) public virtual { admin = who; }
    function setRole() public { admin = msg.sender; }
}
contract Sibling is Roles {
    function unrelated() public { admin = msg.sender; }
}
""")
        (project/"src/Hosts.sol").write_text("""pragma solidity ^0.8.20;
import "@deps/Roles.sol";
contract First is Roles {
    uint n;
    function work() public { require(msg.sender == admin); n++; }
}
contract Second is First {
    function setRole(address who) public override { require(msg.sender == admin); admin = who; }
}
""")
        (project/"src/tests/Mock.sol").write_text("invalid")
        scope = project/"scope.txt"
        scope.write_text("# contest scope\n./src\n")
        build = project/"build.json"
        build.write_text(json.dumps({"remappings":["@deps/=deps/"]}))
        out = self.root/"inherited-run"
        result = cli("scan",project,"--audit-scope",scope,"--config",build,"--detectors","B2","--static-only","--output",out)
        self.assertEqual(result.returncode,0,result.stderr)
        report = json.loads((out/"report.json").read_bytes())
        self.assertEqual({f["path"]:f["role"] for f in report["sources"]},
                         {"src/Hosts.sol":"production","deps/Roles.sol":"dependency"})
        self.assertEqual(report["run_config"]["source_selection"],
                         {"kind":"audit_scope","paths":["./src"],"sha256":hashlib.sha256(scope.read_bytes()).hexdigest()})
        items = report["detectors"]["B2"]["items"]
        self.assertCountEqual([(i["contract"], i["path"], i["line"]) for i in items],
                              [("First","deps/Roles.sol",4),("First","deps/Roles.sol",5),("Second","deps/Roles.sol",5)])
        self.assertTrue(all(i["evidence"][0]["declaringContract"]=="Roles" for i in items))

    def test_audit_scope_rejects_ambiguous_or_missing_targets(self):
        root = self.project
        scope, cfg = self.root/"selection.txt", self.root/"selection.json"
        for paths, config in [("FeeBook.sol", {"contracts":{"FeeBook.sol":["FeeBook"]}}),
                              ("FeeBook.sol", {"production":["FeeBook.sol"]}),
                              ("FeeBook.sol", {"dependencies":["FeeBook.sol"]}),
                              ("tests", {}), ("tests/Ignored.sol", {}), ("", {}),
                              ("FeeBook.sol\nAbsent.sol", {}), ("../outside", {})]:
            with self.subTest(paths=paths, config=config):
                scope.write_text(paths)
                cfg.write_text(json.dumps(config))
                with self.assertRaises((ValueError, FileNotFoundError)):
                    read_project(root,cfg,load_audit_scope(scope))


class ReceiptChecks(unittest.TestCase):
    def test_frozen_budget_cannot_be_sent_live(self):
        task = {"task": {}, "decision": {}}
        with patch.object(review.request, "build_opener") as mock:
            with self.assertRaises(ValueError):
                review.review("A1", task, cache=None, live=True, replay_frozen=True)
            with self.assertRaises(ValueError):
                review.ask("taint", {"model":"gpt-6-luna","max_output_tokens":4_000}, cache=None, live=True)
            mock.assert_not_called()

    def test_unified_budget_across_all_taint_profiles(self):
        detectors = json.loads((PACKAGE / "scanner/catalog.json").read_bytes())
        profiles = [(d["id"], d["id"]) for d in detectors] + [("A3", "A3_V1")]
        response = {"model":"gpt-6-luna", "status":"incomplete", "incomplete_details":{"reason":"max_output_tokens"}}
        for key, profile in profiles:
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as temp:
                item = {"task":{"parameters":[{"id":"p"}]}, "instructions":"test",
                        "evidence":{"branch":"v1" if profile=="A3_V1" else "holder_policy"}}
                cache = Path(temp)
                if key == "A2":
                    item.update(receiver_input())
                    decider = dict(model=review.DEC_MODEL, state=item["decision"], questions=review.load("decider-118.json"))
                    raw = review.request_bytes("decider", decider)
                    receipt = {"request_sha256": hashlib.sha256(raw).hexdigest(), "response": receiver_response("concern")}
                    for destination in (cache, cache / "archived"):
                        review.import_receipt(destination, raw, receipt)
                with patch.dict("os.environ", {"OPENAI_API_KEY":"test"}), patch.object(review.request, "build_opener") as mock:
                    mock.return_value.open.return_value = io.BytesIO(json.dumps(response).encode())
                    status, trace, _ = review.review(key, item, cache, live=True)
                    self.assertEqual(status, "max_output_tokens")
                    request = mock.return_value.open.call_args.args[0]
                    body = json.loads(request.data)
                    self.assertEqual(body["max_output_tokens"], 20_000)
                    self.assertEqual(trace[-1]["max_output_tokens"], 20_000)
                    self.assertEqual(trace[-1]["request_sha256"], hashlib.sha256(request.data).hexdigest())
                self.assertEqual(review.review(key, item, cache, live=False)[1][-1]["source"], "cache")

                old_cap = review.load(profile + ".json")["max_output_tokens"]
                body["max_output_tokens"] = old_cap
                frozen_wire = review.request_bytes("taint", body)
                frozen_sha = hashlib.sha256(frozen_wire).hexdigest()
                if old_cap != 20_000:
                    frozen_status, _, _ = review.review(key, item, cache, live=False, replay_frozen=True)
                    self.assertEqual(frozen_status, "missing_receipt")
                frozen_cache = cache / "archived"
                review.import_receipt(frozen_cache, frozen_wire, {"request_sha256":frozen_sha, "response":response})
                _, stages, _ = review.review(key, item, frozen_cache, live=False, replay_frozen=True)
                self.assertEqual((stages[-1]["source"], stages[-1]["request_sha256"]), ("cache", frozen_sha))
                if old_cap != 20_000:
                    self.assertEqual(review.review(key, item, frozen_cache, live=False)[0], "missing_receipt")

    def test_only_identical_wire_requests_replay(self):
        body={"model":"gpt-6-luna","input":"local unit test","max_output_tokens":20_000}
        raw=review.request_bytes("taint",body)
        record={"request_sha256":hashlib.sha256(raw).hexdigest(),"response":{"status":"completed"}}
        with tempfile.TemporaryDirectory() as temp:
            cache=Path(temp)
            with self.assertRaises(ValueError):
                review.import_receipt(cache,raw+b" ",record)
            entry=review.import_receipt(cache,raw,record)
            result,log=review.ask("taint",body,cache,False)
            self.assertEqual((result,log["source"]),(record["response"],"cache"))
            self.assertEqual(review.ask("taint",dict(reversed(list(body.items()))),cache,False)[1]["status"],"missing_receipt")
            data=json.loads(entry.read_bytes())
            data["wire_sha256"]="invalid"
            entry.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                review.ask("taint",body,cache,False)

    def test_uncertain_provider_response_is_not_resubmitted(self):
        body={"model":"gpt-6-luna","input":"test","max_output_tokens":20_000}
        with tempfile.TemporaryDirectory() as temp, patch.dict("os.environ",{"OPENAI_API_KEY":"test"}), \
                patch.object(review.request,"build_opener") as mock:
            mock.return_value.open.side_effect=TimeoutError("timeout")
            first=review.ask("taint",body,Path(temp),True)
            second=review.ask("taint",body,Path(temp),True)
            self.assertEqual((first[1]["status"],second[1]["status"]),("transport_unknown","awaiting_receipt"))
            self.assertEqual(mock.return_value.open.call_count,1)

import hashlib
import json
from contextlib import redirect_stdout
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scanner import __main__ as cli
from scanner.evidence import SourceIndex, citations
from scanner.reporting import completion, entry_locations, measures, task_id
from scanner.review import verdict


def source(path, text):
    return {"path":path, "sha256":hashlib.sha256(text.encode()).hexdigest(), "text":text}


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.a = source("src/A.sol", "first\nsecond\nthird\n")
        self.b = source("lib/B.sol", "alpha\nbeta\ngamma\n")
        self.index = SourceIndex([self.a, self.b])

    def test_counts_distinguish_locations_tasks_and_confirmations(self):
        task = {"documents":["identical neutral packet"]}
        a = {"entry":"run", "path":self.a["path"], "line":2, "task":task, "status":"confirmed"}
        b = {**a, "path":self.b["path"]}
        for item in [a, b]:
            item["review_task_id"] = task_id("A1", item)
            item["entry_locations"] = entry_locations("A1", item, self.index)
            item["review_completion"] = {"status":"complete"}
        alias = {**a, "entry_locations":[{**a["entry_locations"][0], "entry":"run()"}]}
        self.assertEqual(measures([a,b,alias]), {"source_locations":2,"unique_review_tasks":1,
                        "confirmed_tasks":1,"unfinished_review_tasks":0})

    def test_same_line_in_two_documents_is_ambiguous(self):
        docs = [{"file":s["sha256"][:10],"lines":["2 some code"]} for s in [self.a,self.b]]
        item = {"task":{"documents":docs}, "answer":{"source_lines":[2]}, "status":"confirmed"}
        ref, = citations("B2", item, self.index)
        self.assertEqual(ref["resolution"], "ambiguous")
        self.assertEqual({(s["path"],s["sha256"],s["start_line"],s["end_line"]) for s in ref["locations"]},
                         {(s["path"],s["sha256"],2,2) for s in [self.a,self.b]})

    def test_file_aliases_snippet_ranges_and_offset_lines(self):
        case = {"source_aliases":{"unit1":self.a["path"],"u002":self.b["path"],"source-0002.sol":self.b["path"]},
                "status":"confirmed"}
        examples = [
            ("D1", {"source":[{"id":"s1","file":"unit1","lines":[1,3]}]}, {"evidence_ids":["s1"]}, self.a, 1, 3),
            ("A2", {"evidence":[{"id":"p1","path":"source-0002.sol","startLine":1,"endLine":2}]},
             {"effects":[{"effect":"call","evidence_ids":["p1"]}]}, self.b, 1, 2),
            ("A3", {}, {"implementation":{"evidence":[{"unit":"u002","line":3,"side":"B"}]},
                        "reportability":{"evidence":[]}}, self.b, 3, 3),
        ]
        for key, task, answer, src, first, last in examples:
            with self.subTest(key=key):
                ref, = citations(key,{**case,"task":task,"answer":answer},self.index)
                self.assertEqual(ref["resolution"],"resolved")
                self.assertEqual(ref["locations"],[{"path":src["path"],"sha256":src["sha256"],
                                                     "start_line":first,"end_line":last}])
        item = {**case,"task":{"documents":[{"file":self.b["sha256"][:12],"lines":["7 beta"]}]},
                "answer":{"source_lines":[7]},"document_line_map":[{"path":self.b["path"],"first_line":6,"last_line":9}]}
        loc, = citations("B3",item,self.index)[0]["locations"]
        self.assertEqual((loc["path"],loc["start_line"]),(self.b["path"],2))

    def test_confirmation_preserves_outstanding_subdecisions(self):
        file = self.a["sha256"][:10]
        params = [{"id":p,"address":"a","file":file,"sites":[{"line":2,"observations":[]}],"sequence_context":[]}
                  for p in ("p1","p2")]
        task = {"documents":[{"file":file,"lines":["2 second"]}],"parameters":params}
        answer = {"decisions":[{"id":"p1","verdict":"confirmed","reason":"review","source_refs":[{"file":file,"line":2}]}]}
        item = {"task":task,"answer":answer,"status":verdict("C2",task,answer)}
        self.assertEqual(item["status"],"confirmed")
        self.assertEqual(completion("C2",item),{"status":"partial","remaining":[{"id":"p2","reason":"missing_or_invalid"}]})
        self.assertEqual(citations("C2",item,self.index)[0]["resolution"],"resolved")
        with TemporaryDirectory() as temp:
            root = Path(temp)
            file = root / "A.sol"
            file.write_text(self.a["text"])
            args = SimpleNamespace(project=file, output=root / "run", detectors="C2", config=None, scope_id=None, audit_scope=None,
                                   audit_fixture=[], pair_solc_js=[], solc_js=None, cache=None, live=False,
                                   static_only=False, replay_frozen=True)
            candidate = {"path":"A.sol","line":2,"entry":"entry","contract":"A","evidence":{},"task":task}
            engine = {"compiler":"test","compiled":["A.sol"],"primary_frontend":[{"path":"A.sol","mode":"typed"}],
                      "diagnostics":[],"results":{"C2":{"rows":[candidate],"issues":[]}}}
            with patch.object(cli.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout=json.dumps(engine))), \
                    patch.object(cli,"attach",return_value=True), patch.object(cli,"review",return_value=("confirmed",[],answer)), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(cli.scan(args),2)
            report = json.loads((args.output/"report.json").read_bytes())
            result = report["detectors"]["C2"]
            self.assertEqual((result["analysis_status"],result["review_status"],result["status"]),
                             ("complete","incomplete","incomplete"))
            self.assertEqual((report["counts"]["confirmed_tasks"],report["counts"]["unfinished_review_tasks"]), (1,1))
            text = (args.output/"report.md").read_text()
            self.assertIn("p2",text)
            self.assertIn("../A.sol#L2",text)
        for key, task, answer in [
                ("A2", {}, {"effects":[{"effect":"e","verdict":"unresolved"}]}),
                ("A3", {}, {"implementation":{"status":"unknown"},"reportability":{"status":"report"}})]:
            self.assertEqual(completion(key,dict(task=task,answer=answer,status="confirmed"))["status"],"partial")

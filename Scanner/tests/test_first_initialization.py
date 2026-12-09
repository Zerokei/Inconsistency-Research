"""B3 must retain an otherwise identical writer whenever the first-call proof breaks."""
import json
from pathlib import Path
import tempfile
import unittest

from test_scanner import cli


BASE = """pragma solidity ^0.8.20;
interface IFeed { function read() external view returns (uint); }
abstract contract Book {
    IFeed internal feed;
    bool internal initialized;
    function quote() public view returns (uint) { return feed.read(); }
    function setFeed(IFeed next) public { feed = next; }
}
"""


class FirstInitializationTest(unittest.TestCase):
    def test_new_and_replay_routes(self):
        cases = {
            "Locked": "function init(IFeed next) public { require(!initialized); initialized = true; feed = next; }",
            "WithReset": """function init(IFeed next) public { require(!initialized); initialized = true; feed = next; }
                            function clear() internal { delete initialized; }""",
            "Repeatable": "function init(IFeed next) public { feed = next; }",
            "ModifierNameOnly": """modifier initializer() { _; }
                            function initialize(IFeed next) public initializer { feed = next; }""",
            "Mixed": """function init(IFeed next) public {
                            if (!initialized) { initialized = true; } feed = next;
                        }""",
            "ProxyContext": """fallback() external { feed.read(); }
                            function init(IFeed next) public { require(!initialized); initialized = true; feed = next; }""",
            "LateLock": """function init(IFeed next) public {
                            require(!initialized); feed = next; initialized = true;
                        }""",
            "ExternalBeforeLock": """function initialize(IFeed next) public {
                            require(!initialized); this.quote(); feed = next; initialized = true;
                        }""",
            "Guarded": """modifier once() { require(!initialized); initialized = true; _; }
                            function initialize(IFeed next) public once { feed = next; }""",
            "CustomName": """modifier initializer() { require(!initialized); initialized = true; _; }
                            function initialize() public initializer { }
                            function bootstrap(IFeed next) public initializer { feed = next; }""",
            "LaterBusinessAction": """function configureOnce(IFeed next) public {
                            require(!initialized); initialized = true; feed = next;
                        }""",
        }
        with tempfile.TemporaryDirectory() as name:
            base = Path(name)
            source = base / "Books.sol"
            source.write_text(BASE + "\n".join(f"contract {key} is Book {{\n{code}\n}}" for key,code in cases.items()))
            def scan(folder, *options):
                path = base / folder
                proc = cli("scan",source,"--output",path,"--detectors","B3",*options)
                self.assertIn(proc.returncode,(0,2),proc.stderr)
                return json.loads((path / "report.json").read_bytes())["detectors"]["B3"]["items"]
            rows = scan("new","--static-only")
            entries = {r["contract"]:r for r in rows if r["entry"] in {"init","initialize","bootstrap","configureOnce"}}
            self.assertEqual(set(entries), set(cases))
            self.assertEqual({k for k,r in entries.items() if r["status"] == "filtered_first_initialization"},
                             {"Locked","Guarded","LateLock","CustomName"})
            for key in ("Locked","Guarded"):
                r = entries[key]
                self.assertIsNone(r["review_task_id"])
                self.assertEqual(r["review_completion"]["status"], "not_required")
                self.assertEqual(r["initialization_proof"]["guard"]["path"], source.name)
            self.assertTrue(all(r["review_task_id"] for r in rows if r["entry"] == "setFeed"))
            frozen = scan("frozen","--replay-frozen")
            self.assertTrue(any(r["entry"] == "init" and r["review_task_id"] for r in frozen))
            self.assertFalse(any(r.get("initialization_proof") for r in frozen))


if __name__ == "__main__":
    unittest.main()

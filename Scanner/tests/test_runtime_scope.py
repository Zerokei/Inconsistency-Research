import json
from pathlib import Path
import tempfile
import unittest

from test_scanner import cli


class RuntimeScopeTest(unittest.TestCase):
    def test_constructor_resolves_import_alias_and_skips_siblings_and_mocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"lib").mkdir()
            (root/"mocks").mkdir()
            (root/"mocks/MockUnit.sol").write_text("pragma solidity ^0.8.20; contract MockUnit {}")
            (root/"lib/Children.sol").write_text(
                "pragma solidity ^0.8.20;\ncontract Item {}\ncontract Spare {}\n")
            (root/"Factory.sol").write_text(
                'pragma solidity ^0.8.20;\nimport {Item as Child, Spare} from "./lib/Children.sol";\n'
                'import "./mocks/MockUnit.sol";\ncontract Factory {\n'
                'constructor(){new Child(); new MockUnit();}\n'
                'function later() external {new Spare();}\n}\n')
            (root/"scope.txt").write_text("Factory.sol\n")
            result = cli("deployment-scope",root,"--audit-scope",root/"scope.txt","--output",root/"prepared")
            self.assertEqual(result.returncode,0,result.stderr)
            prepared = root/"prepared"
            self.assertEqual((prepared/"scope.txt").read_text().splitlines(),["Factory.sol","lib/Children.sol"])
            masked=json.loads((prepared/"build.json").read_bytes())["dependency_only_sections"]
            self.assertEqual([m["contracts"] for m in masked["lib/Children.sol"]],[["Spare"]])
            edges=json.loads((prepared/"provenance.json").read_bytes())["edges"]
            self.assertEqual({(r["child"]["name"],r["excluded"]) for r in edges},{("Item",False),("MockUnit",True)})

    def test_broken_sibling_and_virtual_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"Base.sol").write_text(
                "pragma solidity ^0.8.20;\nabstract contract Base { uint public x;\n"
                "function enter() external { step(); }\nfunction step() public virtual { x=1; }\n}\n")
            (root/"Good.sol").write_text(
                'pragma solidity ^0.8.20; import "./Base.sol";\ncontract Good is Base {}\n'
                'contract Own is Base {function step() public override {x=2;}}\n')
            (root/"Broken.sol").write_text(
                'pragma solidity ^0.8.20; import "./Base.sol"; import "./Absent.sol"; contract Broken is Base {}')
            (root/"scope.txt").write_text("Good.sol\nBroken.sol\n")
            result=cli("scan",root,"--audit-scope",root/"scope.txt","--detectors","A1,E1","--static-only","--output",root/"run")
            self.assertEqual(result.returncode,2)
            report=json.loads((root/"run/report.json").read_bytes())
            modes={u["path"]:u["mode"] for u in report["primary_frontend"]}
            self.assertEqual(modes["Good.sol"],"typed")
            self.assertNotEqual(modes["Broken.sol"],"typed")
            rows={(r["contract"],r["path"],r["entry"]) for r in report["detectors"]["A1"]["items"]}
            self.assertIn(("Good","Base.sol","step"),rows)
            self.assertIn(("Own","Good.sol","step"),rows)
            self.assertNotIn(("Own","Base.sol","step"),rows)
            self.assertFalse(any(host=="Base" for host,_,_ in rows))

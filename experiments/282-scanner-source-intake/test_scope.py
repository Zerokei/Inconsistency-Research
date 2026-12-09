import json
from pathlib import Path
import subprocess
import unittest
from tempfile import TemporaryDirectory

from inputs import HERE, ROOT, checked_sources, digest, make_job, read_project, target_names, unit_name, write_project
from source_target_scope import sections


class TargetScope(unittest.TestCase):
    def test_flattened_test_and_dependency_roles(self):
        text = (b"// File: contracts/tests/Fixture.sol\npragma solidity ^0.8.0;\ncontract Fixture {}\n"
                b"// File: src/Pool.sol\ncontract Pool {}\n")
        path = "datasets/test_cases/example/buggy/Pool.sol"
        with self.assertRaisesRegex(ValueError, "lack a target role"):
            target_names("Pool.sol", path, text, {}, None)
        role = {"schema_version":1, "source_sha256":digest(text), "dependency_only_sections":[sections(text)[0]]}
        names, dep_sections, _ = target_names("Pool.sol", path, text, {"target_scope":role}, None)
        self.assertEqual(names, ["Pool"])
        self.assertEqual(dep_sections[0]["contracts"], ["Fixture"])

    def test_auxiliary_cannot_enter_production_by_name_or_allowlist(self):
        raw = b"pragma solidity ^0.8.0; contract MockOracle {}"
        self.assertFalse(target_names("Oracle.sol","a/buggy/Oracle.sol",raw,{},["MockOracle"])[0])
        raw = b"pragma solidity ^0.8.0; contract Helper {}"
        for directory in ("mock", "mocks", "test", "tests", "examples", "node_modules"):
            with self.subTest(directory):
                self.assertFalse(target_names(directory+"/Helper.sol","a/buggy/Helper.sol",raw,{},["Helper"])[0])
        for bad in ("../x.sol", "/x.sol","a/../x.sol","x\\y.sol"):
            with self.assertRaises(ValueError):
                unit_name(bad)

    def test_compiled_roles_match_scanner(self):
        with TemporaryDirectory() as directory:
            dst=Path(directory)
            sources = {"Core.sol":b'pragma solidity ^0.8.0; import "./test/Helper.sol"; contract Core is Helper {}',
                       "test/Helper.sol":b'pragma solidity ^0.8.0; contract Helper {} contract MockPool {}'}
            config = {"production":["Core.sol"], "dependencies":["test/Helper.sol"], "contracts":{"Core.sol":["Core"]}}
            project=write_project(dst, {"config":config}, sources)
            _, files, settings, _ = read_project(project,dst/"scope.json")
            payload = [{"id":"fixture","compiler":"0.8.25","sources":files,"settings":settings}]
            run=subprocess.run(["node",str(HERE/"check.cjs")],input=json.dumps(payload),text=True,
                               capture_output=True,check=True,cwd=ROOT)
            result=json.loads(run.stdout)
            self.assertEqual(result["status"], "ready")
            self.assertEqual(result["production"], {"Core.sol":["Core"]})
            self.assertEqual(result["typed_source_count"], 2)


if __name__ == "__main__":
    unittest.main()

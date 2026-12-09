import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scanner import project_scope
from scanner.source import digest, import_graph, load_audit_scope, read_project
from test_scanner import cli


class ProjectScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def member(self, name, files, targets, config=None, role="production"):
        root = self.root / name
        root.mkdir()
        for path, text in files.items():
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(text.encode())
        scope, build = root / "scope.txt", root / "build.json"
        scope.write_text("".join(p + "\n" for p in targets))
        build.write_text(json.dumps(config or {}))
        _, sources, _, pin = read_project(root, build, load_audit_scope(scope))
        return dict(id=name, root=name, scope=f"{name}/scope.txt", config=f"{name}/build.json",
                    config_sha256=pin, compiler="0.8.25", role=role,
                    sources={s["path"]: s["sha256"] for s in sources})

    def export(self, members, output="audit"):
        path = self.root / "snapshot.json"
        path.write_text(json.dumps({"schema": "scanner-project-scope/v1", "project": "sample", "builds": members}))
        return project_scope.prepare(path, self.root / output)

    def test_roles_masks_shared_bytes_and_dependency_only_build(self):
        code = "pragma solidity ^0.8.0;\ncontract Left {}\ncontract Right {}\ncontract Spare {}\n"
        def mask(start, end):
            return {"start_line": start, "end_line": end, "sha256": digest(code.encode())}
        configs = [{"dependency_only_sections": {"Units.sol": [mask(3, 4)]}},
                   {"dependency_only_sections": {"Units.sol": [mask(2, 2), mask(4, 4)]}}]
        left, right = [self.member(n, {"Units.sol": code}, ["Units.sol"], conf)
                       for n, conf in zip(("a", "b"), configs)]
        extra = self.member("c", {"Other.sol": "contract Other {}"}, ["Other.sol"], role="dependency")
        result = self.export([right, left, extra])
        self.assertFalse(result["qualified_paths"])
        self.assertEqual(result["production"], ["Units.sol"])
        self.assertEqual(result["dependencies"], ["Other.sol"])
        config = json.loads((self.root / "audit/build.json").read_bytes())
        self.assertEqual(config["dependency_only_sections"]["Units.sol"], [mask(4, 4)])
        self.assertEqual((self.root / "audit/project/Units.sol").read_bytes(), code.encode())
        with self.assertRaises(FileExistsError):
            self.export([right, left, extra])

    def test_conflicting_names_resolve_to_their_original_build_in_solc_and_scanner(self):
        members = []
        for name, symbol in (("a", "Left"), ("b", "Right")):
            files = {"src/Main.sol": f'pragma solidity ^0.8.0; import "shared/Base.sol"; contract {symbol} is {symbol}Base {{}}',
                     "lib/Base.sol": f"pragma solidity ^0.8.0; contract {symbol}Base {{}}"}
            members.append(self.member(name, files, ["src/Main.sol"], {"remappings": ["shared/=lib/"]}))
        # An independent archive of exactly the same compilation must not duplicate targets.
        files = {p: (self.root / "b" / p).read_text() for p in members[1]["sources"]}
        members.append(self.member("c", files, ["src/Main.sol"], {"remappings": ["shared/=lib/"]}))
        result = self.export(members)
        self.assertTrue(result["qualified_paths"])
        self.assertEqual(result["production"], ["a/src/Main.sol", "b/src/Main.sol"])
        folder = self.root / "audit"
        _, sources, settings, _ = read_project(folder / "project", folder / "build.json", load_audit_scope(folder / "scope.txt"))
        graph = import_graph(sources, settings)
        for name in ("a", "b"):
            self.assertEqual(graph[f"{name}/src/Main.sol"], {f"{name}/lib/Base.sol"})
        checked = cli("deployment-scope", folder / "project", "--audit-scope", folder / "scope.txt",
                      "--config", folder / "build.json", "--output", self.root / "typed")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        # A standalone user can pass the deployment command's member directly to project-scope.
        spec = self.root / "from-member.json"
        spec.write_text(json.dumps({"schema": "scanner-project-scope/v1", "project": "sample",
                                    "builds": [{"id": "verified", "member": "typed/member.json"}]}))
        output = self.root / "readback"
        restored = cli("project-scope", spec, "--output", output)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertEqual((output / "scope.txt").read_bytes(), (folder / "scope.txt").read_bytes())

    def test_joint_scope_does_not_satisfy_an_import_missing_from_its_original_build(self):
        a = self.member("a", {"Factory.sol": 'import "Part.sol"; contract Factory {}'}, ["Factory.sol"])
        b = self.member("b", {"Part.sol": "contract Part {}"}, ["Part.sol"])
        self.assertTrue(self.export([a, b])["qualified_paths"])
        folder = self.root / "audit"
        _, sources, settings, _ = read_project(folder / "project", folder / "build.json", load_audit_scope(folder / "scope.txt"))
        self.assertEqual(import_graph(sources, settings)["a/Factory.sol"], set())

    def test_changed_fingerprint_cannot_publish_a_partial_scope(self):
        a = self.member("a", {"Contract.sol": "contract First {}"}, ["Contract.sol"])
        (self.root / "a/Contract.sol").write_text("contract Second {}")
        with self.assertRaisesRegex(ValueError, "源码与登记指纹不符"):
            self.export([a])
        self.assertFalse((self.root / "audit").exists())

"""Focused offline tests for the ACTaint protocol-source bundle boundary."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from input_bundle import BundleError, prepare, validate


def _source_record(path: str, data: bytes, *, provenance: str = "dataset",
                   flags: list[str] | None = None) -> dict:
    return {
        "path": path,
        "sha256": hashlib.sha256(data).hexdigest(),
        "line_count": data.count(b"\n"),
        "source_provenance": provenance,
        "source_origin": "tests/fixture.sol",
        "source_flags": flags or [],
    }


def _fixture(root: Path, *, first_flags: list[str] | None = None,
             reconstructed: bool = False) -> tuple[Path, Path, dict]:
    cases = []
    for index in range(120):
        case_id = f"case-{index:03d}"
        case_dir = f"datasets/test_cases/{case_id}"
        buggy = root / case_dir / "buggy"
        buggy.mkdir(parents=True)
        import_line = 'import "./Helper.sol";\n' if index == 1 and reconstructed else ""
        source_bytes = (
            f"// protocol source {index}\npragma solidity ^0.8.0;\n"
            f"{import_line}contract C{index} {{}}\n"
        ).encode()
        source_path = f"{case_dir}/buggy/Contract.sol"
        (buggy / "Contract.sol").write_bytes(source_bytes)
        record = _source_record(source_path, source_bytes)
        if index == 0 and first_flags:
            record["source_flags"] = first_flags
        sources = [record]
        if index == 0:
            poc_bytes = b"contract PublicPoc {}\n"
            (buggy / "Exploit.sol").write_bytes(poc_bytes)
            sources.append(_source_record(
                f"{case_dir}/buggy/Exploit.sol", poc_bytes,
                provenance="public-reproduction", flags=["public-reproduction"],
            ))
        if index == 1 and reconstructed:
            # A second source keeps the relative import layout unchanged and
            # proves reconstructed files are copied but only privately tagged.
            helper_bytes = b"pragma solidity ^0.8.0;\nlibrary Helper {}\n"
            (buggy / "Helper.sol").write_bytes(helper_bytes)
            sources.append(_source_record(
                f"{case_dir}/buggy/Helper.sol", helper_bytes,
                provenance="reconstructed", flags=["reconstructed"],
            ))
        # Deliberately include evaluator-only fields: the packer must ignore
        # them for selection and model-visible input construction.
        cases.append({
            "case_id": case_id,
            "directory": case_dir,
            "source_files": sources,
            "ground_truth": {"secret": f"GT-{index}"},
            "status": "classified",
        })
    manifest_path = root / "datasets/manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "registry_version": 109,
        "cases": cases + [{
            "case_id": "excluded-case",
            "directory": "datasets/excluded_cases/excluded-case",
            "source_files": [],
        }],
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return root, manifest_path, manifest


class InputBundleTests(unittest.TestCase):
    def test_prepare_isolates_inputs_and_preserves_source_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _root, manifest, _document = _fixture(root, reconstructed=True)
            output = root / "prepared"
            result = prepare(repository_root=root, manifest_path=manifest, destination=output)
            checked = validate(output)
            self.assertTrue(checked["valid"])
            self.assertEqual(checked["case_count"], 120)
            self.assertEqual(result["summary"]["included_case_count"], 120)
            self.assertEqual(result["summary"]["excluded_public_poc_source_count"], 1)
            self.assertEqual(result["summary"]["included_reconstructed_source_count"], 1)

            source_map = json.loads((output / "provenance/source-map.json").read_text())
            first = next(c for c in source_map["cases"] if c["case_id"] == "case-000")
            self.assertEqual(len(first["sources"]), 1)
            self.assertEqual(len(first["excluded_public_poc_sources"]), 1)
            second = next(c for c in source_map["cases"] if c["case_id"] == "case-001")
            reconstructed = [s for s in second["sources"] if s["reconstructed"]]
            self.assertEqual(len(reconstructed), 1)

            input_files = [p for p in (output / "inputs").rglob("*") if p.is_file()]
            self.assertEqual(len(input_files), 121)
            self.assertTrue(all("case-" not in str(p) for p in input_files))
            self.assertTrue(all("buggy" not in str(p).lower() for p in input_files))
            for case in source_map["cases"]:
                for source in case["sources"]:
                    target = output / "inputs" / case["opaque_alias"] / "src" / source["relative_path"]
                    self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), source["sha256"])

            # GT stays in the exact snapshot under evaluation, never in inputs
            # or host-to-model runtime files.
            snapshot = json.loads((output / "evaluation/dataset-manifest.snapshot.json").read_text())
            self.assertIn("ground_truth", snapshot["cases"][0])
            self.assertEqual({p.name for p in (output / "inputs").iterdir()},
                             {c["opaque_alias"] for c in source_map["cases"]})
            self.assertFalse(any(p.name.endswith(".json") for p in (output / "inputs").rglob("*")))

    def test_bad_source_hash_fails_before_creating_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _root, manifest_path, manifest = _fixture(root)
            manifest["cases"][0]["source_files"][0]["sha256"] = "0" * 64
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            output = root / "prepared"
            with self.assertRaisesRegex(BundleError, "SHA-256 mismatch"):
                prepare(repository_root=root, manifest_path=manifest_path, destination=output)
            self.assertFalse(output.exists())

    def test_reconstructed_sources_are_included_and_host_marked(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _root, manifest_path, _document = _fixture(root, reconstructed=True)
            output = root / "prepared"
            prepare(repository_root=root, manifest_path=manifest_path, destination=output)
            mapping = json.loads((output / "provenance/source-map.json").read_text())
            case = next(row for row in mapping["cases"] if row["case_id"] == "case-001")
            helper = next(row for row in case["sources"] if row["relative_path"] == "Helper.sol")
            self.assertTrue(helper["reconstructed"])
            self.assertTrue((output / "inputs" / case["opaque_alias"] / "src/Helper.sol").is_file())
            contract = next(row for row in case["sources"] if row["relative_path"] == "Contract.sol")
            staged = output / "inputs" / case["opaque_alias"] / "src/Contract.sol"
            original = root / contract["original_path"]
            self.assertEqual(staged.read_bytes(), original.read_bytes())
            self.assertTrue(any(
                item["specifier"] == "./Helper.sol" and item["resolved_in_protocol_sources"]
                for item in case["import_diagnostics"]
            ))

    def test_existing_prepared_bundle_is_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _root, manifest_path, _document = _fixture(root)
            output = root / "prepared"
            prepare(repository_root=root, manifest_path=manifest_path, destination=output)
            before = (output / "provenance/source-map.json").read_bytes()
            with self.assertRaises(FileExistsError):
                prepare(repository_root=root, manifest_path=manifest_path, destination=output)
            self.assertEqual((output / "provenance/source-map.json").read_bytes(), before)

    def test_modified_staged_source_fails_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _root, manifest_path, _document = _fixture(root)
            output = root / "prepared"
            prepare(repository_root=root, manifest_path=manifest_path, destination=output)
            target = next((output / "inputs").rglob("Contract.sol"))
            target.write_bytes(target.read_bytes() + b"// modified\n")
            with self.assertRaisesRegex(BundleError, "SHA-256 mismatch"):
                validate(output)

    def test_path_traversal_in_manifest_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _root, manifest_path, manifest = _fixture(root)
            row = manifest["cases"][0]
            row["source_files"][0]["path"] = (
                "datasets/test_cases/case-000/buggy/../../outside.sol"
            )
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(BundleError, "traversal|non-canonical|under this case"):
                prepare(repository_root=root, manifest_path=manifest_path,
                        destination=root / "prepared")

    def test_duplicate_source_entry_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _root, manifest_path, manifest = _fixture(root)
            manifest["cases"][0]["source_files"].append(
                dict(manifest["cases"][0]["source_files"][0])
            )
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(BundleError, "Duplicate source entry"):
                prepare(repository_root=root, manifest_path=manifest_path,
                        destination=root / "prepared")

    def test_label_token_in_source_relative_path_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _root, manifest_path, manifest = _fixture(root)
            row = manifest["cases"][0]
            old = root / row["source_files"][0]["path"]
            new = old.with_name("Finding-M-12.sol")
            old.rename(new)
            row["source_files"][0]["path"] = str(
                Path(row["directory"]) / "buggy" / new.name
            )
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(BundleError, "label/finding token"):
                prepare(repository_root=root, manifest_path=manifest_path,
                        destination=root / "prepared")

    def test_extra_files_and_symlinks_fail_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _root, manifest_path, _document = _fixture(root)
            output = root / "prepared"
            prepare(repository_root=root, manifest_path=manifest_path, destination=output)
            alias = next((output / "inputs").iterdir())
            extra = alias / "src/extra.sol"
            extra.write_text("contract Extra {}", encoding="utf-8")
            with self.assertRaisesRegex(BundleError, "inventory mismatch"):
                validate(output)
            extra.unlink()
            link = alias / "src/link.sol"
            link.symlink_to(alias / "src/Contract.sol")
            with self.assertRaisesRegex(BundleError, "(?i)symlink"):
                validate(output)


if __name__ == "__main__":
    unittest.main()

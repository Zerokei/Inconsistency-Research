"""Offline, non-model regression fixtures and previously frozen development-body parity."""
import importlib.util
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
ROOT = RUN.parents[3]


def load(name):
    spec = importlib.util.spec_from_file_location(name, RUN / "tools" / f"build_input_{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


v3, v4 = load("v3"), load("v7")
v3.RUN = HERE
checks = []


def put(case, files):
    root = HERE / "fixtures-v7" / case
    for relative, content in files.items():
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content)
    return root


def built(root, deps=(), legacy=False, **kwargs):
    if legacy:
        return v3.build(root, list(deps))
    result = v4.build(root, list(deps), output_root=HERE / "inputs-v7", **kwargs)
    body = (HERE / "inputs-v7" / result["input_id"] / "source.txt").read_text()
    for source in result["source_files"]:
        raw = (ROOT / source["source_path"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == source["sha256"]
        expected = "\n".join([f"BEGIN SOURCE {source['neutral_file']}",
            *(f"{number:05d} | {line}" for number, line in enumerate(raw.decode().splitlines(), 1)),
            f"END SOURCE {source['neutral_file']}"])
        assert expected in body, source["source_path"]
    return result


def paths(meta):
    return {row["source_path"] for row in meta["source_files"]}


def check(name, condition, detail):
    checks.append({"name": name, "passed": bool(condition), "detail": detail})
    if not condition:
        raise AssertionError(name)


root = put("lexical", {
    "src/Main.sol": '''pragma solidity ^0.8.0;
// import "../test/Exploit.t.sol";
/* import "../test/Comment.t.sol"; */
import /* real intervening comment */ { IHook } from "../testing/IHook.sol";
import "../src/Named.sol" as Named;
contract Main { string constant X = 'import "../test/String.t.sol";'; }
''',
    "src/Named.sol": "pragma solidity ^0.8.0; library Named {}\n",
    "testing/IHook.sol": "pragma solidity ^0.8.0; interface IHook {}\n",
    "test/Exploit.t.sol": "pragma solidity ^0.8.0; contract ExploitKnownBug {}\n",
    "test/Comment.t.sol": "pragma solidity ^0.8.0; contract CommentLeak {}\n",
    "test/String.t.sol": "pragma solidity ^0.8.0; contract StringLeak {}\n",
})
new, old = built(root), built(root, legacy=True)
check("comment_string_fake_imports_excluded", not any("/test/" in p for p in paths(new)),
      {"v3_test_files": [p for p in paths(old) if "/test/" in p], "v4_files": sorted(paths(new))})
check("real_imported_testing_interface_included", any(p.endswith("/testing/IHook.sol") for p in paths(new)), {})
check("import_as_and_intervening_comments_parsed", not new["unresolved_imports"], new["unresolved_imports"])
check("original_source_text_retained", "// import" in (HERE / "inputs-v7" / new["input_id"] / "source.txt").read_text(), {})

root = put("module-production", {
    "src/Core.sol": "contract Core {}\n",
    "contracts/modules/IndependentModule.sol": "contract IndependentModule {}\n",
    "contracts/libs/IndependentLibrary.sol": "library IndependentLibrary {}\n",
})
new, old = built(root), built(root, legacy=True)
check("unimported_production_modules_and_nested_libs_retained", len(paths(new)) == 3 and len(paths(old)) == 1,
      {"v3": sorted(paths(old)), "v4": sorted(paths(new))})

root = put("remapping-priority", {
    "src/Main.sol": 'import "pkg/Lib.sol"; contract Main {}\n',
    "node_modules/pkg/Lib.sol": "library OldVersion {}\n",
    "lib/new/Lib.sol": "library NewVersion {}\n",
    "remappings.txt": "pkg/=lib/new/\n",
})
new, old = built(root), built(root, legacy=True)
check("explicit_remapping_precedes_namespace", any(p.endswith("/lib/new/Lib.sol") for p in paths(new)) and any(p.endswith("/node_modules/pkg/Lib.sol") for p in paths(old)),
      {"v3": sorted(paths(old)), "v4": sorted(paths(new))})

root = put("remapping-specificity", {
    "src/Main.sol": 'import "pkg/sub/Lib.sol"; import "XLib.sol"; contract Main {}\n',
    "lib/old/sub/Lib.sol": "library OldVersion {}\n",
    "lib/new/Lib.sol": "library NewVersion {}\n",
    "lib/ConcatenatedLib.sol": "library LiteralTarget {}\n",
    "remappings.txt": "pkg/=lib/old/\npkg/sub/=lib/new/\nXLib.sol=lib/ConcatenatedLib.sol\n",
})
new = built(root)
check("longest_prefix_and_exact_file_mapping", not new["unresolved_imports"] and any(p.endswith("/lib/new/Lib.sol") for p in paths(new)) and not any(p.endswith("/lib/old/sub/Lib.sol") for p in paths(new)), new["import_resolution"])

root = put("nested-context", {
    "src/Main.sol": 'import "dep/Dep.sol"; import "outside/Lib.sol"; contract Main {}\n',
    "lib/dep/Dep.sol": 'import "thing/Lib.sol"; contract Dep {}\n',
    "lib/dep/lib/new/Lib.sol": "library NestedVersion {}\n",
    "lib/old/Lib.sol": "library RootVersion {}\n",
    "remappings.txt": "dep/=lib/dep/\noutside/=lib/old/\n",
    "lib/dep/remappings.txt": "thing/=lib/new/\n",
})
new = built(root)
check("nested_remappings_scoped_not_global", not new["unresolved_imports"] and any(p.endswith("/lib/dep/lib/new/Lib.sol") for p in paths(new)) and any(p.endswith("/lib/old/Lib.sol") for p in paths(new)), new["import_resolution"])

root = put("root-authoritative", {
    "src/Main.sol": 'import "dep/Dep.sol"; contract Main {}\n',
    "lib/dep/Dep.sol": 'import "thing/Lib.sol"; contract Dep {}\n',
    "lib/root/Lib.sol": "library RootVersion {}\n",
    "remappings.txt": "dep/=lib/dep/\nthing/=lib/root/\n",
    "lib/dep/remappings.txt": "thing/=lib/not-supplied/\n",
})
new = built(root)
check("root_explicit_mapping_overrides_inferred_dependency_mapping", not new["unresolved_imports"] and any(p.endswith("/lib/root/Lib.sol") for p in paths(new)), new["import_resolution"])

root = put("inferred-ancestor", {
    "src/Main.sol": 'import "dep/Dep.sol"; contract Main {}\n',
    "lib/parent/Dep.sol": 'import "./child/Child.sol"; contract Dep {}\n',
    "lib/parent/child/Child.sol": 'import "ring/Lib.sol"; contract Child {}\n',
    "lib/parent/lib/ring/Lib.sol": "library HoistedRing {}\n",
    "remappings.txt": "dep/=lib/parent/\n",
    "lib/parent/remappings.txt": "ring/=lib/ring/\n",
    "lib/parent/child/remappings.txt": "ring/=lib/not-supplied/\n",
})
new = built(root)
check("inferred_child_missing_target_records_available_configured_ancestor", not new["unresolved_imports"] and any(row.get("unavailable_inferred_remappings") for row in new["import_resolution"]) and any(p.endswith("/lib/parent/lib/ring/Lib.sol") for p in paths(new)), new["import_resolution"])

root = put("explicit-context", {
    "src/Main.sol": 'import "dep/Dep.sol"; import "thing/Lib.sol"; contract Main {}\n',
    "lib/dep/Dep.sol": 'import "thing/Lib.sol"; contract Dep {}\n',
    "lib/context/Lib.sol": "library ContextVersion {}\n",
    "lib/old/Lib.sol": "library RootVersion {}\n",
    "remappings.txt": "dep/=lib/dep/\nthing/=lib/old/\nlib/dep/:thing/=lib/context/\n",
})
new = built(root)
check("explicit_context_applies_only_to_matching_origin", not new["unresolved_imports"] and any(p.endswith("/lib/context/Lib.sol") for p in paths(new)) and any(p.endswith("/lib/old/Lib.sol") for p in paths(new)), new["import_resolution"])

root = put("separate-roots/main", {"src/Main.sol": 'import "pkg/Dep.sol"; contract Main {}\n'})
dep = put("separate-roots/dependency", {"package.json": '{"name":"pkg"}', "Dep.sol": 'import "thing/Lib.sol"; contract Dep {}\n', "node_modules/thing/Lib.sol": "library CorrectLocal {}\n"})
other = put("separate-roots/other", {"node_modules/thing/Lib.sol": "library WrongOther {}\n"})
new, old = built(root, [dep, other]), built(root, [dep, other], legacy=True)
check("separate_dependency_namespace_resolves_nearest", not new["unresolved_imports"] and any(p.endswith("/dependency/node_modules/thing/Lib.sol") for p in paths(new)) and old["unresolved_imports"], {"v3_unresolved": old["unresolved_imports"], "v4_resolution": new["import_resolution"]})

root = put("ambiguous/main", {"src/Main.sol": 'import "thing/Lib.sol"; contract Main {}\n'})
one = put("ambiguous/one", {"node_modules/thing/Lib.sol": "library One {}\n"})
two = put("ambiguous/two", {"node_modules/thing/Lib.sol": "library Two {}\n"})
new = built(root, [one, two])
check("ambiguous_alias_never_arbitrarily_selected", len(new["unresolved_imports"]) == 1 and new["unresolved_imports"][0]["reason"] == "ambiguous", new["unresolved_imports"])

root = put("casefold", {"src/Main.sol": 'import "./FlashLoan.sol"; contract Main {}\n', "src/Flashloan.sol": "contract Flashloan {}\n"})
new = built(root)
check("casefold_is_recorded_not_silently_resolved", not new["static_imports_resolved"] and len(new["unresolved_imports"][0].get("casefold_candidates", [])) == 1, new["unresolved_imports"])

root = put("origin/main", {"src/Main.sol": "contract Main {}\n"})
one = put("origin/one", {"Unused.sol": "contract Unused {}\n"})
two = put("origin/two", {"Unused.sol": "contract Unused {}\n"})
a, b = built(root, [one]), built(root, [two])
check("same_body_different_dependency_roots_have_distinct_origins", a["input_id"] == b["input_id"] and a["origin_manifest"] != b["origin_manifest"], {"a": a["origin_manifest"], "b": b["origin_manifest"]})

root = put("mapping-missing", {"src/Main.sol": 'import "pkg/Lib.sol"; contract Main {}\n',
    "node_modules/pkg/Lib.sol": "library TemptingFallback {}\n", "remappings.txt": "pkg/=lib/not-supplied/\n"})
new = built(root)
check("explicit_missing_target_does_not_silently_fallback", len(new["unresolved_imports"]) == 1 and not any(p.endswith("/node_modules/pkg/Lib.sol") for p in paths(new)), new["unresolved_imports"])

root = put("last-declaration", {"src/Main.sol": 'import "pkg/Lib.sol"; contract Main {}\n',
    "lib/one/Lib.sol": "library First {}\n", "lib/two/Lib.sol": "library Last {}\n",
    "remappings.txt": "pkg/=lib/one/\npkg/=lib/two/\n"})
new = built(root)
check("same_context_prefix_last_declaration_wins", any(p.endswith("/lib/two/Lib.sol") for p in paths(new)) and not any(p.endswith("/lib/one/Lib.sol") for p in paths(new)), new["import_resolution"])

root = put("library-primary", {"lib/Standalone.sol": "contract Standalone {}\n"})
new = built(root)
check("library_only_project_does_not_lose_all_primary_source", len(new["source_files"]) == 1 and new["source_files"][0]["role"] == "production", {})

root = put("separate-remapping/main", {"src/Main.sol": 'import "pkg/Dep.sol"; contract Main {}\n'})
dep = put("separate-remapping/dependency", {"package.json": '{"name":"pkg"}',
    "Dep.sol": 'import "thing/Lib.sol"; contract Dep {}\n', "lib/local/Lib.sol": "library LocalConfig {}\n",
    "remappings.txt": "thing/=lib/local/\n"})
new = built(root, [dep])
check("separate_dependency_root_local_remapping_honored", not new["unresolved_imports"] and any(p.endswith("/dependency/lib/local/Lib.sol") for p in paths(new)), new["import_resolution"])

root = put("origin-config", {"src/Main.sol": "contract Main {}\n", "remappings.txt": "unused/=lib/one/\n"})
a = built(root)
(root / "remappings.txt").write_text("unused/=lib/two/\n")
b = built(root)
check("same_body_config_change_has_distinct_origin", a["input_id"] == b["input_id"] and a["origin_manifest"] != b["origin_manifest"], {"a": a["origin_manifest"], "b": b["origin_manifest"]})

root = put("foundry-normalization", {"src/Main.sol": 'import "pkg/Lib.sol"; contract Main {}\n',
    "lib/new/Lib.sol": "library Normalized {}\n", "remappings.txt": "pkg/=lib/new\n"})
new = built(root)
check("foundry_directory_target_slash_normalized_with_raw_evidence", not new["unresolved_imports"] and any(row.get("remapping") == "pkg/=lib/new" and row.get("effective_remapping") == "pkg/=lib/new/" for row in new["import_resolution"]), new["import_resolution"])

root = put("foundry-auto", {"src/Main.sol": 'import "solmate/auth/Owned.sol"; contract Main {}\n',
    "lib/solmate/src/auth/Owned.sol": "contract Owned {}\n"})
new = built(root)
check("foundry_auto_only_supplied_library_source_window", not new["unresolved_imports"] and new["import_resolution"][0]["method"] == "foundry_auto_supplied_library", new["import_resolution"])

root = put("foundry-auto-ambiguous", {"src/Main.sol": 'import "thing/Lib.sol"; contract Main {}\n',
    "lib/A/lib/thing/src/Lib.sol": "library One {}\n", "lib/B/lib/thing/src/Lib.sol": "library Two {}\n"})
new = built(root)
check("foundry_auto_ambiguous_nested_versions_remain_unresolved", len(new["unresolved_imports"]) == 1 and new["unresolved_imports"][0]["reason"] == "ambiguous", new["unresolved_imports"])

root = put("foundry-auto-disabled", {"src/Main.sol": 'import "thing/Lib.sol"; contract Main {}\n',
    "lib/thing/src/Lib.sol": "library One {}\n", "foundry.toml": "[profile.default]\nauto_detect_remappings = false\n"})
new = built(root)
check("foundry_auto_explicitly_disabled_honored", len(new["unresolved_imports"]) == 1 and not new["foundry_auto_remapping_enabled"], new["unresolved_imports"])

root = put("declared-test-support", {"src/Main.sol": 'import "../modules/contract-test-utils/contracts/IUtility.sol"; contract Main {}\n',
    "contracts/modules/ProductionModule.sol": "contract ProductionModule {}\n",
    "contracts/test-utils/LocalProductionHelper.sol": "contract LocalProductionHelper {}\n",
    "modules/contract-test-utils/contracts/IUtility.sol": "interface IUtility {}\ncontract EntireHelperFileRetained {}\n",
    "modules/contract-test-utils/contracts/test.sol": "contract UnusedTestUtils {}\n",
    ".gitmodules": '[submodule "modules/contract-test-utils"]\n path = modules/contract-test-utils\n url = https://github.com/example/contract-test-utils\n'})
new = built(root)
check("declared_external_test_package_import_only_with_whole_imported_file", any(row["source_path"].endswith("/IUtility.sol") and row["role"] == "imported_test_support" for row in new["source_files"]) and not any(p.endswith("/contracts/test.sol") for p in paths(new)) and any(p.endswith("/contracts/modules/ProductionModule.sol") for p in paths(new)) and any(p.endswith("/contracts/test-utils/LocalProductionHelper.sol") for p in paths(new)), {"files": new["source_files"], "excluded_packages": new["primary_excluded_external_test_packages"]})

root = put("scenario-primary-boundary", {
    "src/Main.sol": '''// import "../contracts/attackers/CommentOnly.sol";
import "../contracts/PoCs/ImportedSupport.sol";
contract Main { string constant X = 'import "../contracts/attackers/StringOnly.sol";'; }
''',
    "src/ExploitNamedProduction.sol": "contract ExploitNamedProduction {}\n",
    "contracts/attackers/CommentOnly.sol": "contract CommentOnly {}\n",
    "contracts/attackers/StringOnly.sol": "contract StringOnly {}\n",
    "contracts/AtTaCk/Unused.sol": "contract UnusedAttack {}\n",
    "contracts/exploits/Unused.sol": "contract UnusedExploit {}\n",
    "contracts/PoCs/ImportedSupport.sol": "interface IRealSupport {}\ncontract EntireImportedFile {}\n",
})
new = built(root)
check("scenario_directories_nonprimary_case_insensitive_without_symbol_filter", len(new["source_files"]) == 3 and any(path.endswith("/src/ExploitNamedProduction.sol") for path in paths(new)) and not any(path.endswith("CommentOnly.sol") or path.endswith("StringOnly.sol") or path.endswith("Unused.sol") for path in paths(new)), new["source_files"])
check("real_production_import_retains_entire_scenario_dependency", any(row["source_path"].endswith("/PoCs/ImportedSupport.sol") and row["role"] == "imported_nonproduction_support" for row in new["source_files"]), {"files": new["source_files"], "excluded_directories": new["primary_excluded_nonproduction_directories"]})

root = put("exact-qualified-roles", {
    "src/Main.sol": '''// import "../helpers/Unused.sol";
import "../helpers/RealSupport.sol";
contract Main { string constant X = 'import "../helpers/StringOnly.sol";'; }
''',
    "helpers/RealSupport.sol": "interface IReal {}\ncontract WholeBodyRetained {}\n",
    "helpers/Unused.sol": "contract UnusedTest {}\n",
    "helpers/StringOnly.sol": "contract StringOnlyTest {}\n",
    "helpers/TestWETH.sol": "contract WETH9DeploymentCandidate {}\n",
    "helpers/TestNamedProduction.sol": "contract OrdinaryProduction {}\n",
})
entries = [{"path": str((root / relative).relative_to(ROOT)),
            "sha256": hashlib.sha256((root / relative).read_bytes()).hexdigest(),
            "role": "deployment_candidate" if relative.endswith("TestWETH.sol") else "test_support_only",
            "exclude_primary": not relative.endswith("TestWETH.sol"),
            "evidence": [{"fixture": True}], "rationale": "Independent fixture role evidence"}
           for relative in ("helpers/RealSupport.sol", "helpers/Unused.sol", "helpers/StringOnly.sol", "helpers/TestWETH.sol")]
qualification = root / "source-roles.json"
qualification.write_text(json.dumps({"schema_version": "source-roles.v1", "status": "frozen", "entries": entries}) + "\n")
def qualified_build():
    return built(root, source_roles_manifest=qualification,
                 source_roles_expected_sha256=hashlib.sha256(qualification.read_bytes()).hexdigest())
new = qualified_build()
check("exact_qualified_test_support_excluded_from_primary_fake_imports_do_not_include", not any(path.endswith(("Unused.sol", "StringOnly.sol")) for path in paths(new)) and len(new["omitted_supplied_solidity"]) == 2, new["source_role_decisions"])
check("genuine_import_retains_qualified_support_whole_file_and_role", any(row["source_path"].endswith("RealSupport.sol") and row["role"] == "imported_test_support" and row["qualified_source_role"] == "test_support_only" for row in new["source_files"]), new["source_files"])
check("deployment_candidate_and_unqualified_Test_filename_retained", any(row["source_path"].endswith("TestWETH.sol") and row["role"] == "production" for row in new["source_files"]) and any(row["source_path"].endswith("TestNamedProduction.sol") and row["role"] == "production" for row in new["source_files"]), new["source_files"])
first = new
data = json.loads(qualification.read_text())
data["review_note"] = "Same frozen source roles with different qualification provenance"
qualification.write_text(json.dumps(data) + "\n")
second = qualified_build()
check("qualification_hash_bound_to_origin_without_changing_source_body", first["input_id"] == second["input_id"] and first["origin_manifest"] != second["origin_manifest"], {"first": first["origin_manifest"], "second": second["origin_manifest"]})
failed = False
try:
    built(root, source_roles_manifest=qualification, source_roles_expected_sha256="0" * 64)
except ValueError as exc:
    failed = "manifest SHA256 mismatch" in str(exc)
check("qualification_manifest_hash_mismatch_fails", failed, {})
(root / "helpers/Unused.sol").write_text("contract ChangedAfterQualification {}\n")
failed = False
try:
    qualified_build()
except ValueError as exc:
    failed = "source SHA256 mismatch" in str(exc)
check("qualified_source_hash_mismatch_fails_even_if_not_imported", failed, {})

# Only inputs and frozen source identity are used; no model output is accessed.
parity = []
for frozen in ("development-pilot.freeze.json", "development-dc.freeze.json"):
    data = json.loads((RUN / "protocol" / frozen).read_text())
    for case in data["cases"]:
        for version, source in case["sources"].items():
            if not source:
                continue
            meta = built(ROOT / source["source_root"])
            old_body = (RUN / "inputs" / source["input_id"] / "source.txt").read_bytes()
            new_body = (HERE / "inputs-v7" / meta["input_id"] / "source.txt").read_bytes()
            old_mapping = json.loads((RUN / "inputs" / source["input_id"] / "mapping.json").read_text())
            old_files = {row["source_path"]: row for row in old_mapping["source_files"]}
            new_files = {row["source_path"]: row for row in meta["source_files"]}
            parity.append({"frozen_input": source["input_id"], "v7_input": meta["input_id"], "body_identical": old_body == new_body,
                           "old_sha256": hashlib.sha256(old_body).hexdigest(), "v7_sha256": hashlib.sha256(new_body).hexdigest(),
                           "source_file_count": meta["source_file_count"], "unresolved_imports": meta["unresolved_imports"], "origin_manifest": meta["origin_manifest"],
                           "added_sources": sorted(new_files.keys() - old_files.keys()), "removed_sources": sorted(old_files.keys() - new_files.keys()),
                           "changed_source_bytes": [name for name in old_files.keys() & new_files.keys() if old_files[name]["sha256"] != new_files[name]["sha256"]]})

result = {"builder_v7_sha256": hashlib.sha256((RUN / "tools/build_input_v7.py").read_bytes()).hexdigest(),
          "checks": checks, "passed": sum(row["passed"] for row in checks), "development_input_parity": parity,
          "complete_included_file_lines_and_raw_hashes_verified": True,
          "no_detector_calls": True, "no_detector_output_access": True}
(HERE / "verification-v7.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({"checks_passed": result["passed"], "development_inputs": len(parity), "identical": sum(row["body_identical"] for row in parity), "report": str(HERE / "verification-v7.json")}, indent=2))

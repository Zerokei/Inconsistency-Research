"""Inspect frozen review inputs and compiler interfaces. No model or transaction execution."""
import argparse
from copy import deepcopy
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from dependencies import AUDITS, COMPILERS, HERE, M, ROOT, checked, digest
from scanner import fixture, init_review
from scanner.source import load_audit_scope, read_project

HISTORY = HERE.parent / "284-scanner-audit-scope"


def read(path):
    return json.loads(path.read_bytes())


def frozen_report(job):
    path = "289-target-static-recovery/audit.json"
    ledger = json.loads(checked(HERE.parent / path, M["evaluation_inputs"][path]))["builds"][job]
    raw = checked(ROOT / ledger["previous_report"], ledger["previous_sha256"])
    return json.loads(raw)


def unlock():
    report = frozen_report("formal-c4-unlock")
    entry, = [x for x in report["detectors"]["B1"]["items"] if x["contract"] == "PublicLock" and x["entry"] == "initialize"]
    stage = entry["stages"][-1]
    receipt = HISTORY / "receipts" / stage["cache_key"] / (stage["request_sha256"] + ".json")
    envelope = read(receipt)
    task = json.loads(envelope["request"]["input"])
    assert task == entry["task"]
    text, = [c["text"] for o in envelope["response"]["output"] for c in o.get("content", []) if c["type"] == "output_text"]
    answer = json.loads(text)
    decision, = answer["decisions"]
    assert task["phase_evidence"] is None and all(not a["archived_source_excerpts"] for a in task["anchor_contexts"])
    permitted = {d["id"] for d in task["declarations"]} | {a["source_task"] for a in task["anchor_contexts"]}
    cited = set(decision["evidence_ids"])
    source_hashes = {s["sha256"]: s["path"] for s in report["sources"]}
    foreign = cited - permitted
    supplied = json.dumps([a["source_evidence"] for a in task["anchor_contexts"]])
    assert all(h in supplied and h in source_hashes for h in foreign)
    try:
        init_review.statuses(task, answer)
    except ValueError as exc:
        assert str(exc) == entry["answer"]["error"]
    else:
        raise AssertionError("冻结答复意外通过引用校验")
    return dict(case="Unlock", stage=entry["status"], request_sha256=stage["request_sha256"],
                receipt_sha256=digest(receipt.read_bytes()), response_source=decision["source"],
                creation_window=decision["creation_window"], distinct_citations=len(cited),
                admissible_ids=len(permitted & cited), cited_source_files=sorted(source_hashes[h] for h in foreign))


def direct_helpers(task, source, unit, host, compiler):
    """Add directly called methods from the same concrete contract at visible call sites."""
    arg = dict(sources=source, entry=unit, taskEvidence=True)
    proc = subprocess.run(["node", ROOT / "Scanner/scanner/fixture_ast.cjs", compiler],
                          input=json.dumps(arg), capture_output=True, text=True, check=True)
    result = json.loads(proc.stdout)
    assert not result["errors"]
    tree = result["asts"][unit]
    contract, = [node for node in tree["nodes"] if node.get("name") == host and node["nodeType"] == "ContractDefinition"]
    file = fixture.Source(source[unit].encode())
    line = task["observations"]["entry"][1]
    entry, = [method for method in contract["methods"] if method["implemented"] and line in file.span(method)]
    visible = {int(s.split()[0]) for s in task["documents"][0]["lines"]}
    called = {call["declaration"] for call in entry["calls"] if "receiver" not in call and call.get("declaration")
              and any(n in visible for n in file.span(call))}
    selected = set(visible)
    for method in contract["methods"]:
        if method["id"] in called and method["implemented"]:
            selected.update(file.span(method))
    expanded = deepcopy(task)
    expanded["documents"][0]["lines"] = [f"{n} {file.lines[n-1].strip()}" for n in sorted(selected) if file.lines[n-1].strip()]
    return expanded


def yield_handoff(temp):
    stage = frozen_report("formal-c4-yield")
    entry, = [x for x in stage["detectors"]["C1"]["items"] if x["contract"] == "PoolRouter" and x["entry"].split("(")[0] == "batch"]
    evidence = AUDITS / "yield"
    root = temp / "yield"
    source = json.loads(gzip.decompress(checked(evidence / "sources.json.gz", M["stage_inputs"]["yield_sources"])))
    for path, content in source.items():
        p = root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content.encode())
    _, files, settings, cfg = read_project(root, evidence / "build.json", load_audit_scope(evidence / "scope.solidity.txt"))
    assert cfg == stage["config_sha256"]
    paths = {s["path"]: s["sha256"] for s in files}
    assert paths == {s["path"]: s["sha256"] for s in stage["sources"]}
    old = json.loads(checked(ROOT / "datasets/test_cases/yield-m7/description/assets/audit-fixtures/pool-address-r1.json",
                             M["stage_inputs"]["yield_fixture"]))
    # Project the explicitly simulated lookup to the uniquely named declarations in the audit.
    # No historical bytecode/CREATE2 claim from the older flattened build is carried across.
    local = {k: deepcopy(old[k]) for k in ("kind", "instances", "lookup")}
    for instance in local["instances"].values():
        unit, = [p for p in paths if Path(p).name == instance["contract"] + ".sol"]
        instance["source_unit"] = unit
    default = local["instances"]["router"]["source_unit"]
    local.update(source_unit=default, source_sha256=paths[default])
    compiler = HERE.parent / "17-generic-expansion-validation/environment/solcjs-exact/0.8.1"
    checked(compiler / "soljson.js", M["stage_inputs"]["yield_compiler"])
    # The fixture front end normally omits the project import remappings.
    # Re-run that same front end with only the frozen remappings supplied to solc.
    wrapper = temp / "with-project-remappings.cjs"
    wrapper.write_text("const solc = require(" + json.dumps(str(compiler)) + ");\n"
        "const remappings = " + json.dumps(settings["remappings"]) + ";\n"
        "module.exports = {version: solc.version, compile: (text, callback) => {\n"
        "  const input = JSON.parse(text);\n"
        "  input.settings.remappings = remappings;\n"
        "  return solc.compile(JSON.stringify(input), callback);\n"
        "}};\n")
    packet, outcome = fixture.apply(entry["task"], files, local, str(compiler))
    with_maps, mapped = fixture.apply(entry["task"], files, local, str(wrapper))
    # Upper-bound control: provide the whole entry source, without selecting lines using a finding.
    full = deepcopy(entry["task"])
    owner_doc, = full["documents"]
    assert owner_doc["file"] == paths[default][:10]
    lines = fixture.Source(source[default].encode()).lines
    owner_doc["lines"] = [f"{n} {line.strip()}" for n, line in enumerate(lines, 1) if line.strip()]
    _, full_only = fixture.apply(full, files, local, str(compiler))
    complete, both = fixture.apply(full, files, local, str(wrapper))
    helpers = direct_helpers(entry["task"], source, default, local["instances"]["router"]["contract"], wrapper)
    focused, focused_outcome = fixture.apply(helpers, files, local, str(wrapper))
    lookup = {h[:10]: p for p, h in paths.items()}
    def documents(task):
        return [lookup[d["file"]] for d in task["documents"]]
    return dict(case="Yield", mode="synthetic_fixture_on_original_source_units",
                original_status=entry["status"], original_documents=documents(entry["task"]),
                projected_documents=documents(packet), binding_status=outcome["status"],
                reason=outcome.get("reason"), compiler=stage["compiler"], with_project_remappings=mapped["status"],
                remapped_documents=documents(with_maps), remapped_reason=mapped.get("reason"),
                with_entry_source=full_only["status"], with_both=both["status"], both_reason=both.get("reason"),
                complete_documents=documents(complete), target=both.get("target"), lookup_sites=both.get("lookup_sites", []),
                with_direct_helpers=focused_outcome["status"], direct_helper_documents=documents(focused),
                entry_lines_original=len(entry["task"]["documents"][0]["lines"]), entry_lines_with_helpers=len(helpers["documents"][0]["lines"]))


def pool_component(temp):
    case = ROOT / "datasets/scanner_inputs/r405/test_cases/pooltogether-draw-h2/project.json"
    bundle = json.loads(checked(case, M["stage_inputs"]["pool_component"]))
    project = temp / "component"
    blobs = ROOT / "datasets/scanner_inputs/r405/objects"
    for path, value in bundle["sources"].items():
        dest = project / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = gzip.decompress((blobs / value[:2] / (value + ".gz")).read_bytes())
        assert digest(data) == value
        dest.write_bytes(data)
    config = temp / "component.json"
    config.write_text(json.dumps(bundle["config"]))
    # Compare with the compiler's exact source-unit path taking precedence over a flattened alias.
    temporary_tool = temp / "source-precedence"
    shutil.copytree(ROOT / "Scanner/scanner", temporary_tool / "scanner", ignore=shutil.ignore_patterns("__pycache__"))
    (temporary_tool / "node_modules").symlink_to(ROOT / "Scanner/node_modules", target_is_directory=True)
    resolver = temporary_tool / "scanner/rules/116-source-ast.cjs"
    code = resolver.read_text()
    anchor = "    const requested = canonical(name);"
    assert code.count(anchor) == 1
    resolver.write_text(code.replace(anchor, """    const literal = units.filter(unit => unit.name === name);
    if (literal.length > 1) return null;
    if (literal.length === 1) {
      const [unit] = literal;
      return {name:unit.name, content:unit.text, unit, base:0};
    }
""" + anchor))
    results = {}
    for label, tool in (("original", ROOT / "Scanner"), ("exact_source_unit_first", temporary_tool)):
        output = temp / label
        proc = subprocess.run([sys.executable, "-m", "scanner", "scan", project, "--config", config,
                               "--solc-js", COMPILERS / "solc-0-8-19", "--detectors", "A2", "--static-only", "--output", output],
                              cwd=tool, text=True, capture_output=True)
        if proc.returncode not in (0, 2) or not (output / "report.json").exists():
            raise RuntimeError(proc.stderr or proc.stdout)
        report = read(output / "report.json")
        assert report["run_config"]["mode"] == "static_only"
        assert {s["path"]: s["sha256"] for s in report["sources"]} == bundle["sources"]
        if label == "original":
            assert report["implementation_sha256"] == M["implementation_sha256"]
        detector = report["detectors"]["A2"]
        results[label] = dict(compiler=report["compiler"], implementation_sha256=report["implementation_sha256"],
            production={x["path"]: x["mode"] for x in detector["source_coverage"] if x["role"] == "production"},
            candidates=len(detector["items"]), matching_entries=sum(x["contract"] == "RngRelayAuction"
            and x["entry"].split("(")[0] == "rngComplete" for x in detector["items"]),
            relay_diagnostics=[s for s in detector["issues"] if "RngAuctionRelayerDirect" in s])
    # Exercise two ambiguous inputs independently of the measured audit.
    probe = resolver.with_name("resolver-probe.cjs")
    probe.write_text(resolver.read_text() + """
const alias = name => ({name, text:'// File: common/Token.sol\\ncontract Token {}'});
const exact = {name:'common/Token.sol', text:'contract Token {}'};
console.log(JSON.stringify({
  duplicate_exact: registeredImports([exact, {...exact}])(exact.name) === null,
  duplicate_alias: registeredImports([alias('F.sol'), alias('G.sol')])(exact.name) === null,
  exact_over_alias: registeredImports([alias('F.sol'), exact])(exact.name)?.unit === exact
}));
""")
    controls = json.loads(subprocess.check_output(["node", probe], text=True))
    assert all(controls.values())
    return dict(case="PoolTogether August", mode="registered_component", results=results, resolver_controls=controls)


def wallet():
    spec = M["wallet_archive"]
    archive = subprocess.check_output(["git", "-C", ROOT, "show", spec["git_object"]])
    assert digest(archive) == spec["sha256"]
    response = json.loads(archive)
    filename = response["ContractName"] + ".sol"
    source = response["SourceCode"]
    assert digest(source.encode()) == M["stage_inputs"]["wallet_source"]
    compiler = COMPILERS / "solc-0-4-10"
    checked(compiler / "soljson.js", M["stage_inputs"]["wallet_compiler"])
    # Request the original compiler's AST in memory; emit only declaration metadata.
    probe = """
const fs = require('node:fs');
const solc = require(process.argv[1]);
const {name, code, optimize} = JSON.parse(fs.readFileSync(0, 'utf8'));
const result = solc.compile({sources: {[name]: code}}, optimize ? 1 : 0);
const tree = result.sources[name].AST;
const host = tree.children.find(n => n.name === 'ContractDefinition' && n.attributes.name === 'WalletLibrary');
const signatures = host.children.filter(n => n.name === 'FunctionDefinition')
  .map(n => ({name:n.attributes.name, span:n.src}));
console.log(JSON.stringify({compiler:solc.version(), format:tree.name, compact:Boolean(tree.nodeType),
  abi:JSON.parse(result.contracts[name + ':WalletLibrary'].interface).length, signatures}));
"""
    proc = subprocess.run(["node", "--stack-size=4096", "-e", probe, str(compiler)], capture_output=True, text=True,
                          input=json.dumps(dict(name=filename, code=source, optimize=response["OptimizationUsed"] == "1")), check=True)
    info = json.loads(proc.stdout)
    return dict(case="WalletLibrary", compiler=info["compiler"], compact_ast=info["compact"],
                legacy_root=info["format"], abi_entries=info["abi"],
                registered_declarations=[s for s in info["signatures"] if s["name"] in {"initWallet","initMultiowned"}])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        rows = [unlock(), yield_handoff(Path(tmp)), pool_component(Path(tmp)), wallet()]
    if args.output:
        with args.output.open("x") as handle:
            json.dump(rows, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    elif rows != json.loads(checked(HERE / "stage-results.json", M["outputs"]["stage-results.json"])):
        raise SystemExit("逐阶段检查与冻结记录不符")
    print("Unlock", rows[0]["admissible_ids"], "/", rows[0]["distinct_citations"])
    print("Yield", rows[1]["with_direct_helpers"], len(rows[1]["direct_helper_documents"]))
    print("PoolTogether August", {k: v["matching_entries"] for k, v in rows[2]["results"].items()})
    print("WalletLibrary", rows[3]["legacy_root"], len(rows[3]["registered_declarations"]))

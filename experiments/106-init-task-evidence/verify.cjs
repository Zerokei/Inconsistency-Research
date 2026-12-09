"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { sha } = require("../73-smt-path-feasibility/ast.cjs");
const {
  compile,
  sourceUnit,
} = require("../75-authority-slot-writes/source.cjs");
const { indexSources } = require("./task-builder.cjs");
const original = require("../99-initialization-audit/syntax-fix/inputs.json");
const packets = require("./inputs.json");
const entries = require("../99-initialization-audit/syntax-fix/entries.json");
const manifest = require("./manifest.json");
const root = path.resolve(__dirname, "../..");
assert.equal(sha(fs.readFileSync(path.join(__dirname, "inputs.json"))), manifest.output_sha256);
const registryFiles = [
  "datasets/manifest.json",
  "misc/dataset-workbench/snapshots/manifest.v" +
    manifest.dependency_registry_version +
    ".json",
];
const registryBytes = registryFiles
  .filter((f) => fs.existsSync(path.join(root, f)))
  .map((f) => fs.readFileSync(path.join(root, f)))
  .find((b) => sha(b) === manifest.dependency_registry_sha256);
assert(registryBytes, "Missing dependency registry snapshot");
const registry = JSON.parse(registryBytes);
for (const ctx of manifest.compilation_contexts) {
  assert(
    registry.cases.some(
      (c) =>
        c.source_files.some(
          (s) =>
            s.path === ctx.registered_path &&
            s.sha256 === ctx.entrypoint_sha256,
        ) &&
        c.assets.some(
          (a) => a.path === ctx.source_bundle && a.sha256 === ctx.bundle_sha256,
        ),
    ),
  );
}
assert.deepEqual(Object.keys(packets), Object.keys(original));
for (const [k, p] of Object.entries(packets)) {
  const { source_evidence, ...old } = p;
  assert.deepEqual(old, original[k]);
  assert(source_evidence);
}
function evidence(file, contract, fn) {
  const sites = entries
    .flatMap((r) => r.instances)
    .filter(
      (s) => s.contract === contract && s.fn === fn && s.paths.includes(file),
    );
  assert.equal(sites.length, 1);
  return packets[sites[0].taskKey].source_evidence;
}
function checkDependency(e, name, substring) {
  assert.equal(e.resolution, "compiler_declarations");
  assert(
    e.dependencies.some((d) => d.name === name && d.source.includes(substring)),
    name,
  );
}
const bank = evidence(
  manifest.compilation_contexts[0].registered_path,
  "GymVaultsBank",
  "initialize",
);
checkDependency(bank, "initializer", "_setInitializedVersion(1)");
checkDependency(bank, "_setInitializedVersion", "require");
checkDependency(
  bank,
  "__Ownable_init_unchained",
  "_transferOwnership(_msgSender())",
);
checkDependency(bank, "_transferOwnership", "_owner = newOwner");
const unlock = evidence(
  manifest.compilation_contexts[1].registered_path,
  "Unlock",
  "initialize",
);
checkDependency(unlock, "initializer", "_initializing || !_initialized");
checkDependency(unlock, "__initializeOwnable", "_owner = sender");
function checkUse(e, slot, guard, uses) {
  const s = e.state_uses.find((v) => v.slot.name === slot);
  assert(s?.writes.length);
  const check = s.conditions.find(
    (g) => g.name === guard && g.predicate.includes(slot),
  );
  assert(check);
  assert.deepEqual(check.modifier_users.map((m) => m.name).sort(), uses.sort());
  for (const method of [guard, ...uses])
    assert(
      e.consumers.some((c) => c.name === method && c.source.includes("{")),
    );
}
const cases = "datasets/test_cases/";
checkUse(
  evidence(
    cases +
      "dc-bsc-0xa608985f5b40cdf6862bec775207f84280a91e3a-01-report/buggy/MainContractFlattened.sol",
    "NGFSToken",
    "delegateCallReserves",
  ),
  "_uniswapV2Proxy",
  "setProxySync",
  [],
);
checkUse(
  evidence(
    cases + "pooltogether-prize-m6/buggy/PrizePool.4bc8a12b.sol",
    "PrizePool",
    "setDrawManager",
  ),
  "drawManager",
  "onlyDrawManager",
  ["withdrawReserve", "closeDraw"],
);
for (const dir of ["vader-h14", "vader-m1", "vader-m11"])
  checkUse(
    evidence(cases + dir + "/buggy/Pools.sol", "Factory", "init"),
    "POOLS",
    "onlyPOOLS",
    ["deploySynth", "mintSynth"],
  );

// Same names in another contract and in local parameters must not join to the write.
const fixture = `pragma solidity ^0.8.0;
contract Alpha {
  address key;
  function record(address x) external { key=x; }
  modifier member() { require(key==msg.sender); _; }
  function change() external member {}
  function shadow(address key) external view { require(key==msg.sender); }
}
contract Beta {
  address key;
  function unrelated() external view { require(key==msg.sender); }
}`;
for (const typed of [true, false]) {
  const tree = compile("0.8.17", fixture, !typed);
  const opts = { file: "Fixture.sol", sha: sha(fixture), typed };
  const u = sourceUnit(
    opts,
    Buffer.from(fixture),
    tree,
    typed ? "typed" : "syntax",
  );
  const e = indexSources([u])({
    sha: opts.sha,
    contract: "Alpha",
    fn: "record",
    line: 4,
  });
  checkUse(e, "key", "member", ["change"]);
  assert.deepEqual(
    e.state_uses.flatMap((s) => s.conditions.map((c) => c.name)),
    ["member"],
  );
}
console.log(
  "Verified frozen 119 packets, both registered dependency bundles, five mechanisms / seven finding projections, and shadow controls in typed and syntax modes.",
);

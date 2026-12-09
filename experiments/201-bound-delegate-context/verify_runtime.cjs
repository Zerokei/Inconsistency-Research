// Offline comparison of both registered implementations with archived Polygon code.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const root = path.resolve(__dirname, "../..");
const solc = require(path.join(root, "experiments/17-generic-expansion-validation/environment/solcjs/node_modules/solc-0-5-16"));
const run = path.join(root, "misc/dataset-workbench/source-supplement-runs/20261125-phoenix-router");
const read = p => JSON.parse(fs.readFileSync(p));
const plan = read(path.join(run, "plan.json"));
const caseDir = path.join(root, "datasets/test_cases", plan.case_id);
const assets = path.join(caseDir, "description/assets");
const snap = read(path.join(assets, "storage-snapshots/block-40067322-r1.json"));
const trace = read(path.join(assets, "getter-trace.json"));
const verification = read(path.join(run, "files/verification.json"));
const word = snap.storage[0].word;
const [hop] = trace.call.calls;
assert.equal(hop.type, "DELEGATECALL");
assert.equal(trace.call.to, snap.instances.pool.address);
assert.equal(hop.from, trace.call.to);
assert.equal(hop.output, word);
assert.equal(trace.call.output, word);
assert.equal(BigInt(word), BigInt(snap.instances.router.address));
assert.ok(solc.version().startsWith(verification.compilation.compilerVersion));
for (const [key, upstream, name] of [
  ["pool", "leveragedPool.sol", "leveragedPool"], ["library", "UniSwapRouter.sol", "UniSwapRouter"],
]) {
  const instance = snap.instances[key === "pool" ? "pool" : "router"];
  const content = fs.readFileSync(path.join(caseDir, instance.source_unit), "utf8");
  const historic = read(path.join(run, "files", key+"-runtime.json"));
  for (const [field, value] of Object.entries(snap.at)) {
    assert.equal(historic[field], value);
    assert.equal(trace[field], value);
  }
  assert.equal(name, instance.contract);
  if (key === "library") {
    assert.equal(historic.runtime, verification.runtimeBytecode.onchainBytecode);
    assert.equal(verification.sources[upstream].content, content);
    assert.equal(historic.address.toLowerCase(), instance.address);
  } else {
    assert.equal(historic.address, hop.to);
  }
  const compiled = JSON.parse(solc.compile(JSON.stringify({
    language:"Solidity", sources:{[upstream]:{content}},
    settings:{optimizer:{enabled:true,runs:200},outputSelection:{"*":{"*":[
      "evm.deployedBytecode.object", "evm.methodIdentifiers", "storageLayout"
    ]}}}
  })));
  const contract = compiled.contracts[upstream][name];
  // These solc 0.5.16 deployments carry a CBOR trailer and a two-byte length.
  function executable(code) {
    const bytes = Buffer.from(code, "hex");
    const size = bytes.readUInt16BE(bytes.length - 2);
    const start = bytes.length - size - 2;
    assert.ok(start > 0 && size > 0 && (bytes[start] >> 5) === 5);
    return bytes.subarray(0, start);
  }
  assert.deepEqual(executable(contract.evm.deployedBytecode.object), executable(historic.runtime.slice(2)));
  if (key === "pool") {
    assert.equal("0x"+contract.evm.methodIdentifiers["phxSwapLib()"], trace.call.input);
    assert.equal(trace.call.input, hop.input);
    const field = contract.storageLayout.storage.find(f => f.label === "phxSwapLib");
    assert.equal(BigInt(field.slot), BigInt(snap.storage[0].slot));
    assert.equal(field.offset, 0);
    assert.equal(field.type, "t_address");
  }
}
console.log("Historical proxy getter, slot and both executable runtime comparisons passed.");

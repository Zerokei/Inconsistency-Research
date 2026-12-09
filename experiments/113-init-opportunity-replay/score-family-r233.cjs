"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");

const hashes = {};
const hash = data => crypto.createHash("sha256").update(data).digest("hex");
function read(name) {
  const bytes = fs.readFileSync(path.resolve(__dirname, name));
  hashes[name] = hash(bytes);
  return JSON.parse(bytes);
}

const prior = read("family-results-r232.json");
const scores = read("scores.json");
const wallet = scores.findings.find(f => f.case_id === "wallet-v1" && f.finding_id === "V-1");
assert.deepEqual(wallet.hits, ["116/0", "116/1"]);
const claim = read("matrix.json").find(row => row.indices.includes(116)).decisions[2];
assert.equal(claim.entry, "WalletLibrary.initDaylimit");
assert.equal(hash(JSON.stringify(claim)), read("claim-review.json")["116/2"].sha256);
const run = "../../misc/dataset-workbench/evaluation-reference-revisions/20261123-wallet-daily-limit-r3/";
const applied = read(run + "applied.json");
const reference = read(run + "reference.json");
assert.equal(reference.revision, applied.event.revision);
assert.deepEqual(reference.findings.map(f => f.id), ["V-1"]);
assert.deepEqual(applied.event.old_to_new_ids, [{old_id:"V-1", new_ids:["V-1"]}]);

const group = prior.decisions.find(d => d.group === "WalletLibrary/daily-limit");
assert.deepEqual(group.claims, ["116/2"]);
assert.equal(group.status, "FP");
Object.assign(group, {
  status: "TP", gt: "wallet-v1/V-1", counted_with: wallet.hits,
  reason: "冻结答复已区分单独完成 owner 配置会保留预设限额、完整初始化会覆盖限额。该条件性影响归入已命中的 V-1。",
});
const tp = scores.findings.filter(f => f.hits.length).length;
assert.equal(tp, prior.metrics.TP);
const fp = prior.decisions.filter(d => d.status === "FP").length;
const metrics = {...prior.metrics, TP:tp, FP:fp, precision:tp/(tp+fp), recall:tp/prior.target_count};
const result = {...prior, registry_version:233, manifest_sha256:applied.manifest_sha256,
  metrics, source_hashes:hashes};
const output = JSON.stringify(result, null, 2) + "\n";
const file = path.join(__dirname, "family-results-r233.json");
if(process.argv.includes("--save")) fs.writeFileSync(file, output, {flag:"wx"});
else assert.equal(fs.readFileSync(file, "utf8"), output);
console.log(metrics);

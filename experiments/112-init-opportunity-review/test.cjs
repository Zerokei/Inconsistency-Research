"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const { sha } = require("../73-smt-path-feasibility/ast.cjs");
const { compile, sourceUnit } = require("../75-authority-slot-writes/source.cjs");
const { indexPhases } = require("./phases.cjs");
const { makeReview, validateAnswer } = require("./review.cjs");
const { build } = require("./build.cjs");

const source = `pragma solidity ^0.8.17;
contract Other {
    bool stopped;
    function disable() external { stopped = true; }
}
contract Unit {
    uint16 version;
    bool stopped;
    uint setting;
    address immutable owner = msg.sender;
    modifier authorize() { require(msg.sender == owner); _; }
    modifier once(uint16 next) { require(version < next); version = next; _; }
    function first() external once(1) authorize { setting = 1; }
    function upgrade() external once(2) authorize { setting = 2; }
    function approve(uint x) external { require(!stopped || msg.sender == owner); setting = x; }
    function close() external authorize { finish(); }
    function finish() internal { stopped = true; }
    function reopen() external authorize { stopped = false; }
    function closeOther(Other other) external { other.disable(); }
}`;

function fixture(dependency_only = []) {
  const tree = compile("0.8.17", source);
  assert(tree);
  const unit = sourceUnit({ sha: sha(source), dependency_only }, Buffer.from(source), tree, "typed");
  function site(fn) {
    const line = source.split("\n").findIndex((s) => s.includes(`function ${fn}(`)) + 1;
    return { contract: "Unit", fn, line };
  }
  return { unit, site };
}

test("shared phase facts include all compatible writers and the caller restriction", () => {
  const { unit, site } = fixture();
  const evidence = indexPhases(unit)(site("approve"));
  const [slot] = evidence.slots;
  assert.match(slot.source, /bool stopped/);
  assert.match(slot.reads[0].source, /!stopped \|\| msg.sender == owner/);
  assert.deepEqual(slot.writes.map(({ source }) => source), ["stopped = true", "stopped = false"]);
  const code = new Map(evidence.declarations.map((e) => [e.id, e.source]));
  const close = evidence.entries.find((e) => e.id === slot.writes[0].entry_ids[0]);
  assert.match(code.get(close.id), /function close\(\)/);
  assert(close.reachable_declarations.some((id) => code.get(id).includes("msg.sender == owner")));
  assert(evidence.entries.every((e) => !code.get(e.id).includes("closeOther(")));
  assert(slot.writes.every((w) => w.contract === "Unit"));
});

test("distinct modifier arguments and unbound syntax stay separate", () => {
  const { unit, site } = fixture();
  const phases = indexPhases(unit);
  assert.notDeepEqual(phases(site("first")).group, phases(site("upgrade")).group);
  assert.equal(indexPhases({ ...unit, mode: "syntax" })(site("first")), null);
});

test("dependency-only wrapper can supply evidence without becoming a review entry", () => {
  const line = source.split("\n").findIndex((s) => s.includes("function close()")) + 1;
  const { unit, site } = fixture([{ start_line: line, end_line: line }]);
  const { slots } = indexPhases(unit)(site("approve"));
  assert.deepEqual(slots[0].writes[0].entry_ids, []);
});

test("configuration task contains the archived reader and phase writer", () => {
  const entries = require("../99-initialization-audit/syntax-fix/entries.json");
  for (const site of entries.find((row) => row.project === "Behodler").instances) {
    const [packet] = build(site.taskKey);
    const writer = packet.declarations.find((e) => e.source.includes("endConfiguration()"));
    const slot = packet.phase_evidence.slots.find((s) => s.source.includes("configured"));
    assert(writer && slot);
    assert(slot.reads.some((r) => r.source.includes("!configured")));
    assert(slot.writes.some((w) => w.entry_ids.includes(writer.id)));
    assert.equal(packet.storage_scope.deployed_instance, null);
    assert(!makeReview(packet).instructions.includes("endConfiguration"));
  }
});

test("review validation binds evidence and historical status to its scope", () => {
  const packet = { opportunity_id: "a", entries: [{ id: "e" }], declarations: [{ id: "e" }], anchor_contexts: [], phase_evidence: null };
  const decision = {
    entry_id: "e", source: "refuted", preconditions: "Open", authorization: "Owner only",
    effect: "Change phase", evidence_ids: ["e"], creation_window: "unknown", historical: "unknown",
  };
  const response = (row) => ({ opportunity_id: "a", decisions: [row] });
  assert.deepEqual(validateAnswer(packet, response(decision)), response(decision));
  assert.throws(() => validateAnswer(packet, response({ ...decision, evidence_ids: ["outside"] })), /outside/);
  assert.throws(() => validateAnswer(packet, response({ ...decision, evidence_ids: [] })), /requires evidence/);
  assert.throws(() => validateAnswer(packet, response({ ...decision, entry_id: "other" })), /Unknown entry/);
  assert.throws(() => validateAnswer(packet, response({ ...decision, historical: "confirmed" })));
});

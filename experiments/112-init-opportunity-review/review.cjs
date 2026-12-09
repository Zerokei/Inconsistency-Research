"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const instructions = fs.readFileSync(path.join(__dirname, "prompt.txt"), "utf8");

const decisions = ["established", "refuted", "unresolved", "out_of_scope"];
const windows = ["closed_by_creation", "open_under_source_conditions", "unknown"];
const string = { type: "string" };
const decisionFields = {
  entry_id: string,
  source: { type: "string", enum: decisions },
  preconditions: string,
  authorization: string,
  effect: string,
  evidence_ids: { type: "array", items: string },
  creation_window: { type: "string", enum: windows },
  historical: { type: "string", enum: ["unknown"] },
};
const schema = {
  type: "object",
  additionalProperties: false,
  properties: {
    opportunity_id: string,
    decisions: {
      type: "array",
      items: {
        type: "object",
        additionalProperties: false,
        properties: decisionFields,
        required: Object.keys(decisionFields),
      },
    },
  },
  required: ["opportunity_id", "decisions"],
};

function evidenceIds(packet) {
  const ids = [...packet.declarations.map(({ id }) => id), ...packet.anchor_contexts.map(({ source_task }) => source_task)];
  for (const context of packet.anchor_contexts) ids.push(...context.archived_source_excerpts.map(({ id }) => id));
  for (const gate of packet.phase_evidence?.gates || []) ids.push(gate.id);
  for (const { id, reads, writes } of packet.phase_evidence?.slots || []) {
    ids.push(id, ...reads.map((r) => r.id), ...writes.map((w) => w.id));
  }
  return new Set(ids);
}

function makeReview(packet) {
  return { instructions, input: packet, schema };
}

function validateAnswer(packet, response) {
  assert.equal(response.opportunity_id, packet.opportunity_id);
  assert.deepEqual(Object.keys(response).sort(), [...schema.required].sort());
  assert(Array.isArray(response.decisions) && response.decisions.length > 0, "Provide a scoped decision");
  const validEntries = new Set(packet.entries.map(({ id }) => id));
  const validEvidence = evidenceIds(packet);
  const seen = new Set();
  for (const row of response.decisions) {
    assert.deepEqual(Object.keys(row).sort(), Object.keys(decisionFields).sort());
    assert(validEntries.has(row.entry_id), "Unknown entry in this opportunity");
    assert(decisions.includes(row.source) && windows.includes(row.creation_window));
    assert.equal(row.historical, "unknown");
    for (const field of ["preconditions", "authorization", "effect"]) {
      assert(typeof row[field] === "string" && row[field].trim(), `Missing ${field}`);
    }
    assert(Array.isArray(row.evidence_ids) && row.evidence_ids.every((id) => validEvidence.has(id)), "Evidence outside the packet");
    if (["established", "refuted"].includes(row.source)) assert(row.evidence_ids.length, "Decision requires evidence");
    const claim = JSON.stringify([row.entry_id, row.effect.trim()]);
    assert(!seen.has(claim), "Duplicate effect decision");
    seen.add(claim);
  }
  return response;
}

module.exports = { makeReview, validateAnswer };

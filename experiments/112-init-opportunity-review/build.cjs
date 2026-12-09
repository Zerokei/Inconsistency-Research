"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { gunzipSync } = require("node:zlib");
const { sha } = require("../73-smt-path-feasibility/ast.cjs");
const { root, prepare } = require("../75-authority-slot-writes/source.cjs");
const { indexPhases } = require("./phases.cjs");
const { makeReview, validateAnswer } = require("./review.cjs");
const manifest = require("./manifest.json");

function pinned(name, digest = manifest.inputs[name]) {
  const bytes = fs.readFileSync(path.join(root, name));
  assert.equal(sha(bytes), digest, name);
  return bytes;
}

function byEntry(entries) {
  return new Map(entries.flatMap(({ instances }) => instances.map((site) => [site.taskKey, site])));
}

function loadSources() {
  const parent = "experiments/99-initialization-audit/syntax-fix/";
  const registry = gunzipSync(pinned("experiments/99-initialization-audit/registry-213.json.gz"));
  assert.equal(sha(registry), manifest.registry_sha256);
  const inventory = JSON.parse(registry);
  assert.equal(inventory.registry_version, manifest.registry_version);
  const sources = new Map(inventory.cases.filter(({ directory }) => directory.startsWith("datasets/test_cases/"))
    .flatMap(({ source_files }) => source_files.map((file) => [file.path, file])));
  const scope = JSON.parse(pinned(parent + "scope.json"));
  assert.equal(scope.registry_sha256, manifest.registry_sha256);
  const sites = byEntry(JSON.parse(pinned(parent + "entries.json")));
  const contexts = JSON.parse(pinned("experiments/109-init-configuration-uses/inputs.json"));
  assert.equal(sites.size, Object.keys(contexts).length);
  return { sites, sources, scope, contexts };
}

function creationCards(sites, sources) {
  const supplement = "experiments/101-creation-evidence-delivery/";
  const archive = JSON.parse(pinned(supplement + "manifest.json"));
  assert.equal(archive.registry_sha256, manifest.registry_sha256);
  for (const [file, digest] of Object.entries(archive.source_sha256)) pinned(file, digest);
  const sourcePackets = JSON.parse(pinned("experiments/99-initialization-audit/syntax-fix/inputs.json", archive.parent_inputs_sha256));
  const cards = JSON.parse(pinned(supplement + "packets.json", archive.artifacts["packets.json"]));
  const result = new Map();
  // Match exact archived entry text and its registered source, using no evaluation artifact.
  for (const { entry_packet, cards: evidence } of Object.values(cards)) {
    const matches = [...sites].filter(([key, site]) =>
      JSON.stringify(sourcePackets[key]) === JSON.stringify(entry_packet) &&
      site.paths.some((file) => sources.get(file)?.sha256 === site.sha));
    assert.equal(matches.length, 1, "Ambiguous archived source excerpts");
    const [[key]] = matches;
    result.set(key, Object.values(evidence).map((card) => ({ id: sha(JSON.stringify([key, card])), ...card })));
  }
  return result;
}

function build(onlyTask = null) {
  const { sites, sources, scope, contexts } = loadSources();
  const extraCreation = creationCards(sites, sources);
  if (onlyTask) assert(sites.has(onlyTask), "Unknown frozen entry");
  const grouped = new Map();
  const processed = new Set();
  for (const unit of scope.units) {
    const entries = [...sites.values()].filter((site) => site.sha === unit.sha &&
      (!onlyTask || sites.get(onlyTask).sha === unit.sha));
    if (!entries.length) continue;
    for (const file of unit.paths) {
      const registration = sources.get(file);
      assert.equal(registration?.sha256, unit.sha, file);
      if (registration.target_scope) assert.equal(registration.target_scope.source_sha256, unit.sha);
      assert.deepEqual(registration.target_scope?.dependency_only_sections || [], unit.dependency_only, file);
    }
    const phases = indexPhases(prepare(unit, process.env.AUTHORITY_AST_CACHE));
    for (const site of entries) {
      assert(!processed.has(site.taskKey));
      processed.add(site.taskKey);
      const evidence = phases(site);
      const id = sha(JSON.stringify([site.sha, site.contract, evidence?.group || site.taskKey]));
      if (!grouped.has(id)) {
        grouped.set(id, {
          opportunity_id: id,
          storage_scope: {
            source_sha256: unit.sha,
            source_paths: unit.paths,
            target_scope: sources.get(unit.paths[0]).target_scope || null,
            declaration_contract: site.contract,
            deployed_instance: null,
          },
          phase_evidence: evidence ? { gates: evidence.gates, slots: evidence.slots } : null,
          entries: [],
          declarations: [],
          anchor_contexts: [],
        });
      }
      const packet = grouped.get(id);
      const old = contexts[site.taskKey];
      const helpers = evidence ? [] : old.related.map((helper) => ({ id: sha(JSON.stringify([site.sha, helper])), ...helper }));
      const linked = evidence?.entries || [{ id: site.taskKey, reachable_declarations: helpers.map(({ id }) => id) }];
      const declarations = evidence?.declarations || [{ id: site.taskKey, ...old.entry }, ...helpers];
      for (const entry of linked) {
        if (!packet.entries.some(({ id }) => id === entry.id)) packet.entries.push(entry);
      }
      for (const declaration of declarations) {
        if (!packet.declarations.some(({ id }) => id === declaration.id)) packet.declarations.push(declaration);
      }
      packet.anchor_contexts.push({
        source_task: site.taskKey,
        entry_line: site.line,
        constructor_evidence: old.constructors,
        creation_sites: old.creation_sites,
        state_declarations: old.state,
        archived_source_excerpts: extraCreation.get(site.taskKey) || [],
        source_evidence: old.source_evidence,
      });
    }
  }
  assert.equal(processed.size, onlyTask ? [...sites.values()].filter((site) => site.sha === sites.get(onlyTask).sha).length : sites.size);
  const packets = [...grouped.values()];
  return onlyTask ? packets.filter(({ anchor_contexts }) => anchor_contexts.some(({ source_task }) => source_task === onlyTask)) : packets;
}

if (require.main === module) {
  const [action, key, answer] = process.argv.slice(2);
  if (action === "--entry" && key && !answer) {
    const [packet] = build(key);
    console.log(JSON.stringify(makeReview(packet), null, 2));
  } else if (action === "--validate" && key && answer) {
    const [packet] = build(key);
    validateAnswer(packet, JSON.parse(fs.readFileSync(answer)));
    console.log(`Valid review for ${packet.opportunity_id}`);
  } else if (action === "--verify" && !key) {
    const packets = build();
    const identity = sha(JSON.stringify(packets.map(makeReview)));
    assert.equal(identity, manifest.review_inputs_sha256);
    console.log(`${packets.length} opportunities; ${identity}`);
  } else {
    throw Error("Use --verify, --entry <frozen task key> or --validate <frozen task key> <answer.json>");
  }
}

module.exports = { build };

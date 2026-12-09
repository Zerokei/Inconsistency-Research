"use strict";
const fs = require("node:fs"),
  path = require("node:path"),
  zlib = require("node:zlib");
const assert = require("node:assert/strict");
const { compiler, sha } = require("../73-smt-path-feasibility/ast.cjs");
const {
  root,
  prepare,
  sourceUnit,
} = require("../75-authority-slot-writes/source.cjs");
const { indexSources } = require("./task-builder.cjs");
const manifest = require("../106-init-task-evidence/manifest.json");
const parent = path.resolve(__dirname, "../99-initialization-audit/syntax-fix");
function checked(file, hash) {
  const bytes = fs.readFileSync(file);
  assert.equal(sha(bytes), hash, file);
  return bytes;
}
function original(name) {
  return JSON.parse(checked(path.join(parent, name), manifest.parents[name]));
}
function compiled(spec, unit) {
  const bundle = checked(
    path.join(root, spec.source_bundle),
    spec.bundle_sha256,
  );
  const context = JSON.parse(zlib.gunzipSync(bundle));
  for (const field of [
    "entrypoint",
    "entrypoint_sha256",
    "compiler",
    "remappings",
  ])
    assert.deepEqual(context[field], spec[field]);
  const sources = context.sources;
  assert.deepEqual(Object.keys(sources).sort(), Object.keys(spec.files).sort());
  assert.equal(spec.files[spec.entrypoint], unit.sha);
  for (const [name, src] of Object.entries(sources))
    assert.equal(sha(src.content), spec.files[name], name);
  const settings = {
    remappings: spec.remappings,
    outputSelection: { "*": { "": ["ast"] } },
  };
  const output = JSON.parse(
    compiler(spec.compiler).compile(
      JSON.stringify({ language: "Solidity", sources, settings }),
    ),
  );
  const errors = output.errors?.filter((x) => x.severity === "error") || [];
  assert.equal(
    errors.length,
    0,
    errors.map((x) => x.formattedMessage).join("\n"),
  );
  return Object.entries(output.sources).map(([file, { ast }]) =>
    sourceUnit(
      {
        file,
        sha: spec.files[file],
        typed: true,
      },
      Buffer.from(sources[file].content),
      ast,
      "typed",
    ),
  );
}
function build() {
  const packets = original("inputs.json"),
    entries = original("entries.json"),
    scope = original("scope.json");
  assert.equal(scope.registry_sha256, manifest.registry_sha256);
  const groups = new Map();
  for (const entry of entries)
    for (const site of entry.instances) {
      if (!groups.has(site.sha)) groups.set(site.sha, []);
      groups.get(site.sha).push(site);
    }
  const done = new Set();
  for (const unit of scope.units) {
    const sites = groups.get(unit.sha);
    if (!sites) continue;
    for (const p of unit.paths) checked(path.join(root, p), unit.sha);
    const spec = manifest.compilation_contexts.find(
      (x) =>
        x.entrypoint_sha256 === unit.sha &&
        unit.paths.includes(x.registered_path),
    );
    let views;
    if (spec) views = compiled(spec, unit);
    else {
      const u = prepare(unit, process.env.AUTHORITY_AST_CACHE);
      u.file = unit.paths[0].split("/buggy/").pop();
      u.typed = ["pinned_typed", "typed"].includes(u.mode);
      views = [u];
    }
    const enrich = indexSources(views);
    for (const site of sites.filter((s) =>
      s.paths.some((p) => unit.paths.includes(p)),
    )) {
      assert(!done.has(site.taskKey) && packets[site.taskKey]);
      done.add(site.taskKey);
      packets[site.taskKey].source_evidence = enrich(site);
    }
  }
  assert.equal(done.size, Object.keys(packets).length);
  return packets;
}
if (require.main === module) {
  const data = JSON.stringify(build(), null, 2) + "\n",
    file = path.join(__dirname, "inputs.json");
  if (process.argv[2] === "--verify")
    assert(fs.readFileSync(file).equals(Buffer.from(data)));
  else fs.writeFileSync(file, data);
  console.log(
    "Task packets:",
    Object.keys(JSON.parse(data)).length,
    "SHA-256:",
    sha(data),
  );
}
module.exports = { build };

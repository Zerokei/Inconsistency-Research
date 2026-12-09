"use strict";
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const {parseArgs} = require("node:util");

const root = path.resolve(__dirname, "../..");
const sha = data => createHash("sha256").update(data).digest("hex");
const read = file => JSON.parse(fs.readFileSync(file, "utf8"));
const write = (file, data) => fs.writeFileSync(file, JSON.stringify(data) + "\n", {flag:"wx"});

function loadSources(project) {
  return project.source_files.map(spec => {
    const full = fs.realpathSync(path.resolve(root, spec.path));
    assert(full.startsWith(root + path.sep), "Source outside repository");
    const bytes = fs.readFileSync(full);
    assert.equal(sha(bytes), spec.sha256, spec.path);
    const text = bytes.toString("utf8");
    assert(Buffer.from(text).equals(bytes), "Source is not UTF-8");
    assert(Object.hasOwn(spec, "target_scope"), "Missing source scope");
    if (spec.target_scope !== null) {
      const scope = spec.target_scope;
      assert.equal(scope.schema_version, 1);
      assert.equal(scope.source_sha256, spec.sha256);
      const lines = text.match(/[^\n]*\n|[^\n]+$/g) || [];
      for (const segment of scope.dependency_only_sections) {
        assert(segment.start_line >= 1 && segment.start_line <= segment.end_line && segment.end_line <= lines.length);
        assert.equal(sha(lines.slice(segment.start_line - 1, segment.end_line).join("")), segment.sha256);
      }
    }
    return {...spec, text};
  });
}

function buildProject(project, sources, savePacket) {
  const {detect} = require("./detector.cjs");
  const {buildTasks, sourceAliases} = require("./task-builder.cjs");
  const detected = detect(sources);
  const tasks = buildTasks(sources, detected, {scopeId: project.project_id});
  const aliases = sourceAliases(sources);
  const summaries = [];
  for (const task of tasks) {
    const bytes = Buffer.from(JSON.stringify(task) + "\n");
    savePacket?.(task.id, bytes);
    const originalSpan = span => {
      if (!span) return null;
      assert(Object.hasOwn(aliases, span.path), "Unknown neutral source reference");
      return {...span, path: aliases[span.path]};
    };
    summaries.push({
      id:task.id, packet_sha256:sha(bytes), receiver:task.receiver, signature:task.signature,
      entry:originalSpan(task.entry), coverage:task.coverage,
      edges:task.edges.map(edge => ({caller:edge.caller, signature:edge.signature, site:originalSpan(edge.site)})),
      evidence:task.evidence.map(({source, ...metadata}) => originalSpan(metadata))
    });
  }
  assert.equal(new Set(summaries.map(task => task.id)).size, summaries.length, "Duplicate task ID");
  return {project_id:project.project_id, candidates:detected.candidates, tasks:summaries,
          unresolved_count:detected.unresolved.length, unresolved:detected.unresolved};
}

function main() {
  const {values} = parseArgs({options:{out:{type:"string"},project:{type:"string"},packets:{type:"boolean"}}});
  if (!values.out) throw Error("Usage: node build.cjs --out NEW_DIRECTORY [--project ID] [--packets]");
  const cfg = read(path.join(__dirname, "manifest.json"));
  const inventoryPath = path.join(__dirname, "inventory.json");
  const inv = read(inventoryPath);
  assert.equal(inv.registry_sha256, cfg.registry_sha256);
  assert.equal(inv.registry_version, cfg.registry_version);
  if (cfg.inventory_sha256) assert.equal(sha(fs.readFileSync(inventoryPath)), cfg.inventory_sha256);
  const projects = inv.projects.filter(p => !values.project || p.project_id === values.project);
  assert(projects.length, "Unknown project");
  const out = path.resolve(values.out);
  if (fs.existsSync(out)) throw Error("Output already exists: " + out);
  fs.mkdirSync(path.dirname(out), {recursive:true});
  const tmp = fs.mkdtempSync(out + ".partial-");
  const result = {experiment:116, registry_version:inv.registry_version, projects:[]};
  const packetDir = path.join(tmp, "packets");
  if (values.packets) fs.mkdirSync(packetDir);
  try {
    for (const project of projects) {
      const save = (id, bytes) => {
        assert(/^[\w.-]+$/.test(id));
        fs.writeFileSync(path.join(packetDir, id + ".json"), bytes, {flag:"wx"});
      };
      const row = buildProject(project, loadSources(project), values.packets ? save : undefined);
      result.projects.push(row);
      console.log(project.project_id, row.candidates.length, "candidates,", row.tasks.length, "packets");
    }
    write(path.join(tmp, "summary.json"), result);
    fs.renameSync(tmp, out);
  } catch (error) {
    // Only remove this process's private, incomplete directory.
    fs.rmSync(tmp, {recursive:true,force:true});
    throw error;
  }
}
if (require.main === module) main();
module.exports = {buildProject, loadSources};

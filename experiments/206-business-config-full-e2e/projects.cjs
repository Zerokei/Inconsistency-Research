'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {sha, walk} = require('../73-smt-path-feasibility/ast.cjs');
const {root, sourceUnit} = require('../75-authority-slot-writes/source.cjs');
const {entryFacts} = require('../182-business-config-compiler-facts/build.cjs');
const {documents} = require('../183-business-config-corpus/packet.cjs');
const {enrich} = require('../187-caller-independent-write/stage.cjs');
const {analyze} = require('../204-fixed-slot-call-targets/detector.cjs');
const {compileProject} = require('../192-business-config-project-ast/compile.cjs');
const compiled = require('../192-business-config-project-ast/manifest.json');
const {ownerProof} = require('../193-repaired-project-e2e/owner.cjs');

// The reviewers cite integer line numbers. Place the primary file first and assign
// disjoint line ranges to imports; retain a reversible map to the archived files.
// This view is used after candidate selection, only for proofs and review documents.
function reviewView(target, units) {
  const archive = JSON.parse(fs.readFileSync(path.join(root, 'datasets/test_cases', target.case_id, target.archive)));
  const inputs = (archive.stdJsonInput ?? archive).sources;
  const chunks = [], nodes = [], files = [];
  let byteOffset = 0, firstLine = 1;
  for (const u of [...units].sort((a, b) => Number(a.added) - Number(b.added))) {
    const name = u.tree.absolutePath;
    const code = inputs[name].content;
    assert.equal(sha(code), u.sha);
    const count = code.split('\n').length;
    files.push({name, sha: u.sha, firstLine, lastLine: firstLine + count - 1});
    const tree = structuredClone(u.tree);
    for (const n of walk(tree)) {
      const [start, length, file] = n.src.split(':');
      n.src = [Number(start) + byteOffset, length, file].join(':');
    }
    nodes.push(...tree.nodes);
    chunks.push(code);
    byteOffset += Buffer.byteLength(code) + 1;
    firstLine += count;
  }
  const code = chunks.join('\n');
  const view = sourceUnit({sha: target.source_sha256}, Buffer.from(code), {nodeType: 'SourceUnit', nodes}, 'typed');
  return {code, view, files};
}

const inventory = [], packets = {}, owners = [], sourceProofs = {}, projects = [];
for (const target of compiled.targets) {
  const {sources, units} = compileProject(target);
  assert.equal(sha(JSON.stringify({sources}) + '\n'), target.ast_json_sha256);
  const rows = analyze(units).B;
  const {view, code, files} = reviewView(target, units);
  const all = new Map([...walk(view.tree)].map(n => [n.id, n]));
  const host = view.tree.nodes.find(n => n.nodeType === 'ContractDefinition' && n.name === target.contract);
  const chain = host.linearizedBaseContracts.map(id => all.get(id));
  const entries = new Map();
  for (const r of rows) {
    // Main-file writes and declarations retain precisely the 191 coordinates.
    assert.equal(r.instance, target.contract);
    assert.equal(r.source, target.source_sha256);
    assert.equal(r.writeSource, r.source);
    assert.equal(r.declaration[0], r.source);
    const key = sha(JSON.stringify([r.source, r.instance, r.entryLine, r.entry]));
    if (!entries.has(key)) entries.set(key, {key, source:r.source, instance:r.instance,
      entry:r.entry, entryLine:r.entryLine, evidence:[]});
    entries.get(key).evidence.push({field:r.field, declaration:r.declaration, writer:r.writer,
      write:r.writeLine, ...(r.writeForm && {writeForm:r.writeForm}), ...(r.storageSlot && {storageSlot:r.storageSlot}), ...(r.decodeComponent && {decodeLine:r.decodeLine, decodeComponent:r.decodeComponent}), origin:r.origin, keys:r.keys, status:r.status, uses:r.uses});
  }
  projects.push({contract:target.contract, files, candidates:[...entries.keys()]});
  for (const row of entries.values()) {
    const {key, instance, entry, entryLine} = row;
    inventory.push(row);
    const facts = entryFacts(view, compiled.compiler.split('+')[0], instance, entryLine, entry);
    const docLines = documents(view, host, code)[0].lines;
    const docs = files.map(f => ({file:f.sha.slice(0, 12), lines:docLines.filter(line => {
      const number = parseInt(line, 10);
      return number >= f.firstLine && number <= f.lastLine;
    })})).filter(d => d.lines.length);
    const position = [row.source.slice(0, 12), entryLine, entry];
    packets[key] = {question:'公开入口是否允许无相应权限的调用者配置所列外部调用目标？根据给定代码核对实际调用及业务影响。',
      compiler_entry:facts, observations:{instance, entry:position, fields:row.evidence}, documents:docs};
    const fn = chain.flatMap(c => c.nodes).find(n => n.nodeType === 'FunctionDefinition' &&
      n.name === entry && view.lineAt(n) === entryLine);
    const owner = row.evidence.every(e => e.status === 'caller_gate_review') && ownerProof(fn, chain, all);
    if (owner) {
      const line = view.lineAt(owner);
      const f = files.find(f => line >= f.firstLine && line <= f.lastLine);
      owners.push([key, instance + '.' + entry, f.name, line - f.firstLine + 1]);
    } else {
      const state = {compiler_entry:facts, entry:position, relations:row.evidence};
      sourceProofs[key] = enrich(state, view).source_proofs;
    }
  }
}
process.stdout.write(JSON.stringify({projects, inventory, packets, owners, sourceProofs}));

'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { gunzipSync } = require('node:zlib');
const { sha, span, walk } = require('../73-smt-path-feasibility/ast.cjs');
const { root, sourceUnit, compile } = require('../75-authority-slot-writes/source.cjs');
const { analyze } = require('../180-business-config-address/detector.cjs');
const previous = path.join(__dirname, '../180-business-config-address');

const question = '公开入口能否由缺乏相应权限的发起人决定所列业务配置地址，进而改变本实例的记账、定价、结算资产或款项归属？结合使用范围，核对写入的实际受益主体、授权来源、正常配置流程及该入口的有效限制。';

function sourceLines(code) {
  // Preserve Solidity strings, source line numbers and token separation.
  return code.replace(/\/\/[^\n]*|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'/g,
    part => part.startsWith('/') ? part.replace(/[^\n]/g, ' ') : part).split('\n');
}

function documents(u, host, code) {
  const defs = u.tree.nodes.filter(n => n.nodeType === 'ContractDefinition');
  const ids = new Set(host.linearizedBaseContracts);
  const selected = new Set();
  const lines = sourceLines(code);
  function include(node) {
    const [start, end] = span(node);
    const last = u.lineAt({src: (end-1) + ':1:0'});
    for (let i = u.lineAt(node); i <= last; i++) selected.add(i);
  }
  // All bodies on this storage host, including inherited modifiers and alternate setters.
  // Direct references to declarations outside it contribute interface/library context.
  const referenced = new Set();
  for (const c of defs.filter(c => ids.has(c.id))) {
    include(c);
    for (const n of walk(c)) if (n.referencedDeclaration >= 0) referenced.add(n.referencedDeclaration);
  }
  for (const c of defs.filter(c => !ids.has(c.id))) {
    for (const n of c.nodes) if (referenced.has(n.id)) {
      selected.add(u.lineAt(c));
      include(n);
    }
  }
  for (const p of u.tree.nodes.filter(n => n.nodeType === 'PragmaDirective')) include(p);
  return [{file: u.sha.slice(0, 12), lines: [...selected].sort((a,b) => a-b)
    .filter(i => lines[i-1]?.trim()).map(i => i + ' ' + lines[i-1].trim())}];
}

function build(inputs) {
  const tasks = {};
  const inventory = [];
  for (const item of inputs) {
    const raw = fs.readFileSync(path.resolve(root, item.source));
    assert.equal(sha(raw), item.sha256);
    const code = raw.toString('utf8');
    const tree = compile(item.version, code);
    assert.ok(tree, 'typed compilation failed for ' + item.sha256);
    const u = sourceUnit({sha:item.sha256, businessTargets:item.production, project:item.sha256,
      cases:[], revisions:[], added:false, dependency_only:[]}, raw, tree, 'typed');
    const groups = new Map();
    for (const row of analyze([u]).B) {
      const key = sha(JSON.stringify([u.sha,row.instance,row.entryLine,row.entry]));
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(row);
    }
    for (const [key, rows] of groups) {
      assert.ok(!tasks[key], 'duplicate input identity');
      const {instance, entryLine, entry} = rows[0];
      const host = tree.nodes.find(n => n.nodeType === 'ContractDefinition' && n.name === instance);
      const observations = {instance, entry: [u.sha.slice(0,12),entryLine,entry],
        fields: rows.map(r => ({field:r.field, declaration:r.declaration[1], write:r.writeLine,
          uses:r.uses.map(s => ({function:s.function, line:s.line}))}))};
      // Static triage and all evaluation labels are intentionally local to the inventory.
      tasks[key] = {question, observations, documents:documents(u, host, code)};
      inventory.push({key, source:u.sha, instance, entry, entryLine,
        fields:rows.map(r => r.field), triage:[...new Set(rows.map(r => r.status))]});
    }
  }
  return {'inputs.json':tasks, 'inventory.json':inventory};
}
if (require.main === module) {
  const frozen = require('../180-business-config-address/manifest.json');
  const registry = fs.readFileSync(path.resolve(root,frozen.registry_snapshot));
  assert.equal(sha(registry), frozen.registry_snapshot_sha256);
  assert.equal(sha(gunzipSync(registry)), frozen.registry_sha256);
  const raw = fs.readFileSync(path.join(previous,'inputs.json'));
  assert.equal(sha(raw), frozen.inputs_sha256);
  for (const [name, value] of Object.entries(build(JSON.parse(raw)))) {
    const file = path.join(__dirname,name);
    const bytes = JSON.stringify(value,null,2)+'\n';
    if (fs.existsSync(file)) assert.equal(sha(fs.readFileSync(file)), sha(bytes), 'frozen '+name);
    else if (process.argv[2] === '--freeze') fs.writeFileSync(file,bytes,{flag:'wx'});
    else throw Error('Missing frozen '+name);
  }
}
module.exports = {build,sourceLines};

'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {scope, prepare} = require('../75-authority-slot-writes/source.cjs');
const {walk, span, sha, callable} = require('../73-smt-path-feasibility/ast.cjs');

const prev82 = path.resolve(__dirname, '../82-external-identity-taint');
const read = file => JSON.parse(fs.readFileSync(file));
const digest = file => sha(fs.readFileSync(file));
const packetFile = path.join(prev82, 'inputs.json');
const baseline = read(path.join(prev82, 'manifest.json'));
assert.equal(digest(packetFile), baseline.tasks_sha256);
const packets = read(packetFile);
const archive = require('../79-decider-path-census/manifest.json');
const localFile = require.resolve('../77-external-contract-identity/results.json');
assert.equal(digest(localFile), archive.detector_sha256[0]);
const local = new Map(read(localFile).entries.map(entry => [entry.id, entry]));
const corpus = scope();
assert.equal(corpus.registry_sha256, baseline.registry_sha256);

function freeze(name, data) {
  const file = path.join(__dirname, name);
  if (fs.existsSync(file)) assert.equal(sha(fs.readFileSync(file)), sha(data), name);
  else fs.writeFileSync(file, data, {flag:'wx'});
  return sha(data);
}
const json = data => JSON.stringify(data, null, 2) + '\n';

// Return a lexical branch only when it encloses the entire selected AST node.
// A line shared by different branches does not establish a unique branch.
function indexTree(src) {
  const branches = [], calls = new Map();
  const lastLine = n => src.lineAt({src:(span(n)[1]-1)+':0:0'});
  function add(body, anchor, arm) {
    if (body) branches.push({start:span(body)[0], end:span(body)[1], lo:src.lineAt(body),
      hi:lastLine(body), line:src.lineAt(anchor), arm});
  }
  for (const n of walk(src.tree)) {
    if (n.nodeType === 'IfStatement' || n.nodeType === 'Conditional') {
      add(n.trueBody || n.trueExpression, n.condition, 'then');
      add(n.falseBody || n.falseExpression, n.condition, 'else');
    } else if (n.nodeType === 'TryStatement') {
      n.clauses.forEach((c,i) => add(c.block, i === 0 ? n.externalCall : c, i === 0 ? 'success' : 'catch'));
    }
    if (n.nodeType !== 'FunctionCall') continue;
    const e = callable(n);
    if (e.nodeType !== 'MemberAccess') continue;
    const key = src.lineAt(n) + ':' + e.memberName;
    if (!calls.has(key)) calls.set(key, []);
    calls.get(key).push({receiver:src.text(e.expression).trim(), bounds:span(n)});
  }
  return {branches,calls};
}

function buildRelation(item, proof, tree, visible) {
  function arms(line, bounds) {
    return tree.branches.filter(b => visible.has(b.line) && (bounds
      ? b.start <= bounds[0] && bounds[1] <= b.end
      : b.lo < line && line < b.hi)).map(({line,arm}) => ({line,arm}));
  }
  function observation(line, member, receiver) {
    const options = (tree.calls.get(line + ':' + member) || []).filter(c => !receiver || c.receiver === receiver);
    const unique = [...new Set(options.map(c => c.receiver))];
    const armSets = options.map(c => arms(line, c.bounds));
    const known = armSets.length ? armSets[0].filter(b => armSets.every(s =>
      s.some(a => a.line === b.line && a.arm === b.arm))) : arms(line);
    return {line, member, receivers:receiver ? [receiver] : unique, lexical_arms:known};
  }
  if (proof.kind === 'local') {
    const [from,to] = item.lines;
    const entry = local.get(item.id);
    assert.equal(entry.sha,item.source);
    const matches = entry.calls.filter(c => !c.gated && c.line === from && c.member === proof.member);
    const related = matches.flatMap(c => c.evidence.filter(e => e.line === to && e.link === proof.link)
      .map(e => ({address_sources:c.sources, calls:[observation(from,c.member,c.receiver)],
        effect:{line:to,kind:e.kind,lexical_arms:arms(to)}, relation:e.link})));
    assert(related.length);
    return related;
  }
  const trace = proof.trace;
  const end = trace.at(-1);
  const calls = trace.filter(s => ['query','try-success'].includes(s[0])).map(s => observation(s[1],s[2]));
  const sources = trace.filter(s => s[0] === 'source').map(s => s[2]);
  assert(calls.length && sources.length);
  return [{address_sources:sources, calls, effect:{line:end[1],kind:end[0],
    ...(end[0] === 'external-argument' ? {argument_index_zero_based:end[3]} : {}), lexical_arms:arms(end[1])},
    relation:'propagation', path:trace.map(s=>s[1])}];
}

const bySource = new Map();
for (const item of archive.items.filter(i => Object.hasOwn(packets, i.id))) {
  if (!bySource.has(item.source)) bySource.set(item.source, []);
  bySource.get(item.source).push(item);
}
const bundles = new Map();
let observations = 0;
for (const [hash,items] of bySource) {
  const src = prepare(corpus.units.find(u=>u.sha===hash), process.env.AUTHORITY_AST_CACHE);
  const tree = indexTree(src);
  for (const item of items) {
    const packet = packets[item.id];
    assert(packet.observations.some(lines => JSON.stringify(lines)===JSON.stringify(item.lines)));
    const visible = new Set(packet.source_lines.map(l => Number(l.split(' ',1)[0])));
    assert(item.lines.every(l=>visible.has(l)));
    if (!bundles.has(item.id)) bundles.set(item.id,new Set());
    for (const proof of item.proofs) for (const rel of buildRelation(item,proof,tree,visible))
      bundles.get(item.id).add(JSON.stringify(rel));
    observations++;
  }
}
const tasks = {}, inventory = {};
for (const [id,p] of Object.entries(packets)) {
  const units = [...bundles.get(id)].map(r => JSON.parse(r));
  assert(units.length);
  tasks[id] = {entry:p.entry, scoped_observations:units,
    scope_note:'逐项审查各 calls 中外部地址在所列词法分支对指定 effect 的身份资格。每项具体效果按其行号读源码；sequence 仅表示顺序。共同源码中的其他分支、角色和效果只作背景。空的 lexical_arms 表示没有确定的词法分支标记。',
    source_lines:p.source_lines};
  inventory[id] = {observations:p.observations.length, units:units.length,
    source_sha256:archive.items.find(i=>i.id===id).source};
}
assert.equal(Object.keys(tasks).length,66);
assert.equal(observations,Object.values(packets).reduce((n,p)=>n+p.observations.length,0));
const prompt = fs.readFileSync(path.join(prev82,'prompt.txt'));
const manifest = {...baseline, experiment:83, question:'Paired frozen replay with branch, receiver and effect observations',
  source_manifest_sha256:digest(path.join(prev82,'manifest.json')),
  static_observations_sha256:digest(require.resolve('../79-decider-path-census/manifest.json')),
  tasks_sha256:freeze('inputs.json',json(tasks)), prompt_sha256:freeze('prompt.txt',prompt),
  inventory_sha256:freeze('inventory.json',json(inventory)),
  evaluation_source:'../82-external-identity-taint/evaluation.json', observations,
  units:Object.values(inventory).reduce((sum,i)=>sum+i.units,0)};
freeze('manifest.json',json(manifest));
console.log('Entries:',Object.keys(tasks).length,'observations:',observations,'scoped units:',manifest.units);

'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {walk, span, callable, sha} = require('../73-smt-path-feasibility/ast.cjs');
const {scope, prepare} = require('../75-authority-slot-writes/source.cjs');

const here = __dirname;
const previous = '../86-full-detector-e2e/';
const archive = '../79-decider-path-census/manifest.json';
const original = '../77-external-contract-identity/results.json';
const bytes = file => fs.readFileSync(path.join(here, file));
const read = file => JSON.parse(bytes(file));
const pinned = (file, hash) => {
  const raw = bytes(file);
  assert.equal(sha(raw), hash, file);
  return JSON.parse(raw);
};
const inventory = read(previous + 'inventory.json');
const baseline = read(previous + 'manifest.json');
const packets = pinned(previous + 'inputs.json', baseline.tasks_sha256);
const manifest = read(archive);
const local = new Map(pinned(original, manifest.detector_sha256[0]).entries.map(x => [x.id, x]));
const corpus = scope();
assert.equal(corpus.registry_sha256, manifest.registry_sha256);
const bySource = new Map();
for (const item of manifest.items) {
  if (!bySource.has(item.source)) bySource.set(item.source, []);
  bySource.get(item.source).push(item);
}
const all = {};
function entryKey(item) {
  // Match the canonical Python JSON separators used to hash experiment 86 identities.
  return sha('[' + ['identity',item.project,item.id].map(x => JSON.stringify(x)).join(', ') + ']').slice(0,20);
}
function put(key, relation, witness) {
  const id = sha(JSON.stringify([key, relation])).slice(0,20);
  const rows = all[key] ??= {};
  const row = rows[id] ??= {...relation, evidence:[]};
  assert.deepEqual({...row, evidence:[]}, {...relation, evidence:[]});
  if (!row.evidence.some(w => JSON.stringify(w) === JSON.stringify(witness))) row.evidence.push(witness);
}
for (const [hash, items] of bySource) {
  const src = prepare(corpus.units.find(u => u.sha === hash), process.env.AUTHORITY_AST_CACHE);
  const entries = new Map(), calls = new Map();
  for (const node of walk(src.tree)) {
    const line = src.lineAt(node);
    if (node.nodeType === 'FunctionDefinition') entries.set(line, node);
    if (node.nodeType === 'FunctionCall' && callable(node).nodeType === 'MemberAccess') {
      if (!calls.has(line)) calls.set(line, []);
      calls.get(line).push(node);
    }
  }
  for (const item of items) {
    const key = entryKey(item), packet = packets[key], file = hash.slice(0,10);
    assert.equal(inventory[key].family,'identity');
    const doc = packet.documents.find(d => d.file === file);
    const visible = new Set(doc.lines.map(s => Number(s.split(' ',1)[0])));
    assert(item.lines.every(n => visible.has(n)));
    function record(address, effect, use, witness) {
      put(key, {file, address, effect_line:effect, use}, witness);
    }
    for (const proof of item.proofs) {
      if (proof.kind === 'local') {
        const [from,to] = item.lines;
        const matched = local.get(item.id).calls.filter(c => !c.gated && c.line === from &&
          c.member === proof.member && c.evidence.some(e => e.line === to && e.link === proof.link));
        assert(matched.length);
        for (const c of matched) {
          assert.equal(c.sources.length,1);
          const witness = {query_line:from, receiver:c.receiver, member:c.member};
          record(c.sources[0], to, {kind:proof.link}, witness);
          directOperands(c.sources[0], to, witness);
        }
      } else {
        assert.equal(proof.kind,'expanded');
        const trace = proof.trace, sources = trace.filter(s => s[0] === 'source');
        assert.equal(sources.length,1);
        const address = sources[0][2];
        const end = trace.at(-1);
        const effect = end[1];
        const witness = {trace};
        const use = {kind:end[0], operation:end[2]};
        if (end[0] === 'external-argument') use.argument_index_zero_based = end[3];
        record(address, effect, use, witness);
        directOperands(address, effect, witness);
      }
    }
    // Annotate an already selected effect only when a direct operand is the
    // actual entry parameter declaration (or literal msg.sender) in that frame.
    function directOperands(address, effect, witness) {
      const fn = entries.get(item.line);
      if (!fn) return;
      const param = fn.parameters.parameters.find(p => p.name === address);
      for (const call of calls.get(effect) || []) {
        const [lo,hi] = span(fn), [start,end] = span(call);
        if (start < lo || end > hi) continue;
        const member = callable(call);
        for (const [index,arg] of call.arguments.entries()) {
          const same = param && arg.nodeType === 'Identifier' && arg.referencedDeclaration === param.id;
          const sender = address === 'msg.sender' && arg.nodeType === 'MemberAccess' &&
            arg.memberName === 'sender' && arg.expression.name === 'msg';
          if (same || sender) record(address, effect, {kind:'direct-argument',
            operation:src.text(member), argument_index_zero_based:index, source_span:call.src}, witness);
        }
      }
    }
  }
}
const keys = Object.keys(inventory).filter(k => inventory[k].family === 'identity').sort();
assert.deepEqual(Object.keys(all).sort(),keys);
const ordered = Object.fromEntries(keys.map(k => [k,all[k]]));
function freeze(name, data) {
  const raw = JSON.stringify(data,null,2)+'\n', dest = path.join(here,name);
  if (fs.existsSync(dest)) assert.equal(sha(fs.readFileSync(dest)),sha(raw),name);
  else fs.writeFileSync(dest,raw,{flag:'wx'});
  return sha(raw);
}
const counts = Object.values(ordered).map(rows => Object.keys(rows).length);
freeze('manifest.json', {experiment:88, question:'按地址、效果位置与作用逐关系裁决，再汇总入口',
  selection:'实验 86 外部合约身份家族的所有冻结入口，源码与原输入共用',
  registry_version:manifest.registry_version, registry_sha256:manifest.registry_sha256,
  sources:'每项关系的文件标识对应实验 86 manifest.source_hashes 中的唯一源码 SHA-256',
  baseline_manifest_sha256:sha(bytes(previous+'manifest.json')), packets_sha256:baseline.tasks_sha256,
  archive_sha256:sha(bytes(archive)), local_sha256:manifest.detector_sha256[0],
  relations_sha256:freeze('relations.json',ordered), prompt_sha256:sha(bytes('prompt.txt')),
  entries:keys.length, relations:counts.reduce((a,b)=>a+b,0), largest_entry:Math.max(...counts),
  model:'gpt-6-luna', effort:'high', max_output_tokens:16000, budget:'按指定归档入口单次调用，无工具，无自动重试',
  evaluation:'逐项校验 ID、引用和回执完整性；同入口确认优先，全部排除才排除。'});
console.log(keys.length, 'entries;', counts.reduce((a,b)=>a+b,0), 'relations');

'use strict';
const fs = require('node:fs');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const path = require('node:path');
const {compile, sourceUnit, root} = require('../75-authority-slot-writes/source.cjs');
const {documents} = require('../183-business-config-corpus/packet.cjs');
const {entryFacts} = require('../182-business-config-compiler-facts/build.cjs');
const {analyze} = require('../190-business-config-transfers/detector.cjs');
const units = require('../183-business-config-corpus/units.json');
const frozen = require('../183-business-config-corpus/front.json');
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');

function inspect(item, previous) {
  const raw = fs.readFileSync(path.join(root, item.path));
  assert.equal(sha(raw), item.sha);
  const tree = item.production.length && item.version && compile(item.version, raw.toString());
  const state = !item.production.length ? 'dependency_only' : tree ? 'typed' : 'no_typed_ast';
  assert.equal(state, previous.state, item.path);
  if (state !== 'typed') return [];
  const unit = sourceUnit({
    sha: item.sha, businessTargets: item.production, project: item.sha, cases: [],
    revisions: [], added: false, dependency_only: item.target_scope?.dependency_only_sections || [],
  }, raw, tree, 'typed');
  const entries = new Map();
  for (const row of analyze([unit]).B) {
    const {instance, entry, entryLine} = row;
    const key = sha(JSON.stringify([item.sha, instance, entryLine, entry]));
    if (!entries.has(key)) entries.set(key, {
      key, source:item.sha, project:item.project, instance, entry, entryLine, evidence:[],
    });
    entries.get(key).evidence.push({
      field:row.field, ...(row.writeForm && {writeForm:row.writeForm, writtenField:row.writtenField}), declaration:row.declaration, writer:row.writer, write:row.writeLine,
      origin:row.origin, keys:row.keys, status:row.status, uses:row.uses,
    });
  }
  return [...entries.values()].map(record => {
    const {instance, entry, entryLine} = record;
    const host = tree.nodes.find(n => n.nodeType === 'ContractDefinition' && n.name === instance);
    const packet = {
      question: '公开入口是否允许无相应权限的调用者配置所列外部调用目标？根据给定代码核对实际调用及业务影响。',
      compiler_entry:entryFacts(unit,item.version,instance,entryLine,entry),
      observations:{instance, entry:[item.sha.slice(0,12),entryLine,entry],fields:record.evidence},
      documents:documents(unit,host,raw.toString()),
    };
    return {record, packet};
  });
}
const start = Number(process.argv[2]);
const end = Number(process.argv[3]);
process.stdout.write(JSON.stringify(units.slice(start,end).flatMap((u,i)=>inspect(u,frozen[start+i]))));

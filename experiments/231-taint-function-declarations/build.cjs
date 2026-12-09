'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const {sourceView,withFunctionDeclarations} = require('../_shared/src/detection/function_declarations.cjs');
const root = path.resolve(__dirname,'../..');
const exp = path.join(root,'experiments');
const get = file => JSON.parse(fs.readFileSync(file));
const sha = data => createHash('sha256').update(data).digest('hex');
const encode = o => JSON.stringify(o,null,2)+'\n';
const versions = {
  debit:get(path.join(exp,'220-direct-debit/manifest.json')).samples,
  order:get(path.join(exp,'223-order-ir-shared-taint/order-static.json')),
  credit:get(path.join(exp,'215-entitlement-credit/dev-sources.json'))
};
const parents = ['225-bound-authorization-taint','227-credit-obligation-taint','230-credit-full-source-replay'];
const archivedPrompt = fs.readFileSync(path.join(exp,parents[0],'prompt.txt'));
const common = get(path.join(exp,parents[0],'manifest.json'));

function build(only) {
  const tasks = {}, inventory = [], cache = new Map(), sourcePins = {}, parentPins = {};
  for (const parent of parents) {
    const dir = path.join(exp,parent);
    const manifest = get(path.join(dir,'manifest.json'));
    const inputs = fs.readFileSync(path.join(dir,'inputs.json'));
    const inv = fs.readFileSync(path.join(dir,'inventory.json'));
    assert.equal(sha(inputs),manifest.tasks_sha256);
    assert.equal(sha(inv),manifest.inventory_sha256);
    for (const field of ['registry_sha256','model','effort','max_output_tokens','prompt_sha256','question_sha256']) {
      assert.equal(manifest[field],common[field]);
    }
    assert.equal(sha(archivedPrompt),manifest.prompt_sha256);
    parentPins[parent] = {inputs:sha(inputs), inventory:sha(inv)};
    const packets = JSON.parse(inputs);
    for (const row of JSON.parse(inv)) {
      if (!row.task || (only && row.task !== only)) continue;
      const family = row.family || 'credit';
      const packet = packets[row.task];
      const sources = new Map();
      for (const file of new Set(packet.documents.map(d => d.file))) {
        const specs = versions[family].filter(r => (r.sha256 || r.sha).startsWith(file));
        const fingerprints = new Set(specs.map(r => r.sha256 || r.sha));
        assert.equal(fingerprints.size,1,'document source prefix must be unique');
        const hash = [...fingerprints][0];
        const versionsHere = new Set(specs.map(r => r.compiler || r.version));
        assert.equal(versionsHere.size,1,'ambiguous solc pin');
        const version = [...versionsHere][0];
        const name = specs[0].source || specs[0].path;
        const key = hash+'@'+version;
        if (!cache.has(key)) {
          const source = path.join(root,name);
          const raw = fs.readFileSync(source);
          assert.equal(sha(raw),hash);
          const index = JSON.parse(execFileSync(process.execPath,[path.join(__dirname,'compile.cjs')],{
            input:JSON.stringify({path:source,hash,version}), maxBuffer:32*1024*1024,
            env:{...process.env,NODE_NO_WARNINGS:'1'}
          }));
          assert.equal(index.source_sha256,hash);
          cache.set(key,{index,view:sourceView(raw)});
          sourcePins[key]={source:name, sha256:hash, compiler:index.compiler};
        }
        sources.set(file,cache.get(key));
      }
      const next = withFunctionDeclarations(packet,sources);
      const task = sha(encode(next)).slice(0,20);
      assert.ok(!tasks[task],'duplicate task');
      tasks[task]=next;
      inventory.push({parent,parent_task:row.task,task,family,entry:row.entry,host:row.host,source:row.source,
        sha256:row.sha256});
    }
  }
  if (only) {
    assert.equal(inventory.length,1,'unknown parent task');
    return tasks[inventory[0].task];
  }
  assert.equal(inventory.length,46);
  const encodedTasks=encode(tasks), encodedInventory=encode(inventory);
  const manifest = {experiment:231, registry_version:common.registry_version, registry_sha256:common.registry_sha256,
    question:'Can compiled declarations be bound to all functions shown in the three common Taint packet formats?',
    selection:'All 35 queued entries of 225, all 10 of 227 and the single 230 full-source variant.',
    evaluation:'One uniquely bound compiled entry per packet. Preserve source, obligations, question and prior observations; check constructors and visibility against solc.',
    budget:'Offline packet preparation only; zero model turns.', parentPins, sources:sourcePins,
    model:common.model,effort:common.effort,max_output_tokens:common.max_output_tokens,
    prompt_sha256:sha(archivedPrompt),question_sha256:common.question_sha256,
    tasks_sha256:sha(encodedTasks),inventory_sha256:sha(encodedInventory)};
  return {'inputs.json':encodedTasks,'inventory.json':encodedInventory,'manifest.json':encode(manifest),'prompt.txt':archivedPrompt};
}

const [mode,key] = process.argv.slice(2);
if (mode==='packet' && key) process.stdout.write(encode(build(key)));
else if (['freeze','verify'].includes(mode) && !key) {
  for (const [name,data] of Object.entries(build())) {
    const file=path.join(__dirname,name);
    if (mode==='freeze' && !fs.existsSync(file)) fs.writeFileSync(file,data,{flag:'wx'});
    assert.ok(fs.readFileSync(file).equals(Buffer.from(data)),name);
  }
  console.log('46 packets verified');
} else throw Error('Expected freeze, verify, or packet <parent task ID>');

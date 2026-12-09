// Rebuild or score a paired wording diagnostic using only experiment 80's ten paths.
'use strict';

const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const dir = __dirname;
const oldDir = path.join(dir, '../80-decider-zh-pattern-smoke');
const read = file => JSON.parse(fs.readFileSync(file));
const sha = data => crypto.createHash('sha256').update(data).digest('hex');
const encode = value => JSON.stringify(value, null, 2) + '\n';
const normal = ['qualified', 'object_scoped', 'effect_verified'];
const wording = {
  qualified: '① 资格已有授权来源。看谁指定 A 做这件事。协议认可的记录列出的就是 A，或者有权管这件事的人选择了 A；这项指定适用于眼前的对象和操作。',
  object_scoped: '② 决定范围限于本对象。看 A 的回答实际改变了什么。A 只决定原本就由它作主的事项；换一个回答，也不会替别人或协议决定另一项权利。',
  effect_verified: '③ 最终效果由独立规则核定。看程序凭什么让 E 生效。即使 A 对这件事说错了，程序仍会用 A 不能自行决定的事实，核对本次要给的这项权益。',
};

function revisedQuestions(original) {
  const questions = structuredClone(original);
  for (const key of normal) {
    const old = original.route.criteria[key];
    const start = old.indexOf('例如，');
    assert.ok(start > 0);
    questions.route.criteria[key] = wording[key] + old.slice(start);
  }
  return questions;
}

function saveFrozen(file, data, create) {
  const target = path.join(dir, file);
  const contents = encode(data);
  if (create && !fs.existsSync(target)) fs.writeFileSync(target, contents, {flag: 'wx'});
  assert.equal(fs.readFileSync(target, 'utf8'), contents, file);
}

function verifyInputs(create) {
  const old = read(path.join(oldDir, 'manifest.json'));
  const raw = fs.readFileSync(path.join(oldDir, 'requests.json'));
  assert.equal(sha(raw), old.requests_sha256);
  const oldPackets = JSON.parse(raw);
  const requests = {};
  const questions = revisedQuestions(Object.values(oldPackets)[0].questions);
  const items = old.items.map(ref => {
    const packet = oldPackets[ref.item];
    assert.equal(sha(encode(packet)), ref.request_sha256);
    assert.deepEqual(revisedQuestions(packet.questions), questions);
    assert.equal(sha(encode(packet.state)), ref.state_sha256);
    const newPacket = {...packet, questions};
    const key = sha(encode(newPacket));
    requests[key] = newPacket;
    return {...ref, item: key, request_sha256: key, paired_item: ref.item,
      paired_receipt_sha256: sha(fs.readFileSync(path.join(oldDir, 'responses', ref.item+'.json')))};
  });
  assert.equal(Object.keys(requests).length, 10);
  const manifest = {
    experiment: 81, registry_version: old.registry_version, registry_sha256: old.registry_sha256,
    model: old.model, response_version: old.response_version, endpoint: old.endpoint,
    selection: 'All ten development observations of experiment 80, on the same packet states.',
    question: 'Does rewording only the definitions of the three benign options change the previous false prunes?',
    intervention: 'Fixed question, five option keys, order, examples and counterexample, concern and insufficient. Replace only the three definitions before the examples. Wording designed after inspecting the selected errors.',
    scoring: 'Paired winning choice and review route. Count recoveries of four old GT prunes, retention of the fifth GT and of the five benign routes. No internal rationale is inferred.',
    budget: {requests: 10, concurrency: 1, semantic_retries: 0},
    prompt_sha256: sha(encode(questions)), requests_sha256: sha(encode(requests)), items,
  };
  saveFrozen('questions.json', questions, create);
  saveFrozen('requests.json', requests, create);
  saveFrozen('manifest.json', manifest, create);
  return manifest;
}

function answer(receipt, key, version) {
  assert.equal(receipt.request_sha256, key);
  assert.equal(receipt.response.model, version);
  const a = receipt.response.answers.route;
  assert.equal(a.type, 'choice');
  assert.deepEqual(new Set(Object.keys(a.probabilities)), new Set([...normal, 'concern', 'insufficient']));
  const ps = Object.values(a.probabilities);
  assert.ok(ps.every(p => Number.isFinite(p) && p >= 0 && p <= 1));
  assert.ok(Math.abs(ps.reduce((x, y) => x + y, 0) - 1) < 0.001);
  assert.equal(a.probabilities[a.choice], Math.max(...ps));
  return a;
}

function score(manifest) {
  const usage = {input_tokens: 0, output_tokens: 0, cost: 0};
  const rows = manifest.items.map(item => {
    const oldReceipt = read(path.join(oldDir, 'responses', item.paired_item+'.json'));
    const receipt = read(path.join(dir, 'responses', item.item+'.json'));
    const prev = answer(oldReceipt, item.paired_item, manifest.response_version);
    const cur = answer(receipt, item.item, manifest.response_version);
    for (const k of Object.keys(usage)) usage[k] += receipt.response.usage[k];
    return {project: item.project, entry: item.entry, oracle: item.oracle, expected: item.expected_pattern,
      previous: prev.choice, current: cur.choice, previous_winner_p: prev.probabilities[prev.choice],
      current_winner_p: cur.probabilities[cur.choice], previous_concern_p: prev.probabilities.concern,
      current_concern_p: cur.probabilities.concern};
  });
  const gt = rows.filter(r => r.oracle === 'gt');
  const noise = rows.filter(r => r.oracle === 'noise');
  const missed = gt.filter(r => normal.includes(r.previous));
  assert.equal(missed.length, 4);
  return {usage, previous_misses_recovered: missed.filter(r => !normal.includes(r.current)).length,
    gt_forwarded: gt.filter(r => !normal.includes(r.current)).length,
    noise_pruned: noise.filter(r => normal.includes(r.current)).length,
    exact_label_unchanged: rows.filter(r => r.previous === r.current).length, rows};
}

if (process.argv[2] === 'prepare') {
  verifyInputs(true);
  console.log('Verified 10 paired packets with unchanged states, examples and routing.');
} else if (process.argv[2] === 'score') {
  process.stdout.write(encode(score(verifyInputs(false))));
} else {
  throw Error('Use prepare or score');
}

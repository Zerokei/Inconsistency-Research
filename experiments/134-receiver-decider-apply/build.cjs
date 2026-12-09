'use strict';

const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {build: buildPackets} = require('../132-receiver-context-defaults/build.cjs');
const {applyDecisions, postBuild} = require('../129-post-builder-decider/build.cjs');
const {reference_sha256: digests} = require('./manifest.json');

// This archive contains model answers for exact requests, without GT or manual labels.
function loadAnswers() {
  const archive = '../133-receiver-evidence-sufficiency/decisions.json';
  let bytes;
  try {
    bytes = fs.readFileSync(path.resolve(__dirname, archive));
  } catch {
    return new Map();
  }
  if (createHash('sha256').update(bytes).digest('hex') !== digests[archive]) return new Map();
  return new Map(JSON.parse(bytes).map(row => [row.task_id, row]));
}
const answers = loadAnswers();

function replay(row) {
  if (!['not_attempted', 'connect_failure'].includes(row.status)) return row;
  const saved = answers.get(row.task_id);
  if (saved?.status !== 'answered' || saved.request_sha256 !== row.request_sha256) return row;
  return {...saved, packet_complete: row.packet_complete, route: row.packet_complete ? saved.route : 'taint'};
}

function build(projectId, sources, {includeSecondary = false, mode = 'apply', receipts, live = false} = {}) {
  if (!['apply', 'shadow'].includes(mode)) throw new Error('Unknown Decider mode');
  // Collect every primary packet and its freshly computed request hash before routing.
  const result = buildPackets(projectId, sources, {includeSecondary, receipts, mode: 'shadow'});
  let rows = result.decider.decisions.map(replay);
  let receiptDirectory = result.decider.receipts;
  if (live) {
    const pending = new Set(rows.filter(row => row.status !== 'answered').map(row => row.task_id));
    const packets = result.packets.filter(packet => pending.has(packet.id));
    if (packets.length) {
      const submitted = postBuild({packets}, {live, receipts}).decider;
      const updates = new Map(submitted.decisions.map(row => [row.task_id, row]));
      rows = rows.map(row => updates.get(row.task_id) ?? row);
      receiptDirectory = submitted.receipts ?? receiptDirectory;
    }
  }
  const routed = applyDecisions(result, rows, mode);
  if (receiptDirectory) routed.decider.receipts = receiptDirectory;
  return routed;
}

module.exports = {build};

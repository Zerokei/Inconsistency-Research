'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const zlib = require('node:zlib');
const inventory = require('../119-source-authorization-workload/inventory.json');
const manifest = require('../120-source-authorization-address-relation/manifest.json');
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');

function inputs(packetDir) {
  const bytes = fs.readFileSync(path.join(__dirname,'../120-source-authorization-address-relation/routing.json.gz'));
  assert.equal(sha(bytes),manifest.artifacts_sha256['routing.json.gz']);
  const projects = new Map(inventory.projects.map(p => [p.project_id,p]));
  return JSON.parse(zlib.gunzipSync(bytes)).projects.flatMap(project => {
    const sources = projects.get(project.project_id).source_files.map(s=>s.path).sort();
    const location = span => {
      const match = span.path.match(/^source-(\d+)\.sol$/);
      assert.ok(match && sources[Number(match[1])-1]);
      return {path:sources[Number(match[1])-1], start:span.start, end:span.end};
    };
    return project.items.filter(item=>item.retained).map(item=>{
      const raw = fs.readFileSync(path.join(packetDir,item.id+'.json'));
      const packet = JSON.parse(raw);
      assert.equal(packet.id,item.id);
      return {id:item.id, project_id:project.project_id, packet_sha256:sha(raw),
        receiver:packet.receiver, signature:packet.signature, entry:location(packet.entry),
        receiverDeclaration:location(packet.receiverDeclaration)};
    });
  });
}
const rows = inputs(process.argv[2]);
assert.equal(rows.length,167);
assert.equal(new Set(rows.map(r=>r.id)).size,167);
process.stdout.write(JSON.stringify(rows,null,2)+'\n');

"use strict";
// This regression checks real inter-stage serialization with an isolated synthetic contract.
const assert = require("node:assert/strict");
const {spawnSync} = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");
const {buildProject} = require("./build.cjs");

test("producer -> receiver survives detection, packet assembly and tool-free Taint preparation", () => {
  const text = [
    "pragma solidity ^0.8.0;",
    "contract Book { uint public count; function record(uint delta) external { count += delta; } }",
    "contract Counter { Book book; constructor(Book b) { book = b; }",
    "function tick() external { book.record(1); } }"
  ].join("\n");
  const sourcePath = "datasets/test_cases/private-evaluation-id/buggy/Counter.sol";
  const packets = new Map();
  const summary = buildProject({project_id:"toy"}, [{path:sourcePath,text,target_scope:null}],
                               (id, raw) => packets.set(id, raw));
  const row = summary.tasks.find(t => t.receiver === "Book" && t.signature.startsWith("record("));
  assert(row && row.edges.some(e => e.caller === "Counter"), "missing production edge");
  assert.equal(row.entry.path, sourcePath);
  const body = packets.get(row.id);
  assert(!body.toString().includes("private-evaluation-id"));
  const packet = JSON.parse(body);
  assert(packet.entry.evidenceIds.length && packet.edges[0].site.evidenceIds.length);
  const temp = fs.mkdtempSync(path.join(os.tmpdir(),"source-auth-smoke-"));
  try {
    const file = path.join(temp,"packet.json");
    fs.writeFileSync(file,body);
    const result = spawnSync("uv", ["run","--offline","python",path.join(__dirname,"taint.py"),"prepare",file],
                             {encoding:"utf8"});
    assert.equal(result.status,0,result.stderr);
    const req = JSON.parse(result.stdout);
    assert.deepEqual(JSON.parse(req.input),packet);
    assert.deepEqual(req.tools,[]);
  } finally {
    fs.rmSync(temp,{recursive:true});
  }
});

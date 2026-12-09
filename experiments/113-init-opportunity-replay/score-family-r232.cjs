"use strict";
// Offline family scoring of the frozen 113 answers. Never imported by the detector.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const root = path.resolve(__dirname, "../..");
const pins = {};
const digest = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
function read(name) {
  const bytes = fs.readFileSync(path.join(root, name));
  pins[name] = digest(bytes);
  return JSON.parse(bytes);
}
const dir = "experiments/113-init-opportunity-replay/";
const parent = read(dir + "finding-rescore-r232.json");
const prev = parent.runs.experiment113;
const original = read(dir + "scores.json");
const matrix = read(dir + "matrix.json");
const claimReview = read(dir + "claim-review.json");
const packets = new Map(read(dir + "packets.json").map(({input}) => [input.opportunity_id,input]));
const targets = new Set(original.findings.map(f => f.case_id + "/" + f.finding_id));
assert.equal(targets.size, parent.findings);
assert.equal(parent.registry_version, 232);
assert.equal(targets.size, prev.tp + prev.fn);

// Keyed by stable archived claim location. A match means the answer described the registered root.
const other = {
  "0/1": ["H-01","公开更新写入 lastEvent，导致仅治理可启动的 startInflation 失去零值前提。"],
  "15/0": ["V-1","确认部署后仍可重复设 admin、distributor 及期限。"],
  "19/0": ["AC-CONFIG-REWARD-01","两份 Reward 快照均指出无一次性或身份限制，可反复改写奖励释放比例和精度。"],
  "28/0": ["V-1","确认 DVM 可在首次配置完成后再次写入资产与做市参数。重复初始化是实际指出的根因。"],
  "35/0": ["V-1","明确指出同一入口可反复替换锁仓配置与 owner。"],
  "36/0": ["V-1","构造已设置 owner，普通调用者仍可指定新 owner 并覆盖元数据。"],
  "86/0": ["M15","owner 可合法归零，随后任意主体可重置五项生效费率。"]
};
const fp = {
  "32/1": "两入口均要求市场已启动，按已有权益更新库存。已登记的首设根因在 seedMarket，已单独计 TP。",
  "34/0": "目标代理的创建交易已完成初始化。已登记的转发授权漏洞与该首次配置主张不同。",
  "37/0": "派生合约覆盖父入口；可达的派生入口写入固定容差，提前执行造成的独立越权效果未获佐证。",
  "99/0": "调用者只能触发预定 ProxyAdmin 的创建，主初始化仍可自行部署，所报的初始选择受阻缺少依据。",
  "116/2": "标准 initWallet 会另写每日限额；单调 initDaylimit 未取得库 owner。另走 initMultiowned 后保留限额的分支尚无独立漏洞佐证。"
};
const decisions = [], otherKeys = new Set();
for (const [group,claims] of Object.entries(prev.unmatched)) {
  const key = claims[0], match = other[key];
  assert(Boolean(match) !== Boolean(fp[key]), group);
  const decision = {group,claims,status:match ? "Other_TP" : "FP",reason:match?.[1] || fp[key]};
  for(const claim of claims) {
    const [i,j] = claim.split("/").map(Number);
    const packet = matrix.find(p=>p.indices.includes(i));
    const result = packet.decisions[j];
    assert.equal(digest(JSON.stringify(result)),claimReview[claim].sha256);
    assert.equal(packet.project+"/"+claimReview[claim].fp,group);
    if (match) {
      const cases = new Set(packets.get(packet.id).storage_scope.source_paths.map(p=>p.split("/")[2]));
      assert.equal(cases.size,1);
      const [id] = cases, ref = "datasets/test_cases/"+id+"/description/assets/evaluation-reference.json";
      assert(read(ref).findings.some(f=>f.id===match[0]));
      const gt = id+"/"+match[0];
      assert(!targets.has(gt));
      if(decision.gt) assert.equal(decision.gt,gt);
      Object.assign(decision,{gt,reference:ref});
      otherKeys.add(gt);
    }
  }
  decisions.push(decision);
}
assert.equal(decisions.length,Object.keys(other).length+Object.keys(fp).length);
const countFP = decisions.filter(d=>d.status==="FP").length;
const metrics = {TP:prev.tp,Other_TP:otherKeys.size,FP:countFP,FN:prev.fn,pending_adjudication:0,
  precision:prev.tp/(prev.tp+countFP),recall:prev.tp/targets.size};
const data = {experiment:113,detector:"112 v1",registry_version:232,mode:"offline family finding rescore",
  target_count:targets.size,metrics,receipt_status:original.statuses,decisions,source_hashes:pins};
const output = JSON.stringify(data,null,2)+"\n";
const file = path.join(__dirname,"family-results-r232.json");
if(process.argv.includes("--save") && !fs.existsSync(file)) fs.writeFileSync(file,output,{flag:"wx"});
else assert.equal(fs.readFileSync(file,"utf8"),output);
console.log(metrics);

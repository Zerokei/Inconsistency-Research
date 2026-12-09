'use strict';

const fs = require('node:fs');
const path = require('node:path');
const {gunzipSync} = require('node:zlib');
const rows = JSON.parse(gunzipSync(fs.readFileSync(path.join(__dirname,'checks.json.gz'))));
const families = {
  call:'函数或方法调用', member:'字段和类型成员', conversion:'显式转换', type_binding:'类型或标识符绑定',
  index:'下标读取', length:'长度读取', operator:'算术与其他运算符', environment:'区块或交易环境值', other:'其他表达式'
};
function inline(value) {
  const singleLine = value.replace(/\s+/g,' ').trim();
  const runs = singleLine.match(/`+/g) || [];
  const fence = '`'.repeat(1+Math.max(0,...runs.map(r=>r.length)));
  return fence+' '+singleLine+' '+fence;
}
console.log('# Detector A v2 未编码检查源码索引\n');
console.log('同一检查只列一次，按 v2 首个未编码子表达式分组。每条附 Solidity 源码、判断条件及编码停止处。行号相同的独立分支按冻结运行的检查次数保留。\n');
for (const [group,title] of Object.entries(families)) {
  const selected = rows.filter(r=>r.primary===group);
  console.log('## '+title+'（'+selected.length+' 条）\n');
  for (const r of selected) {
    const exprs = [...new Set(r.failed.map(f=>f.expression))];
    const tail = exprs.length===1 && exprs[0]===r.condition ? '整个条件' : exprs.map(inline).join('、');
    const label = r.contract+'.'+r.fn+' L'+r.line;
    const source = '../../'+r.path+'#L'+r.line;
    console.log('- ['+label+'](<'+source+'>) · '+(r.kind==='require'?'require':'if … revert')+' '+inline(r.condition)+'。未编码处为'+tail+'。');
  }
  console.log();
}

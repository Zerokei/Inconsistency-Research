'use strict';
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const {scope,prepare}=require('../75-authority-slot-writes/source.cjs');
const {sha,walk,span}=require('../73-smt-path-feasibility/ast.cjs');
const local=require('../77-external-contract-identity/results.json'), expanded=require('../77-external-contract-identity/v2/results.json');
const scopeData=scope(), dir=__dirname, endpoint='https://openrouter.ai/api/alpha/decisions';
const model='perplexity/pplx-decider-v1.3:free';
const questions={route:{type:'choice',instructions:'只评估所示候选路径上的外部合约身份问题。协议是否可能把一个外部可影响的地址当作具有特定业务资格的合约，并依据它的返回值或调用成功造成业务效果，而现有证据没有显示该地址具备相应资格？依据所附 Solidity 实现和调用位置选择一项。',
criteria:{concern:'存在具体疑点。可以从代码指出被信任的外部主体、业务角色及其影响。',explained:'疑点可消解。代码能解释该地址为何可被选用，或这项效果为何无需它具备特定身份。',insufficient:'证据不足。现有片段无法判断所需角色、授权来源或实际效果。'}}};
// Each tuple specifies one frozen entry and a source/effect observation. Gold is kept off the wire.
const rows=[
 ['Maia DAO · 2023-05','replenishReserves',1262,'noise',1270,1272,[]],
 ['SafeMoon','transferFrom',922,'gt',793,794,[1348,444]],
 ['Yield','retrieve',2005,'noise',2010,2010,[263,400]],
 ['TempleDAO / StaxLPStaking','migrateStake',1133,'gt',1134,1135,[1021]],
 ['AstridProtocol','deposit',3633,'noise',3637,3645,[]],
 ['BabySwap · BabySmartRouter','swapExactTokensForTokens',2265,'gt',1899,2251,[1906,1970,1971,2249,2206,1931]],
 ['Gro','setLifeGuard',1483,'noise',1486,1486,[554,503]],
 ['Visor / RewardsHypervisor','deposit',1611,'gt',1628,1634,[1669,1627]],
 ['NFTX','flashLoan',1180,'noise',1190,1194,[928,1064]],
 ['AstridProtocol','withdraw',3659,'gt',3667,3691,[3660]],
];
const bytes=x=>JSON.stringify(x,null,2)+'\n';
function freeze(file,obj){
 const f=path.join(dir,file), raw=bytes(obj);
 if(fs.existsSync(f))assert.equal(sha(fs.readFileSync(f)),sha(raw),file);else fs.writeFileSync(f,raw,{flag:'wx'});
 return sha(raw);
}
const manifest={experiment:78,model,endpoint,registry_version:scopeData.registry_version,registry_sha256:scopeData.registry_sha256,
 detector_sha256:sha(fs.readFileSync(path.join(dir,'../77-external-contract-identity/v2/results.json'))),
 question:'共同三分类问题能否把已知噪声从 Taint 队列分流且保留正例？',
 selection:'定向 5 个已知 GT 与 5 个已复核噪声入口。每项一条观察路径。包含同项目相邻对照与两条跨帧路径。不作总体推断。',
 budget:{unique_requests:10,concurrency:1,questions_per_path:1,semantic_retries:0},
 policy:'argmax；严格仅 concern；保守 concern+insufficient。传输失败、拒答或非法响应均单列，不作为噪声消解。',
 items:[]};
const packets={};
for(const [project,name,line,gold,from,to,support] of rows){
 const old=local.entries.find(e=>e.project===project&&e.name===name&&e.line===line);
 const cross=expanded.evidence.find(e=>e.project===project&&e.entry===name&&e.copies.some(c=>c.line===line));
 assert(old?.links.length||cross);
 let trace;
 if(old?.calls.some(c=>c.line===from&&c.evidence.some(k=>k.line===to))){
   trace=[from,to];
 }else{
   const exact=cross?.copies.find(c=>c.line===line).traces.find(t=>t.some(s=>s[1]===from)&&t.at(-1)[1]===to);assert(exact,name);
   trace=exact.map(s=>s[1]);
 }
 const digest=old?.sha||cross.copies.find(c=>c.line===line).sha;
 const u=scopeData.units.find(u=>u.project===project&&u.sha===digest);
 const src=prepare(u,process.env.AUTHORITY_AST_CACHE), fns=[...walk(src.tree)].filter(n=>['ModifierDefinition','FunctionDefinition'].includes(n.nodeType)&&n.body);
 const selected=new Map();
 for(const l of [line,...trace,...support]){
   const n=fns.find(n=>src.lineAt(n)<=l&&src.lineAt({src:(span(n)[1]-1)+':0:0'})>=l);assert(n,name+' line '+l);
   selected.set(n.id,n);
 }
 const source=[...selected.values()].map(n=>{
   const clean=src.text(n).replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\/\/[^\n]*|\/\*[\s\S]*?\*\//g,m=>m.startsWith('/')?m.replace(/[^\n]/g,' '):m);
   return clean.split('\n').map((l,i)=>l.trim()?(src.lineAt(n)+i)+' '+l.trim():'').filter(Boolean).join('\n');
 });
 const payload={model,state:{entry:name,source_lines:source,observation:trace},questions};
 const item=sha(bytes(payload)).slice(0,16);packets[item]=payload;
 manifest.items.push({item,project,entry:name,entry_id:old?.id||cross.id,line,source_sha256:digest,source_path:u.paths[0],
 source_functions:[...selected.values()].map(n=>src.lineAt(n)),oracle:gold,request_sha256:sha(bytes(payload))});
}
assert.equal(Object.keys(packets).length,10);freeze('requests.json',packets);freeze('manifest.json',manifest);console.log('Verified 10 packets');

import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
const R='experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot';
const D=R+'/acquisition/dc';
const H=b=>crypto.createHash('sha256').update(b).digest('hex');
const id='dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report';
const original='datasets/DeFiHackLabsCVEs/bsc@0x0288fba0bf19072d30490a0f3c81cd9b0634258a/source_code';
const oldConfig=JSON.parse(fs.readFileSync(original+'/config.json','utf8'));
const buggyInput=JSON.parse(oldConfig.SourceCode.startsWith('{{')?oldConfig.SourceCode.slice(1,-1):oldConfig.SourceCode);
const fixedRaw=fs.readFileSync(D+'/gym-fixed-sourcify.json');
const fixed=JSON.parse(fixedRaw);
if(fixed.match!=='exact_match'||fixed.creationMatch!=='exact_match'||fixed.runtimeMatch!=='exact_match')throw new Error('Fixed source match insufficient');
const fold=s=>s.replaceAll('\r\n','\n');
const old=buggyInput.sources['contracts/GymSinglePool.sol'].content;
const now=fixed.sources['contracts/GymSinglePool.sol'].content;
const body=s=>s.slice(s.indexOf('function depositFromOtherContract('),s.indexOf('function getUserLevelInSinglePool',s.indexOf('function depositFromOtherContract(')));
if(body(old).includes('external onlyBank')||!body(now).includes('external onlyBank'))throw new Error('Expected public-to-onlyBank target change absent');
if(!now.includes('require(msg.sender == vaultContractAddress'))throw new Error('onlyBank semantics absent');
if(!/function setVaultContractAddress[\s\S]{0,300}external onlyOwner/.test(now))throw new Error('trusted Bank setter guard absent');
function write(p,b){fs.mkdirSync(path.dirname(p),{recursive:true});fs.writeFileSync(p,b);}
function extract(sources,base){const files=[];for(const [name,v]of Object.entries(sources).sort(([a],[b])=>a.localeCompare(b))){if(name.startsWith('/')||name.split('/').includes('..'))throw new Error('unsafe original source path');const b=Buffer.from(v.content,'utf8');write(base+'/'+name,b);files.push({path:name,sha256:H(b),bytes:b.length});}return files;}
function copyTree(src,dst){let a=[];for(const n of fs.readdirSync(src).sort()){const p=src+'/'+n,q=dst+'/'+n;if(fs.lstatSync(p).isDirectory()){a.push(...copyTree(p,q));}else{const b=fs.readFileSync(p);write(q,b);a.push({path:q,sha256:H(b),bytes:b.length});}}return a;}
const sources={};
for(const [label,src]of [['buggy',buggyInput.sources],['fixed',fixed.sources]]){
 const base=D+'/snapshots/gym/'+label;
 const files=extract(src,base+'/pool');
 const bank=copyTree('vulnerability-atlas/content/supplemental-source/gym-bank/74fa4cf5',base+'/bank');
 const settings=label==='fixed'?fixed.stdJsonInput:buggyInput;
 write(base+'/pool.standard-input.json',JSON.stringify(settings,null,2)+'\n');
 write(base+'/bank.provenance.original.json',fs.readFileSync('docs/analysis/2026-10-21-gym-bank-flow/source-provenance.json'));
 if(label==='fixed')write(base+'/pool.metadata.json',JSON.stringify(fixed.metadata,null,2)+'\n');
 else write(base+'/pool.explorer-config.json',JSON.stringify(oldConfig,null,2)+'\n');
 const manifest={version:1,role:label,case_id:id,source_identity:label==='fixed'?'bsc@0x7df0bc661b6a239ae2f41f9548f6b17f7bd8328b':'bsc@0x0288fba0bf19072d30490a0f3c81cd9b0634258a',pool_files:files,bank_files:bank,source_sha256:H(Buffer.from(JSON.stringify(files))),compiler:label==='fixed'?fixed.compilation.compilerVersion:oldConfig.CompilerVersion,pool_verification:label==='fixed'?{match:fixed.match,creationMatch:fixed.creationMatch,runtimeMatch:fixed.runtimeMatch,deployment:fixed.deployment,verifiedAt:fixed.verifiedAt,raw_response:D+'/gym-fixed-sourcify.json',raw_response_sha256:H(fixedRaw)}:{explorer_config:original+'/config.json',config_sha256:H(fs.readFileSync(original+'/config.json')),source_equality:files.every(f=>fs.existsSync(original+'/'+f.path)&&fold(fs.readFileSync(original+'/'+f.path,'utf8'))===fold(src[f.path].content)),note:'Original explorer standard JSON source strings extracted without changing code; dataset modular source may differ only in line endings.'}};
 write(base+'/snapshot.provenance.json',JSON.stringify(manifest,null,2)+'\n');
 sources[label]={repository:null,revision:manifest.source_identity+';source-sha256:'+manifest.source_sha256,source_root:base,production_entrypoints:[base+'/pool/contracts/GymSinglePool.sol',base+'/bank/contracts/GymVaultsBank.sol'],source_provenance:base+'/snapshot.provenance.json',compiler:manifest.compiler};
}
const s=JSON.parse(fs.readFileSync(R+'/protocol/family-split.v1.json','utf8')).cases.find(s=>s.case_id===id);
const detail=JSON.parse(fs.readFileSync('vulnerability-atlas/content/detail-pages.json','utf8'))[id];
const review={case_id:id,project:'GYM Network',audit:'DeFiHackLabsCVEs/bsc@0x0288fba0bf19072d30490a0f3c81cd9b0634258a',family:s.family,split:s.split,eligibility:'verified_pair',scope:'authorization_safety',sources,target_rule:'Only the owner-configured Bank may register principal through depositFromOtherContract: Bank must first settle the caller reward and transfer the same token amount to SinglePool. Public users may use the complete Bank flow, not independently assert principal.',buggy_witness:'An unrelated caller directly invokes active SinglePool.depositFromOtherContract with chosen amount and own account. The function has no onlyBank modifier and _autoDeposit credits principal without collecting funds. That credited record is consumed by _withdraw to pay from existing pool balance. The genuine Bank path first transfers the exact registered reward amount and updates rewardDebt.',fix_reason:'Actual deployed GymSinglePool at bsc 0x7df0...328b has exact-match creation/runtime verified source and adds external onlyBank to the same entrypoint. onlyBank requires msg.sender==vaultContractAddress, whose setter is onlyOwner. Thus the unrelated caller cannot reach the principal registration; genuine Bank flow remains callable. Official incident analysis identifies this implementation as the project fix. This is not a synthesized edit or an upstream-only reference.',verification_method:'Static review of original explorer standard JSON and complete post-incident deployed exact-match Sourcify source, plus existing pre-attack Bank implementation/provenance and primary incident source. No new compilation, RPC state proof or EVM attack replay.',evidence_refs:[{url:'https://sourcify.dev/server/v2/contract/56/0x7df0bc661b6a239ae2f41f9548f6b17f7bd8328b?fields=all',path:D+'/gym-fixed-sourcify.json'},{url:'https://www.certik.com/ko/blog/gym-network-exploit-analysis'},...detail.primarySources.map(x=>({label:x.label,url:x.url})),{path:'docs/analysis/2026-10-21-gym-bank-flow/source-provenance.json'},{path:'docs/analysis/2026-10-21-gym-bank-flow/bank-upgrade-receipts.json'}],source_evidence:{buggy:['pool/contracts/GymSinglePool.sol: public depositFromOtherContract, _autoDeposit principal credit, _withdraw','bank/contracts/GymVaultsBank.sol:686-711 claimAndDepositSinglePool transfers then registers identical amount'],fixed:['pool/contracts/GymSinglePool.sol:150-153 onlyBank','pool/contracts/GymSinglePool.sol:286-294 guarded target entry','pool/contracts/GymSinglePool.sol: setVaultContractAddress external onlyOwner']},preconditions:['SinglePool initialized and active, owner-configured vaultContractAddress identifies the legitimate Bank.','For full loss witness, pool holds real GYMNET and forged deposit satisfies the selected period/withdrawal conditions.'],limitations:['Sourcify exact-match metadata is externally verified evidence, not an independent local recompilation.','Pair compares real deployed implementation sources; it does not certify the complete protocol free of other issues.','A normal transfer sample in old evidence is post-fix and is not used as a pre-attack state witness.','Fixed current/historical storage of vaultContractAddress was not freshly queried; correct trusted configuration is an explicit applicability assumption.'],reviewed_at:new Date().toISOString()};
write(D+'/gym.pair.review.v1.json',JSON.stringify(review,null,2)+'\n');
write(D+'/pairs.json',JSON.stringify({version:1,pairs:[review]},null,2)+'\n');
console.log(JSON.stringify({case_id:id,eligibility:review.eligibility,split:s.split,fixed_deployment:fixed.deployment,pool_sources:Object.keys(fixed.sources).length,buggy_source:sources.buggy.source_root,fixed_source:sources.fixed.source_root},null,2));

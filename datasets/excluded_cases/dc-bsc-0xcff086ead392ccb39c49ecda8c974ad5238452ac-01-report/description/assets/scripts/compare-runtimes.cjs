'use strict';
const fs=require('fs');
const crypto=require('crypto');
const {scenarioMatrix}=require('./tiny-evm.cjs');
const original=fs.readFileSync(require('path').join(__dirname, '../evidence/pool-runtime.hex'),'utf8').trim();
const reconstructed=fs.readFileSync(require('path').join(__dirname, '../reconstruction-runtime.hex'),'utf8').trim();
const originalResults=scenarioMatrix(original);
const reconstructedResults=scenarioMatrix(reconstructed);
const differences=[];
const compared=[];
for(const group of ['cases','extras','boundaries','chain']){
  const a=originalResults[group],b=reconstructedResults[group];
  if(a.length!==b.length)throw new Error('case count mismatch '+group);
  for(let i=0;i<a.length;i++){
    if(a[i].id!==b[i].id||JSON.stringify(a[i].input)!==JSON.stringify(b[i].input))throw new Error('input mismatch '+group+'/'+i);
    const fields=['status','returned','storage','committedChanges'];
    const mismatch=fields.filter(k=>JSON.stringify(a[i][k])!==JSON.stringify(b[i][k]));
    if(mismatch.length)differences.push({group,id:a[i].id,fields:mismatch,original:Object.fromEntries(mismatch.map(k=>[k,a[i][k]])),reconstructed:Object.fromEntries(mismatch.map(k=>[k,b[i][k]]))});
    compared.push({group,id:a[i].id,match:mismatch.length===0,status:a[i].status,returned:a[i].returned,committedChanges:a[i].committedChanges,originalSteps:a[i].steps,reconstructedSteps:b[i].steps});
  }
}
const digest=code=>crypto.createHash('sha256').update(Buffer.from(code.replace(/^0x/,''),'hex')).digest('hex');
const out={
  method:'Same explicit inputs, storage and code-size scenarios executed against original fetched runtime and separately compiled selected-path reconstruction. The interpreter executes actual opcodes and fails hard on unsupported opcodes. Comparison includes success/revert, return bytes, final storage and committed storage deltas.',
  scope:'Owner setter selector 0xbf699b4b, owner getter, associated ABI/nonpayable and receive/fallback behavior only. No original function name, full contract reconstruction, bytecode identity or chain replay is claimed.',
  limitations:['Custom unmetered EVM subset, not a production EVM.','The same interpreter is used for both runtimes; agreement is not an independent production-EVM validation.','Gas accounting, gas exhaustion, accounts/transaction mechanics, balances and nonce changes are omitted.','No external CALL, DELEGATECALL or CREATE; unsupported opcodes fail hard.','Initial owner/flag/mapping and external code sizes are supplied scenarios, not claims about historical chain state.'],
  originalRuntime:{bytes:(original.length-2)/2,sha256:digest(original)},
  reconstructedRuntime:{bytes:(reconstructed.length-2)/2,sha256:digest(reconstructed)},
  totalComparisons:compared.length,matches:compared.filter(x=>x.match).length,differences,compared,
  originalResults,reconstructedResults
};
const path=require('path').join(__dirname, '../runtime-differential.json');
fs.writeFileSync(path,JSON.stringify(out,null,2)+'\n');
console.log(JSON.stringify({output:path,originalRuntime:out.originalRuntime,reconstructedRuntime:out.reconstructedRuntime,totalComparisons:out.totalComparisons,matches:out.matches,differences},null,2));
if(differences.length)process.exitCode=1;

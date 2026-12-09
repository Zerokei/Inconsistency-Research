/* Offline, unmetered EVM subset for Carrot Pool owner-path validation.
 * Executes the original fetched runtime, not reconstructed Solidity.
 * Any unsupported opcode fails hard. No RPC, CALL, CREATE or implicit storage.
 */
'use strict';
const fs = require('fs');
const crypto = require('crypto');
const { keccak256 } = require(process.env.CARROT_KECCAK_MODULE || '/private/tmp/benddao-solc/node_modules/js-sha3');
const U256 = 1n << 256n;
const MASK = U256 - 1n;
const ADDR_MASK = (1n << 160n) - 1n;
const word = x => ((BigInt(x) % U256) + U256) % U256;
const hex = x => '0x' + word(x).toString(16).padStart(64, '0');
const signed = x => x >= (1n << 255n) ? x - U256 : x;
const toBuffer = x => Buffer.from(x.replace(/^0x/, ''), 'hex');
const toWordBuffer = x => toBuffer(hex(x));
const mappingKey = (caller, slot = 1n) => BigInt('0x' + keccak256(Buffer.concat([toWordBuffer(caller), toWordBuffer(slot)])));
const asObject = map => Object.fromEntries([...map.entries()].sort((a,b) => a[0] < b[0] ? -1 : 1).map(([k,v]) => [hex(k), hex(v)]));

function execute(runtime, calldata, context = {}, initialStorage = new Map()) {
  const code = Buffer.isBuffer(runtime) ? runtime : toBuffer(runtime);
  const data = Buffer.isBuffer(calldata) ? calldata : toBuffer(calldata);
  const storage = new Map(initialStorage);
  const stack = [];
  const steps = [];
  const stores = [];
  const reads = [];
  const extReads = [];
  const jumps = new Set();
  for (let p = 0; p < code.length; p++) {
    const o = code[p];
    if (o === 0x5b) jumps.add(p);
    if (o >= 0x60 && o <= 0x7f) p += o - 0x5f;
  }
  let mem = Buffer.alloc(0), pc = 0;
  const push = v => { if (stack.length >= 1024) throw new Error('stack overflow'); stack.push(word(v)); };
  const pop = () => { if (!stack.length) throw new Error('stack underflow'); return stack.pop(); };
  const offset = x => { if (x > 1048576n) throw new Error('memory/offset limit'); return Number(x); };
  const ensure = (p,n) => {
    if (p+n > 1048576) throw new Error('memory limit');
    if (p+n > mem.length) { const m=Buffer.alloc(Math.ceil((p+n)/32)*32); mem.copy(m); mem=m; }
  };
  const load = (buffer,p,n) => { const out=Buffer.alloc(n); if (p<buffer.length) buffer.copy(out,0,p,Math.min(buffer.length,p+n)); return out; };
  const memory = (p,n) => { ensure(p,n); return mem.subarray(p,p+n); };
  const binary = fn => { const a=pop(),b=pop(); push(fn(a,b)); };
  const finish = (status, returned = Buffer.alloc(0)) => {
    const final = status === 'success' ? storage : new Map(initialStorage);
    const changed = [...new Set([...initialStorage.keys(),...final.keys()])].filter(k => (initialStorage.get(k)||0n)!==(final.get(k)||0n));
    return {
      input:{calldata:'0x'+data.toString('hex'),caller:hex(context.caller||0n),origin:hex(context.origin||context.caller||0n),value:hex(context.value||0n),address:hex(context.address||0n),codeSizes:asObject(context.codeSizes||new Map()),storage:asObject(initialStorage)},
      status, returned:'0x'+returned.toString('hex'), steps:steps.length,
      visitedPCs:[...new Set(steps)].map(x=>'0x'+x.toString(16)),
      sloads:reads, sstoreAttempts:stores, extcodesizeReads:extReads,
      committedChanges:changed.map(k=>({slot:hex(k),before:hex(initialStorage.get(k)||0n),after:hex(final.get(k)||0n)})),
      storage:asObject(final)
    };
  };
  while (pc < code.length) {
    if (steps.length >= 100000) throw new Error('step limit');
    const at=pc, op=code[pc++]; steps.push(at);
    if(op>=0x60&&op<=0x7f){const n=op-0x5f;push(BigInt('0x'+load(code,pc,n).toString('hex')));pc+=n;continue;}
    if(op>=0x80&&op<=0x8f){const n=op-0x7f;if(stack.length<n)throw new Error('DUP underflow');push(stack[stack.length-n]);continue;}
    if(op>=0x90&&op<=0x9f){const n=op-0x8f;if(stack.length<=n)throw new Error('SWAP underflow');const i=stack.length-1;[stack[i],stack[i-n]]=[stack[i-n],stack[i]];continue;}
    switch(op){
      case 0x00:return finish('success');
      case 0x01:binary((a,b)=>a+b);break;
      case 0x02:binary((a,b)=>a*b);break;
      case 0x03:binary((a,b)=>a-b);break;
      case 0x04:binary((a,b)=>b===0n?0n:a/b);break;
      case 0x05:binary((a,b)=>b===0n?0n:signed(a)/signed(b));break;
      case 0x06:binary((a,b)=>b===0n?0n:a%b);break;
      case 0x08:{const a=pop(),b=pop(),m=pop();push(m===0n?0n:(a+b)%m);break;}
      case 0x09:{const a=pop(),b=pop(),m=pop();push(m===0n?0n:(a*b)%m);break;}
      case 0x0a:{let a=pop(),b=pop(),v=1n;while(b){if(b&1n)v=word(v*a);a=word(a*a);b>>=1n;}push(v);break;}
      case 0x10:binary((a,b)=>a<b?1n:0n);break;
      case 0x11:binary((a,b)=>a>b?1n:0n);break;
      case 0x12:binary((a,b)=>signed(a)<signed(b)?1n:0n);break;
      case 0x13:binary((a,b)=>signed(a)>signed(b)?1n:0n);break;
      case 0x14:binary((a,b)=>a===b?1n:0n);break;
      case 0x15:push(pop()===0n?1n:0n);break;
      case 0x16:binary((a,b)=>a&b);break;
      case 0x17:binary((a,b)=>a|b);break;
      case 0x18:binary((a,b)=>a^b);break;
      case 0x19:push(MASK^pop());break;
      case 0x1a:{const i=pop(),v=pop();push(i>=32n?0n:(v>>((31n-i)*8n))&255n);break;}
      case 0x1b:{const n=pop(),v=pop();push(n>=256n?0n:v<<n);break;}
      case 0x1c:{const n=pop(),v=pop();push(n>=256n?0n:v>>n);break;}
      case 0x1d:{const n=pop(),v=signed(pop());push(n>=256n?(v<0n?MASK:0n):v>>n);break;}
      case 0x20:{const p=offset(pop()),n=offset(pop());push(BigInt('0x'+keccak256(memory(p,n))));break;}
      case 0x30:push(context.address||0n);break;
      case 0x32:push(context.origin||context.caller||0n);break;
      case 0x33:push(context.caller||0n);break;
      case 0x34:push(context.value||0n);break;
      case 0x35:{const p=pop();push(p>BigInt(data.length)?0n:BigInt('0x'+load(data,Number(p),32).toString('hex')));break;}
      case 0x36:push(data.length);break;
      case 0x37:{const p=offset(pop()),q=offset(pop()),n=offset(pop());ensure(p,n);load(data,q,n).copy(mem,p);break;}
      case 0x38:push(code.length);break;
      case 0x39:{const p=offset(pop()),q=offset(pop()),n=offset(pop());ensure(p,n);load(code,q,n).copy(mem,p);break;}
      case 0x3b:{const a=pop()&ADDR_MASK;const n=(context.codeSizes||new Map()).get(a)||0n;push(n);extReads.push({pc:'0x'+at.toString(16),address:hex(a),size:hex(n)});break;}
      case 0x50:pop();break;
      case 0x51:{const p=offset(pop());push(BigInt('0x'+memory(p,32).toString('hex')));break;}
      case 0x52:{const p=offset(pop()),v=pop();ensure(p,32);toWordBuffer(v).copy(mem,p);break;}
      case 0x53:{const p=offset(pop()),v=pop();ensure(p,1);mem[p]=Number(v&255n);break;}
      case 0x54:{const k=pop(),v=storage.get(k)||0n;reads.push({pc:'0x'+at.toString(16),slot:hex(k),value:hex(v)});push(v);break;}
      case 0x55:{const k=pop(),v=pop(),old=storage.get(k)||0n;stores.push({pc:'0x'+at.toString(16),slot:hex(k),before:hex(old),after:hex(v)});storage.set(k,v);break;}
      case 0x56:{const p=Number(pop());if(!jumps.has(p))throw new Error('bad JUMP '+p.toString(16));pc=p;break;}
      case 0x57:{const p=pop(),c=pop();if(c!==0n){if(p>BigInt(code.length)||!jumps.has(Number(p)))throw new Error('bad JUMPI '+p.toString(16));pc=Number(p);}break;}
      case 0x58:push(at);break;
      case 0x59:push(mem.length);break;
      case 0x5b:break;
      case 0x5f:push(0n);break;
      case 0xf3:{const p=offset(pop()),n=offset(pop());return finish('success',Buffer.from(memory(p,n)));}
      case 0xfd:{const p=offset(pop()),n=offset(pop());return finish('revert',Buffer.from(memory(p,n)));}
      default:throw new Error('UNSUPPORTED OPCODE 0x'+op.toString(16)+' at 0x'+at.toString(16));
    }
  }
  return finish('success');
}

function scenarioMatrix(runtime) {
  const ownerEOA=0x8958c8689d325fd9e2a1ede3d5dc1acfcfb65742n;
  const ownerContract=0x5575406ef6b15eec1986c412b9fbe144522c45aen;
  const approved=0xcff086ead392ccb39c49ecda8c974ad5238452acn;
  const stranger=0xb4c79dab8f259c7aee6e5b2aa729821864227e84n;
  const newEOA=0x1111111111111111111111111111111111111111n;
  const ownTypes=[['zero',0n],['EOA',ownerEOA],['contract',ownerContract]];
  const cases=[];
  for(const [ownType,owner] of ownTypes){
    for(const flag of [0n,1n]){
      for(const [callerRole,caller] of [['owner',owner],['whitelist',approved],['stranger',stranger]]){
        if(caller===0n)continue; // not an externally realizable caller
        for(const [newType,newOwner] of [['zero',0n],['EOA',newEOA],['contract',ownerContract]]){
          const state=new Map([[3n,flag],[5n,owner],[mappingKey(approved),1n]]);
          const data='0xbf699b4b'+hex(newOwner).slice(2);
          const actual=execute(runtime,data,{caller,codeSizes:new Map([[ownerContract,10n]])},state);
          const contractFlag=flag!==0n||ownType==='contract';
          const expected=contractFlag?caller===owner:caller===owner||caller===approved;
          if((actual.status==='success')!==expected)throw new Error('matrix mismatch: '+[ownType,flag,callerRole,newType]);
          if(!expected&&actual.committedChanges.length)throw new Error('revert committed state');
          if(expected&&BigInt(actual.storage[hex(5n)])!==newOwner)throw new Error('owner update mismatch');
          cases.push({id:[ownType,'flag'+flag,callerRole,'new'+newType].join('/'),expected:expected?'success':'revert',...actual});
        }
      }
    }
  }
  const state=new Map([[3n,0n],[5n,ownerEOA],[mappingKey(approved),1n]]);
  const extras=[];
  for(const [id,data,value] of [
    ['getter-before','0x8da5cb5b',0n],
    ['setter-nonzero-value','0xbf699b4b'+hex(newEOA).slice(2),1n],
    ['setter-short-argument','0xbf699b4b'+'11'.repeat(31),0n],
    ['setter-noncanonical-address','0xbf699b4b'+hex((1n<<160n)+newEOA).slice(2),0n],
    ['setter-no-argument','0xbf699b4b',0n],
    ['getter-nonzero-value','0x8da5cb5b',1n],
    ['getter-trailing-calldata','0x8da5cb5b'+'ff'.repeat(10),0n],
    ['receive-empty-zero-value','0x',0n],
    ['receive-empty-nonzero-value','0x',1n],
    ['unknown-selector','0xdeadbeef',0n],
    ['nonempty-short-selector','0x010203',0n]
  ]){
    extras.push({id,...execute(runtime,data,{caller:approved,value,codeSizes:new Map([[ownerContract,10n]])},state)});
  }
  const boundaries=[];
  const boundary = (id, caller, initial, expected, expectedOwner, expectedFlag, input) => {
    const r=execute(runtime,input||('0xbf699b4b'+hex(newEOA).slice(2)),{caller,origin:ownerEOA,codeSizes:new Map([[ownerContract,10n]])},initial);
    if(r.status!==expected)throw new Error('boundary status mismatch: '+id);
    if(expected==='success' && (BigInt(r.storage[hex(5n)])!==expectedOwner || BigInt(r.storage[hex(3n)])!==expectedFlag))throw new Error('boundary storage mismatch: '+id);
    if(expected==='revert' && r.committedChanges.length)throw new Error('boundary revert committed changes: '+id);
    boundaries.push({id,...r});
  };
  const upperOwner=0xabcden<<160n, upperFlag=0x765432n<<8n;
  boundary('packed-owner-high-bits-preserved',approved,new Map([[3n,upperFlag],[5n,upperOwner|ownerEOA],[mappingKey(approved),1n]]),'success',upperOwner|newEOA,upperFlag);
  boundary('packed-flag-high-bits-preserved',ownerContract,new Map([[3n,upperFlag],[5n,upperOwner|ownerContract],[mappingKey(approved),1n]]),'success',upperOwner|newEOA,upperFlag|1n);
  boundary('mapping-upper-byte-does-not-authorize',approved,new Map([[3n,0n],[5n,ownerEOA],[mappingKey(approved),0x100n]]),'revert');
  boundary('mapping-nonzero-low-byte-authorizes',approved,new Map([[3n,0n],[5n,ownerEOA],[mappingKey(approved),2n]]),'success',newEOA,0n);
  boundary('flag-nonzero-low-byte-enforces-owner',approved,new Map([[3n,2n],[5n,ownerEOA],[mappingKey(approved),1n]]),'revert');
  boundary('origin-owner-does-not-authorize-stranger',stranger,state,'revert');
  boundary('trailing-calldata-permitted',approved,state,'success',newEOA,0n,'0xbf699b4b'+hex(newEOA).slice(2)+'aabbcc');
  const chain=[];
  let chainState=state;
  for(const [id,caller,newOwner] of [
    ['EOA-to-contract-via-whitelist',approved,ownerContract],
    ['nonowner-after-contract-owner',approved,newEOA],
    ['contract-owner-to-EOA-flag-becomes-sticky',ownerContract,newEOA],
    ['whitelist-after-sticky-EOA',approved,stranger],
    ['EOA-owner-after-sticky-flag',newEOA,stranger]
  ]){
    const r=execute(runtime,'0xbf699b4b'+hex(newOwner).slice(2),{caller,codeSizes:new Map([[ownerContract,10n]])},chainState);
    chain.push({id,...r});
    chainState=new Map(Object.entries(r.storage).map(([k,v])=>[BigInt(k),BigInt(v)]));
  }
  return {cases,extras,boundaries,chain};
}

if(require.main===module){
  const code=fs.readFileSync(require('path').join(__dirname, '../evidence/pool-runtime.hex'),'utf8').trim();
  const output={
    method:'Direct execution of fetched original Pool runtime with caller/code-size/storage scenarios; no reconstructed predicate substitutes for opcode execution. The expected predicate is only an assertion after execution.',
    limitations:['Unmetered custom opcode subset, not a production EVM.','No chain state or original attack transaction replay. Storage and external code sizes are explicitly supplied scenarios.','No CALL/DELEGATECALL/CREATE simulation; unsupported opcodes fail hard.','Only the selector 0xbf699b4b path and owner getter are exercised.'],
    runtimeBytes:(code.length-2)/2,
    runtimeSha256:crypto.createHash('sha256').update(toBuffer(code)).digest('hex'),
    mappingCarrotSlot1:hex(mappingKey(0xcff086ead392ccb39c49ecda8c974ad5238452acn)),
    ...scenarioMatrix(code)
  };
  const out=require('path').join(__dirname, '../bytecode-validation.json');
  fs.writeFileSync(out,JSON.stringify(output,null,2)+'\n');
  console.log(JSON.stringify({output:out,runtimeBytes:output.runtimeBytes,cases:output.cases.length,success:output.cases.filter(x=>x.status==='success').length,revert:output.cases.filter(x=>x.status==='revert').length,extras:output.extras.map(x=>({id:x.id,status:x.status,returned:x.returned,committedChanges:x.committedChanges})),boundaries:output.boundaries.map(x=>({id:x.id,status:x.status})),chain:output.chain.map(x=>({id:x.id,status:x.status,committedChanges:x.committedChanges}))},null,2));
}
module.exports={execute,scenarioMatrix,mappingKey,hex};

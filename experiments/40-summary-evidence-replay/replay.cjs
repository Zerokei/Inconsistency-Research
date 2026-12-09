const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {Worker} = require('node:worker_threads');
const root = path.resolve(__dirname, '../..');
const prior = 'experiments/39-source-role-inventory';
const bindings = {};
function read(file) {
  const data = fs.readFileSync(path.resolve(root, file));
  bindings[file] = digest(data);
  return data;
}
function digest(data) { return createHash('sha256').update(data).digest('hex'); }
function json(file) { return JSON.parse(read(file)); }
function save(name, obj) { fs.writeFileSync(path.join(__dirname,name), JSON.stringify(obj,null,2)+'\n'); }
const proto = json(path.relative(root,path.join(__dirname,'protocol.json')));
const spec = json(prior+'/manifest.json');
if (digest(read('datasets/manifest.json')) !== spec.manifest_sha256) throw Error('registry changed');
const key = ref => [ref.source_id,ref.start,ref.length].join(':');
function load(label,sample) {
  const store = 'experiments/22-shared-fact-store/results/validation-stores-v1/'+sample+'/store';
  const records = kind => fs.readdirSync(path.join(root,store,kind)).sort().flatMap(name => json(store+'/'+kind+'/'+name).records);
  const catalog = json(store+'/catalog.json');
  const queue = json('experiments/26-static-to-llm-handoff/results/all-v1/'+sample+'/candidate-queue.json');
  const files = new Map();
  for (const s of spec.projects[label].files) {
    const source = catalog.sources.find(r=>r.path===s.path);
    const bytes = read(s.path);
    if (digest(bytes)!==s.sha256 || source.sha256!==s.sha256) throw Error('source changed');
    files.set(source.id,bytes);
  }
  const related = new Map(records('state-relations').map(r=>[r.variable_ref,r]));
  const funcs = new Map(catalog.function_index.filter(f=>f.implemented && files.has(f.source_ref.source_id)
      && !f.canonical_name.includes('.slitherConstructor')).map(f=>[f.id,f]));
  const ranks = new Map();
  for (const c of queue.candidates) for (const id of c.function_refs) if (funcs.has(id)) {
    const k = key(funcs.get(id).source_ref);
    ranks.set(k,Math.min(ranks.get(k)??Infinity,c.rank));
  }
  const candidates = new Map();
  const spans = new Map();
  function add(ref,name) {
    const k=key(ref);
    spans.set(k,{name,ref});
    return k;
  }
  for (const v of records('variables')) {
    if (v.origin!=='state'||!files.has(v.source_ref.source_id)) continue;
    const k=add(v.source_ref,v.name);
    if (!candidates.has(k)) candidates.set(k,{k,name:v.name,neighbors:new Set()});
    const rel=related.get(v.id);
    if (!rel) continue;
    for (const id of [...rel.reader_function_refs,...rel.writer_function_refs]) {
      const f=funcs.get(id);
      if (f) candidates.get(k).neighbors.add(add(f.source_ref,f.canonical_name));
    }
  }
  const summary=read(prior+'/'+label+'.md').toString();
  const words=new Set(summary.match(/[a-zA-Z_$][a-zA-Z0-9_$]*/g));
  const ordered=[...candidates.values()].map(c=>({...c,neighbors:[...c.neighbors].sort(),
    best:Math.min(...[...c.neighbors].map(k=>ranks.get(k)??Infinity)),mentioned:words.has(c.name)}));
  ordered.sort((a,b)=>a.best-b.best || b.neighbors.length-a.neighbors.length || a.k.localeCompare(b.k,'en'));
  return {ordered,spans,files};
}
const dir=process.argv[2];
const workerFile=path.resolve(dir,'tikTokenizerWorker.js'), vocab=path.resolve(dir,'o200k_base.tiktoken');
const worker=new Worker(workerFile);
let seq=0;
function request(fn,...args) { return new Promise((resolve,reject)=>{
  worker.once('message',r=>r.err?reject(Error(String(r.err))):resolve(r.res));
  worker.postMessage({id:++seq,fn,args});
}); }
async function run() {
  const enc=await request('init',vocab,'o200k_base',true);
  for (const [label,sample] of Object.entries(proto.projects)) {
    const {ordered,spans,files}=load(label,sample);
    const results={};
    for (const arm of ['static','assisted']) {
      const queue=arm==='static'?ordered:[...ordered].sort((a,b)=>Number(b.mentioned)-Number(a.mentioned));
      const covered=new Set(), log=[];
      let text='',tokens=0;
      for (const c of queue) {
        const added=[c.k,...c.neighbors].filter(k=>!covered.has(k));
        const next=text+added.map(k=>{
          const {ref}=spans.get(k);
          return '// '+k+'\n'+files.get(ref.source_id).subarray(ref.start,ref.start+ref.length).toString()+'\n\n';
        }).join('');
        const cost=added.length?(await request('encode',enc,next)).length:tokens;
        const accepted=cost<=proto.budget;
        log.push({name:c.name,id:c.k,mentioned:c.mentioned,best_entry_rank:Number.isFinite(c.best)?c.best:null,
          rank:log.length+1,accepted,before:tokens,increment:cost-tokens});
        if (accepted) {text=next; tokens=cost; added.forEach(k=>covered.add(k));}
      }
      fs.writeFileSync(path.join(__dirname,label+'.'+arm+'.txt'),text);
      results[arm]={tokens,packet_sha256:digest(text),log,spans:[...covered].map(k=>({k,name:spans.get(k).name}))};
    }
    const delta={};
    for (const [a,b] of [['assisted','static'],['static','assisted']]) {
      const retained=new Set(results[b].log.filter(x=>x.accepted).map(x=>x.id));
      const included=new Set(results[b].spans.map(x=>x.k));
      delta[a+'_only']={selected:results[a].log.filter(x=>x.accepted&&!retained.has(x.id)),
        evidence:results[a].spans.filter(x=>!included.has(x.k))};
    }
    save(label+'.json',{...results,delta});
  }
  save('manifest.json',{protocol:proto,bindings,vocab_sha256:digest(fs.readFileSync(vocab)),worker_sha256:digest(fs.readFileSync(workerFile))});
}
run().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>worker.terminate());

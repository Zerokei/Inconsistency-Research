// Offline replay of frozen candidate lists. Usage: node replay.cjs <tokenizer directory>
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { Worker } = require('node:worker_threads');
const root = path.resolve(__dirname, '../..');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const bindings = {};
function bound(file) {
  const bytes = fs.readFileSync(file);
  bindings[path.relative(root, file)] = hash(bytes);
  return JSON.parse(bytes);
}
const protocol = bound(path.join(__dirname, 'protocol.json'));
const dir = process.argv[2];
const vocab = path.join(dir, 'o200k_base.tiktoken');
const workerPath = path.join(dir, 'tikTokenizerWorker.js');
const worker = new Worker(path.resolve(workerPath));
let seq = 0;
function request(fn, ...args) {
  return new Promise((resolve, reject) => {
    worker.once('message', msg => msg.err ? reject(Error(String(msg.err))) : resolve(msg.res));
    worker.postMessage({id: ++seq, fn, args});
  });
}
async function run() {
  const tokenizer = await request('init', vocab, 'o200k_base', true);
  const results = [];
  for (const sample of protocol.samples) {
    const archived = bound(path.join(root, 'experiments/23-static-screening-feasibility/results/all-v1', sample, 'candidates.json'));
    const cat = bound(path.join(root, archived.bindings.project_catalog.path));
    const queue = bound(path.join(root, 'experiments/26-static-to-llm-handoff/results/all-v1', sample, 'candidate-queue.json'));
    const files = new Map(cat.sources.map(s => {
      const bytes = fs.readFileSync(path.join(root, s.path));
      if (hash(bytes) !== s.sha256) throw Error('source mismatch');
      bindings[s.path] = s.sha256;
      return [s.id, bytes];
    }));
    const functions = new Map(cat.function_index.map(f => [f.id, f]));
    for (const arm of protocol.arms) {
      const candidates = arm === 'top40' ? queue.candidates.slice(0, 40).map(c => ({
        rank:c.rank, root_refs:c.function_refs, evidence_function_refs:c.function_refs,
        candidate_id:c.candidate_id, reason:c.soft_lane_memberships
      })) : archived.strategies[arm].candidates;
      const covered = new Set();
      let packet = '', tokens = 0;
      const log = [];
      for (const c of candidates) {
        const added = new Map();
        for (const id of c.evidence_function_refs) {
          const ref = functions.get(id).source_ref;
          const key = [ref.source_id, ref.start, ref.length].join(':');
          if (!covered.has(key) && !added.has(key)) {
            const snippet = files.get(ref.source_id).subarray(ref.start, ref.start + ref.length).toString('utf8');
            added.set(key, '// ' + key + '\n' + snippet + '\n\n');
          }
        }
        const text = packet + [...added.values()].join('');
        const cost = added.size ? (await request('encode', tokenizer, text)).length : tokens;
        const fits = cost <= protocol.budget_per_project_per_arm;
        log.push({rank:c.rank, id:c.candidate_id, roots:c.root_refs, evidence:c.evidence_function_refs,
          reason:c.reason || c.relation_keys, fits, tokens_before:tokens, incremental_tokens:cost-tokens});
        if (fits) {
          packet = text;
          tokens = cost;
          for (const key of added.keys()) covered.add(key);
        }
      }
      const filename = sample + '-' + arm + '.txt';
      fs.writeFileSync(path.join(__dirname, filename), packet);
      results.push({sample, arm, tokens, spans:covered.size, sha256:hash(packet), filename, log});
    }
  }
  bindings['datasets/manifest.json'] = hash(fs.readFileSync(path.join(root,'datasets/manifest.json')));
  fs.writeFileSync(path.join(__dirname,'results.json'),JSON.stringify(results,null,2)+'\n');
  fs.writeFileSync(path.join(__dirname,'manifest.json'),JSON.stringify({bindings,worker_sha256:hash(fs.readFileSync(workerPath)),
    vocab_sha256:hash(fs.readFileSync(vocab)),model_calls:0,protocol:'protocol.json'},null,2)+'\n');
}
run().catch(e => {console.error(e); process.exitCode=1;}).finally(() => worker.terminate());

'use strict';
const model = require('./rules/218-model.cjs');
const {compact, declarations} = require('./authorization/effects.cjs');
const {addEncodedPulls} = require('./rules/250-encoded-pull.cjs');
// Load the locked 218 engine in isolation, as in frontend 313. Its public IR
// omits successful exit guards. Keep the historical worker and replay hashes intact.
const fs = require('node:fs');
const Module = require('node:module');
const engineFile = require.resolve('./rules/218-engine.cjs');
const local = new Module(engineFile, module);
local.filename = engineFile;
local.paths = module.paths;
const selector = 'node.name !== target.function ||';
const engineSource = fs.readFileSync(engineFile,'utf8');
if (require('node:crypto').createHash('sha256').update(engineSource).digest('hex') !==
    'a4956e15c9cad50dbb7bdb522aee5d93903a55b4f2db2e29ea7c22370f83910b' || engineSource.split(selector).length !== 2) throw Error('Unknown IR engine entry selector');
const originalRequire = local.require.bind(local);
const indexes = new WeakMap();
local.require = name => name === './218-model.cjs' ? {...model,index(units) {
  if (!indexes.has(units)) indexes.set(units,model.index(units));
  return indexes.get(units);
}} : originalRequire(name);
local._compile(engineSource.replace(selector, selector + ' node.id !== target.declaration_id ||') +
    '\nmodule.exports.Engine = Engine;',engineFile);
class CompletionIR extends local.exports.Engine {
  effect(frame, node, state, fields, confidence) {
    // A value-bearing CALL has both a value operand and a distinct bytes operand.
    // SEND and TRANSFER have only the value operand.
    if (frame.row.kind === 'low_level' && node.nodeType === 'FunctionCall') {
      const head = node.expression?.nodeType === 'FunctionCallOptions' ? node.expression.expression : node.expression;
      if (head?.nodeType === 'MemberAccess') {
        fields = {...fields, dispatch:head.memberName};
        const payload = frame.arguments[0];
        if (payload?.dispatchOperand) fields.dispatchOperand = model.reduceValue(payload.dispatchOperand);
        else if (payload?.abi?.method || payload?.fixedDispatch) fields.fixedDispatch = true;
      }
    }
    return super.effect(frame,node,state,fields,confidence);
  }
  evaluate(node, frame, state, options = {}) {
    const parent = this.logicalCapture;
    const encoder = node?.nodeType==='FunctionCall' && model.type(node.expression?.expression || {})==='abi' &&
      ['encodeWithSelector','encodeWithSignature','encodeCall'].includes(node.expression.memberName);
    const children = encoder ? [node.arguments[0]] : node?.nodeType === 'UnaryOperation' && node.operator === '!' ? [node.subExpression] :
      node?.nodeType === 'BinaryOperation' && ['&&','||'].includes(node.operator) ? [node.leftExpression,node.rightExpression] : null;
    const capture = children && new Map(children.map(child => [child,null]));
    if (capture) this.logicalCapture = capture;
    let result;
    try {
      result = super.evaluate(node,frame,state,options);
    } finally {
      if (capture) this.logicalCapture = parent;
    }
    if (capture && ['unary','binary'].includes(result?.kind)) {
      const operands = [...capture.values()];
      if (operands.every(Boolean) && operands.some(v => v.return_frame || this.logicalSizes?.has(v))) {
        // Keep the evaluated call frames even under negation or a nested short
        // circuit. The original evaluation already performed any side effects.
        const size = 1 + operands.reduce((n,v) => n + (this.logicalSizes?.get(v) || 1),0);
        if (size <= 64) {
          const refs = operands.map(v => ({kind:v.kind,text:v.text,origins:v.origins,
            return_frame:v.return_frame,external_frame:v.external_frame,
            ...(this.logicalSizes?.has(v) && {operator:v.operator,operands:v.operands}),
            ...(v.origin_precision && {origin_precision:v.origin_precision})}));
          result = {...result,operator:node.operator,operands:refs};
          (this.logicalSizes ||= new WeakMap()).set(result,size);
        }
      }
    }
    if (encoder && result && capture) {
      const first=node.arguments[0];
      const selected=first.memberName==='selector' ? first.expression : first;
      const method=this.model.declarations.get(selected.referencedDeclaration);
      const fixed=method?.nodeType==='FunctionDefinition' || first.nodeType==='Literal';
      if (fixed) result={...result,fixedDispatch:true};
      else if (capture.get(first)) result={...result,dispatchOperand:capture.get(first)};
    } else if (result?.return_frame && this.dispatchReturns?.has(result.return_frame)) {
      result={...result,...this.dispatchReturns.get(result.return_frame)};
    }
    if (parent?.has(node)) parent.set(node,result);
    return result;
  }
  functionCall(call, frame, state, options) {
    // address -> address payable preserves the address, through aliases and frames.
    if (call.kind === 'typeConversion' && call.arguments?.length === 1 &&
        [call,call.arguments[0]].every(n => /^address(?: payable)?$/.test(model.type(n)))) {
      const address = this.evaluate(call.arguments[0],frame,state,options);
      return model.expression('type_conversion',address.text,[address]);
    }
    const result = super.functionCall(call, frame, state, options);
    const member = call.expression;
    if (!options.silent && !state.stopped && member.memberName === 'push' &&
        member.referencedDeclaration == null && call.arguments.length === 1 &&
        member.expression?.typeDescriptions?.typeString?.includes('[] storage')) {
      const storage = this.storagePath(member.expression, frame, state);
      if (storage) this.effect(frame, call, state, {kind:'state_write', operation:'append',storage});
    }
    return result;
  }
  run(frame, parent) {
    const result = super.run(frame, parent);
    if (result.value?.fixedDispatch || result.value?.dispatchOperand) {
      (this.dispatchReturns ||= new Map()).set(frame.id,result.value.fixedDispatch ?
        {fixedDispatch:true} : {dispatchOperand:result.value.dispatchOperand});
    }
    frame.row.success_conditions = result.success ? [...result.success.guards] : null;
    return result;
  }
}
const bounds = {maxFrames:650,maxSteps:26000,maxDepth:12,maxBranches:850};
function entryList(units) {
  const m = model.index(units), entries = [];
  for (const host of m.contracts) {
    const u = m.source(host);
    if (host.contractKind !== 'contract' || host.abstract || host.fullyImplemented === false || !u.production(host)) continue;

    const methods = new Map();
    for (const parent of m.bases(host)) for (const fn of parent.nodes) {
      if (fn.nodeType !== 'FunctionDefinition' || fn.kind === 'constructor' || fn.isConstructor ||
          !['public', 'external'].includes(fn.visibility)) continue;
      const sig = model.signature(fn);
      const key = (fn.kind === 'receive' ? 'receive' : '') + sig;
      if (!methods.has(key)) methods.set(key, fn);
    }
    for (const fn of methods.values()) {
      if (!fn.body || fn.constant || ['pure', 'view'].includes(fn.stateMutability)) continue;
      entries.push({host, fn, u, decl: m.owners.get(fn.id)});
    }
  }
  return {entries, m};
}

function entryTarget(row) {
  return {contract: row.host.name, function: row.fn.name, signature: model.signature(row.fn),
    declaration_id: row.fn.id, declaring_contract: row.decl.name, source_sha256: row.u.sha};
}
function irFor(units, row, engine = new CompletionIR(units, bounds)) {
  const ir = engine.extract(entryTarget(row));
  if (ir.entry.declaration_id !== row.fn.id) throw Error('Distinct fallback/receive declaration not resolved');
  if (ir.effects.some(e => e.kind === 'low_level_call') || ir.unresolved.some(r => r.reason === 'inline_assembly_not_fully_modeled'))
    return addEncodedPulls(ir, units);
  return ir;
}

const {provenance, facts} = require('./authorization/provenance.cjs');
const {specialize, dynamic, Unsupported} = require('./authorization/extent.cjs');
const ValueIR = provenance(CompletionIR);
const {references} = require('./authorization/reference.cjs');
const ReferenceIR = references(CompletionIR);
const ReferenceValueIR = references(ValueIR);
const {balanceSlot,snapshotReferences} = require('./authorization/transfer_units.cjs');
const TransferValueIR = snapshotReferences(ReferenceValueIR);
const EmptyArrays = specialize(ReferenceValueIR);

function observedIR(units, row, Observed, Plain) {
  try {
    const engine = new Observed(units,bounds);
    const raw = irFor(units,row,engine);
    const observation = engine.observation(raw);
    return {raw,observation,referenceIssue:observation.limit};
  } catch (error) {
    return {raw:irFor(units,row,new Plain(units,bounds)),referenceIssue:error.message};
  }
}

function arrayPath(ctx, row, m, names) {
  const args = model.formals(row.fn).flatMap((p,i) => dynamic(p) ? [i] : []);
  if (!args.length) return;
  const engine = new EmptyArrays(ctx.units,bounds);
  try {
    const raw = engine.extract(entryTarget(row));
    if (raw.bounds.truncated || raw.unresolved.length) return {args,limit:'incomplete IR'};
    return {args,ir:compact(raw,m,names),references:engine.observation(raw),trace:engine.trace};
  } catch (e) {
    if (e instanceof Unsupported) return {args,limit:e.message};
    throw e;
  }
}

function build(ctx) {
  const {entries,m} = entryList(ctx.units);
  const names = new Map(ctx.units.map(u => [u.sha,u.path]));
  const rows = [];
  const ledgers = new Map();
  const collections = new Map();
  const unitSlots = new Map();
  for (const row of entries) {
    const unit = m.source(row.fn), loc = unit.location(row.fn);
    const entry = {host:row.host.name,file:unit.path,host_file:row.u.path,line:loc.startLine,signature:model.signature(row.fn)};
    try {
      const {raw,observation,referenceIssue} = observedIR(ctx.units,row,ReferenceValueIR,ValueIR);
      if (!ledgers.has(row.host)) ledgers.set(row.host,require('./authorization/token_getters.cjs').tokenGetters(m,row.host));
      const record = {entry,ir:compact(raw,m,names),tokenLedgers:ledgers.get(row.host)};
      const query = fn => {
        const engine = new ReferenceIR(ctx.units,bounds);
        return {engine,raw:engine.extract(entryTarget({...row,fn,decl:m.owners.get(fn.id)}))};
      };
      if (!collections.has(row.host)) {
        let views;
        try {
          views = require('./authorization/collection_views.cjs').collectionViews(row.host,m,query);
        } catch (error) {
          views = {issue:error.message};
        }
        collections.set(row.host,views);
      }
      const views = collections.get(row.host);
      if (views?.issue) record.collectionIssue = views.issue;
      else if (views) record.collectionViews = views;
      if (observation?.stores?.length && !raw.bounds.truncated) {
        try {
          if (!unitSlots.has(row.host))
            unitSlots.set(row.host,record.tokenLedgers.balance || balanceSlot(m,row.host,query));
          const slot=unitSlots.get(row.host);
          if (slot) record.balanceSlot = slot;
          const balancePair=slot && record.ir.effects.filter(e=>e.slot?.id===slot).length>=2;
          const allowance=record.tokenLedgers.allowance;
          const units=balancePair || allowance && record.ir.effects.some(e=>e.slot?.id===allowance);
          const writeback=record.ir.effects.some(e=>e.slot?.seg.some(([t])=>t.startsWith('address') || t.startsWith('contract ')) &&
            e.value && (record.ir.values[e.value]?.k==='internal_result' || record.ir.values[e.value]?.op==='-'));
          if (units || writeback) {
            const projection=new TransferValueIR(ctx.units,bounds);
            projection.staticViews = /^0\.(?:[5-9]|\d{2,})\./.test(ctx.version) && ctx.evmVersion &&
              ['compiler-default','byzantium','constantinople','petersburg','istanbul','berlin','london',
               'paris','shanghai','cancun','prague','osaka'].includes(ctx.evmVersion);
            const trace=irFor(ctx.units,row,projection);
            // Reuse path and effect indices only for the identical execution.
            if (JSON.stringify(compact(trace,m,names))===JSON.stringify(record.ir)) {
              const refs=projection.observation(trace);
              if (!refs.limit) {
                if (units) record.unitTransfer={slot:slot || null,refs};
                else record.writebackRefs=refs;
              } else record.transferIssue=refs.limit;
            }
          }
        } catch (error) { record.transferIssue=error.message; }
      }
      rows.push(record);
      record.sites = facts(raw,m);
      if (observation) record.references = observation;
      if (referenceIssue) record.referenceIssue = referenceIssue;
      record.arrayPath = arrayPath(ctx,row,m,names);
    } catch (e) {
      if (rows.at(-1)?.entry === entry) rows.at(-1).extensionIssue = e.message;
      else rows.push({entry,error:e.message});
    }
  }
  const accountUses = require('./authorization/redeemable.cjs').summarize(ctx.units,m,entries,rows,
    (units,row)=>compact(irFor(units,row),m,names));
  const extra = {};
  extra.forwarding=require('./authorization/calldata.cjs').forwarding(m);
  if (/^0\.(?:[89]|[1-9]\d+)\./.test(ctx.version)) {
    extra.deltas = require('./authorization/deltas.cjs').summarize(ctx);
    extra.returns = require('./authorization/returns.cjs').summaries(ctx);
  }
  extra.immutable = [...m.declarations.values()].filter(d => d.stateVariable &&
    d.mutability === 'immutable' && ['address','address payable'].includes(model.type(d))).map(d=>d.id);
  if (Object.keys(ctx.methodTables || {}).length) {
    const edits = [];
    try {
      require('./authorization/wire.cjs').normalize(ctx,ctx.methodTables,edits);
      if (edits.length) for (const [i,row] of entries.entries()) {
        if (!rows[i].ir) continue;
        try {
          const {raw,observation,referenceIssue} = observedIR(ctx.units,row,ReferenceIR,CompletionIR);
          const wire = compact(raw,m,names);
          if (JSON.stringify(wire) !== JSON.stringify(rows[i].ir)) {
            rows[i].wire = wire;
            if (observation) rows[i].wireReferences = observation;
            if (referenceIssue) rows[i].wireReferenceIssue = referenceIssue;
          }
        } catch (e) { rows[i].wireIssue = e.message; }
      }
    } catch (error) {
      extra.wireIssue = error.message;
    } finally { for (const undo of edits.reverse()) undo(); }
  }
  return {rows,...extra,...require('./storage_uses.cjs').fieldUses(ctx.units),compilerVersion:ctx.version,accountUses:accountUses || {},state:declarations(m,new Set(entries.map(e => e.host))),
    units:Object.fromEntries(ctx.units.map(u => [u.path,{ast:u.tree}]))};
}
module.exports = {build};

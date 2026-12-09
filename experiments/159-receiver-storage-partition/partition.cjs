'use strict';

const {walk} = require('../73-smt-path-feasibility/ast.cjs');
const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {sourceAliases} = require('../116-cross-contract-source-authorization/task-builder.cjs');
const {receiverResolver} = require('../128-receiver-exclusion-proofs/context.cjs');
const {builtin, sender} = require('../128-receiver-exclusion-proofs/authority.cjs');

const address = n => /^address(?: payable)?$/.test(n?.typeDescriptions?.typeString);
const caller = Symbol('immediate caller');
const unknown = Symbol('unsupported');
function stop() { throw unknown; }

function partition(ctx, locate) {
  const entry = ctx.fn;
  if (Number(ctx.version.split('.')[1]) !== 8 || entry.stateMutability === 'payable' ||
      entry.returnParameters.parameters.length) return null;

  const writes = new Map(), events = new Map(), fields = new Map(), complete = new Set(), active = new Set();
  function inspect(fn, argumentsFromCaller) {
    if (!fn.body || fn.modifiers.length || fn.returnParameters.parameters.some(p => p.storageLocation === 'storage')) stop();
    const key = [fn.id, ...argumentsFromCaller.map(o => o === caller ? 'caller' : o ?? '?')].join('/');
    if (complete.has(key)) return;
    if (active.has(fn.id) || active.size >= 24 || complete.size >= 256) stop();
    active.add(fn.id);
    const parameters = new Map(fn.parameters.parameters.map((p,i) => [p.id,argumentsFromCaller[i]]));
    const locals = new Map(), reassigned = new Set();
    const nodes = [...walk(fn.body)];
    function recordAssignment(n) {
      if (n?.nodeType === 'Identifier') reassigned.add(n.referencedDeclaration);
      if (n?.nodeType === 'TupleExpression') n.components.forEach(recordAssignment);
    }
    for (const n of nodes) {
      if (n.nodeType === 'VariableDeclarationStatement' && n.declarations.length === 1 && n.declarations[0]) {
        locals.set(n.declarations[0].id,n.initialValue);
      }
      if (n.nodeType === 'Assignment') recordAssignment(n.leftHandSide);
      if (n.nodeType === 'UnaryOperation' && ['++','--','delete'].includes(n.operator)) recordAssignment(n.subExpression);
    }
    function binding(n, resolve, seen) {
      const id = n.referencedDeclaration;
      if (reassigned.has(id) || seen.has(id)) return;
      if (parameters.has(id)) return parameters.get(id);
      return resolve(locals.get(id), new Set([...seen,id]));
    }
    function senderOrigin(n, seen = new Set()) {
      if (sender(n)) return caller;
      if (n?.nodeType === 'Identifier' && address(n)) return binding(n,senderOrigin,seen);
    }
    // A value loaded from a caller-keyed mapping is not itself the caller.
    function storageRoot(n, seen = new Set()) {
      if (n?.nodeType === 'Identifier' && ctx.byId.get(n.referencedDeclaration)?.storageLocation === 'storage')
        return binding(n,storageRoot,seen);
      if (n?.nodeType === 'MemberAccess') return storageRoot(n.expression,seen);
      if (n?.nodeType !== 'IndexAccess') return;
      const base = n.baseExpression;
      if (base.nodeType === 'Identifier') {
        const field = ctx.byId.get(base.referencedDeclaration);
        if (field?.stateVariable && ctx.members.includes(field) && field.typeName?.nodeType === 'Mapping' &&
            field.typeName.keyType.name === 'address' && senderOrigin(n.indexExpression) === caller) return field.id;
      }
      return storageRoot(base,seen);
    }
    function write(lhs, site) {
      if (!lhs) return;
      if (lhs.nodeType === 'TupleExpression') { lhs.components.forEach(e => write(e,site)); return; }
      let head = lhs;
      while (['IndexAccess','MemberAccess'].includes(head.nodeType)) head = head.baseExpression || head.expression;
      const field = ctx.byId.get(head.referencedDeclaration);
      if (head.nodeType !== 'Identifier' || field?.nodeType !== 'VariableDeclaration') stop();
      if (!field.stateVariable && field.storageLocation !== 'storage') return;
      if (head === lhs && !field.stateVariable) stop();
      const root = ctx.byId.get(storageRoot(lhs));
      if (!root?.stateVariable) stop();
      fields.set(root.id,{name:root.name,...locate(root)});
      writes.set(site.id + '/' + root.id,{mapping:root.name,...locate(site)});
    }
    for (const n of nodes) {
      if (['InlineAssembly','NewExpression','FunctionCallOptions'].includes(n.nodeType) || n.function) stop();
      if (n.nodeType === 'Assignment') write(n.leftHandSide,n);
      if (n.nodeType === 'UnaryOperation' && ['++','--','delete'].includes(n.operator)) write(n.subExpression,n);
      if (n.nodeType !== 'FunctionCall' || ['typeConversion','structConstructorCall'].includes(n.kind)) continue;
      const head = n.expression;
      const target = ctx.byId.get(head.referencedDeclaration);
      if (target?.nodeType === 'ErrorDefinition') continue;
      if (target?.nodeType === 'EventDefinition') {
        // The authenticated address must be directly available to a consumer of the log.
        const indices = n.arguments.flatMap((arg,i) => senderOrigin(arg) === caller ? [i] : []);
        if (!indices.length || n.names?.length) stop();
        events.set(n.id + '/' + indices.join(','),{name:target.name,caller_arguments_zero_based:indices,...locate(n)});
        continue;
      }
      if (['require','assert','revert','type'].some(name => builtin(head,name))) continue;
      let callee = ctx.dispatch(head), args = n.arguments;
      const owner = ctx.owner.get(target);
      if (owner?.contractKind === 'library' && ['internal','private'].includes(target.visibility)) {
        if (head.nodeType === 'Identifier' || head.nodeType === 'MemberAccess' && head.expression.referencedDeclaration === owner.id)
          callee = target;
        else if (head.nodeType === 'MemberAccess' && /(?:bound|attached)_to/.test(head.typeDescriptions?.typeIdentifier)) {
          callee = target;
          args = [head.expression,...args];
        }
      }
      if (!callee || n.names?.length || callee.parameters.parameters.length !== args.length) stop();
      inspect(callee,callee.parameters.parameters.map((param,i) => {
        if (param.storageLocation !== 'storage') return address(param) ? senderOrigin(args[i]) : undefined;
        const root = storageRoot(args[i]);
        if (root === undefined) stop();
        return root;
      }));
    }
    active.delete(fn.id);
    complete.add(key);
  }
  try { inspect(entry,[]); }
  catch (err) { if (err === unknown) return null; throw err; }
  if (!writes.size) return null;
  return {kind:'all_writes_under_immediate_caller',entry:locate(entry),fields:[...fields.values()],
    writes:[...writes.values()],events:[...events.values()],resolved_function_contexts:complete.size};
}

// Source-to-certificate entry point. All paths leaving this function are neutral aliases.
function buildCertificates(sources, packets) {
  const aliases = sourceAliases(sources);
  const names = new Map(Object.entries(aliases).map(([alias,name]) => [name,alias]));
  const resolve = receiverResolver(parseSources(sources).views);
  return packets.map(packet => {
    function original(span) { return {...span,path:aliases[span.path]}; }
    const ctx = resolve({receiver:packet.receiver,entry:original(packet.entry),receiverDeclaration:original(packet.receiverDeclaration)});
    const locate = node => {
      const {path,start,end,startLine,endLine} = ctx.loc(node);
      if (!names.has(path)) throw Error('Unregistered source span');
      return {path:names.get(path),start,end,startLine,endLine};
    };
    return {task:packet.id,status:ctx ? 'resolved' : 'no_typed_entry',
      certificate:ctx ? partition(ctx,locate) : null};
  });
}
module.exports = {buildCertificates};

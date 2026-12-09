'use strict';
const { walk, nodes, callable } = require('../73-smt-path-feasibility/ast.cjs');
const uniq = (values) => [...new Set(values)];
const join = (...facts) => ({
  addresses: uniq(facts.flatMap((f) => f.addresses)),
  responses: uniq(facts.flatMap((f) => f.responses)),
});
const empty = () => join();
const key = (n) =>
  n?.referencedDeclaration > 0 ? n.referencedDeclaration : n?.name;
const readOnly = (n) =>
  ['view', 'pure'].includes(n?.stateMutability) || n?.constant === true;
const base = (n) =>
  ['IndexAccess', 'MemberAccess'].includes(n?.nodeType)
    ? base(n.baseExpression || n.expression)
    : n;

function analyze(u) {
  const byId = new Map([...walk(u.tree)].map((n) => [n.id, n]));
  const contracts = (u.tree.nodes || []).filter(
    (n) => n.nodeType === 'ContractDefinition',
  );
  const typeNames = new Set(contracts.map((c) => c.name));
  const libraryMembers = new Set(
    contracts
      .filter((c) => c.contractKind === 'library')
      .flatMap((c) => c.nodes.map((n) => n.id)),
  );
  const structs = new Set(
    [...byId.values()]
      .filter((n) =>
        ['StructDefinition', 'EnumDefinition'].includes(n.nodeType),
      )
      .map((n) => n.name),
  );
  const eligibleAddress = (p) => {
    let type = p.typeName;
    while (type?.nodeType === 'ArrayTypeName') type = type.baseType;
    if (!type) return false;
    if (type.nodeType === 'ElementaryTypeName') return type.name === 'address';
    return (
      type.nodeType === 'UserDefinedTypeName' &&
      !structs.has(
        (type.namePath || type.pathNode?.name || '').split('.').at(-1),
      )
    );
  };
  const out = [];
  for (const c of contracts.filter((c) => c.contractKind === 'contract')) {
    const slots = new Set(
      c.nodes
        .filter((n) => n.nodeType === 'VariableDeclaration')
        .map((n) => n.name),
    );
    const isSlot = (n) =>
      n?.nodeType === 'Identifier' &&
      (byId.get(n.referencedDeclaration)?.stateVariable ||
        (n.referencedDeclaration == null && slots.has(n.name)));
    for (const f of c.nodes) {
      if (
        f.nodeType !== 'FunctionDefinition' ||
        !f.body ||
        f.isConstructor ||
        f.kind === 'constructor' ||
        !['external', 'public'].includes(f.visibility) ||
        readOnly(f) ||
        u.dependency_only.some(
          (d) => d.start_line <= u.lineAt(f) && u.lineAt(f) <= d.end_line,
        )
      )
        continue;
      const env = new Map(),
        witnesses = new Map();
      for (const p of f.parameters.parameters.filter(eligibleAddress)) {
        const v = { addresses: [p.name], responses: [] };
        env.set(p.id, v);
        env.set(p.name, v);
      }
      const clone = (s) => ({
        env: new Map(s.env),
        gates: new Set(s.gates),
        prior: [...s.prior],
        control: [...s.control],
      });
      function expression(n, s) {
        if (!n) return empty();
        if (n.nodeType === 'Identifier') return s.env.get(key(n)) || empty();
        if (
          n.nodeType === 'MemberAccess' &&
          n.expression.name === 'msg' &&
          n.memberName === 'sender'
        )
          return { addresses: ['msg.sender'], responses: [] };
        if (n.nodeType === 'FunctionCall') {
          const e = callable(n);
          const values = n.arguments.map((a) => expression(a, s)),
            args = join(...values);
          if (
            n.kind === 'typeConversion' ||
            typeNames.has(e.name) ||
            e.nodeType === 'ElementaryTypeNameExpression'
          )
            return args;
          const target = byId.get(e.referencedDeclaration);
          if (
            target?.body?.statements.length === 1 &&
            target.body.statements[0].nodeType === 'Return' &&
            /^msg\s*\.\s*sender$/.test(
              u.text(target.body.statements[0].expression || target),
            )
          )
            return { addresses: ['msg.sender'], responses: [] };
          if (e.nodeType === 'MemberAccess') {
            const recv = expression(e.expression, s);
            const type = e.expression.typeDescriptions?.typeString || '';
            const extension =
              libraryMembers.has(e.referencedDeclaration) ||
              /\b(internal|bound_to)\b/.test(
                e.typeDescriptions?.typeString || '',
              ) ||
              ['push', 'pop', 'length'].includes(e.memberName);
            if (
              recv.addresses.length &&
              !extension &&
              !/^(type\(|struct |mapping\(|bytes(?:\d+)?(?: |$)|.*\[\])/.test(
                type,
              )
            ) {
              witnesses.set(n.id, {
                id: n.id,
                line: u.lineAt(n),
                receiver: u.text(e.expression),
                member: e.memberName,
                sources: recv.addresses,
                gated: recv.addresses.every((x) => s.gates.has(x)),
                evidence: [],
              });
              return {
                addresses: [],
                responses: uniq([n.id, ...recv.responses, ...args.responses]),
              };
            }
            return {
              addresses: [],
              responses: uniq([...recv.responses, ...args.responses]),
            };
          }
          return { addresses: [], responses: args.responses };
        }
        if (n.nodeType === 'IndexAccess' || n.nodeType === 'MemberAccess') {
          const parent = expression(n.baseExpression || n.expression, s);
          const index = expression(n.indexExpression, s);
          return {
            addresses: parent.addresses,
            responses: uniq([...parent.responses, ...index.responses]),
          };
        }
        const parts = join(...nodes(n).map((x) => expression(x, s)));
        return { addresses: [], responses: parts.responses };
      }
      function effect(n, s, kind, inputs, except) {
        const record = (id, link) => {
          const w = witnesses.get(id);
          if (w && id !== except)
            w.evidence.push({ line: u.lineAt(n), kind, link });
        };
        for (const id of inputs.responses) record(id, 'value');
        for (const id of s.control) record(id, 'condition');
        for (const id of s.prior) record(id, 'sequence');
      }
      function learnGate(cond, s) {
        if (cond?.operator === '&&') {
          learnGate(cond.leftExpression, s);
          learnGate(cond.rightExpression, s);
        } else if (cond?.operator === '==') {
          for (const [a, b] of [
            [cond.leftExpression, cond.rightExpression],
            [cond.rightExpression, cond.leftExpression],
          ])
            if (a.nodeType === 'Identifier' && isSlot(b))
              for (const x of s.env.get(key(a))?.addresses || [])
                s.gates.add(x);
        } else if (
          cond?.nodeType === 'IndexAccess' &&
          cond.indexExpression?.nodeType === 'Identifier' &&
          isSlot(cond.baseExpression)
        )
          for (const x of s.env.get(key(cond.indexExpression))?.addresses || [])
            s.gates.add(x);
      }
      function visit(n, s) {
        if (!n) return;
        if (['Block', 'UncheckedBlock'].includes(n.nodeType)) {
          for (const item of n.statements) {
            visit(item, s);
            if (['Return', 'RevertStatement', 'Throw'].includes(item.nodeType))
              break;
          }
          return;
        }
        if (n.nodeType === 'IfStatement') {
          const cond = expression(n.condition, s),
            yes = clone(s),
            no = clone(s);
          learnGate(n.condition, yes);
          for (const branch of [yes, no])
            branch.control.push(...cond.responses);
          visit(n.trueBody, yes);
          visit(n.falseBody, no);
          const exits = (b) =>
            ['Return', 'RevertStatement', 'Throw'].includes(
              (b?.statements?.at(-1) || b)?.nodeType,
            );
          if (!exits(n.trueBody))
            s.prior.push(...yes.prior.filter((id) => !s.prior.includes(id)));
          if (!exits(n.falseBody))
            s.prior.push(...no.prior.filter((id) => !s.prior.includes(id)));
          for (const k of new Set([...yes.env.keys(), ...no.env.keys()]))
            s.env.set(
              k,
              join(yes.env.get(k) || empty(), no.env.get(k) || empty()),
            );
          return;
        }
        if (
          ['ForStatement', 'WhileStatement', 'DoWhileStatement'].includes(
            n.nodeType,
          )
        ) {
          const nested = clone(s);
          nested.control.push(...expression(n.condition, nested).responses);
          visit(n.body, nested);
          return;
        }
        const e = n.expression;
        if (n.nodeType === 'VariableDeclarationStatement') {
          const value = expression(n.initialValue, s);
          for (const d of n.declarations.filter(Boolean)) {
            s.env.set(d.id, value);
            s.env.set(d.name, value);
          }
          return;
        }
        if (n.nodeType !== 'ExpressionStatement' || !e) return;
        if (e.nodeType === 'Assignment') {
          const v = expression(e.rightHandSide, s),
            lhs = e.leftHandSide;
          if (isSlot(base(lhs)))
            effect(e, s, 'storage', join(v, expression(lhs, s)));
          else if (lhs.nodeType === 'Identifier') s.env.set(key(lhs), v);
          return;
        }
        if (e.nodeType !== 'FunctionCall') return;
        const name = callable(e).name;
        if (name === 'require' || name === 'assert') {
          const cond = expression(e.arguments[0], s);
          s.control.push(...cond.responses);
          learnGate(e.arguments[0], s);
          return;
        }
        const value = expression(e, s),
          callee = callable(e),
          target = byId.get(callee.referencedDeclaration);
        if (
          target?.nodeType === 'EventDefinition' ||
          ['revert', 'assert', 'require'].includes(name) ||
          readOnly(target)
        )
          return;
        if (callee.nodeType !== 'MemberAccess' && !name) return;
        // A later state-changing call is a proxy for an effect, including an unresolved helper.
        effect(e, s, 'call', value, e.id);
        if (witnesses.has(e.id)) s.prior.push(e.id);
      }
      visit(f.body, { env, gates: new Set(), prior: [], control: [] });
      if (witnesses.size)
        out.push({
          contract: c.name,
          name: f.name || f.kind || 'fallback',
          line: u.lineAt(f),
          end: u.lineAt({
            src:
              Number(f.src.split(':')[0]) +
              Number(f.src.split(':')[1]) -
              1 +
              ':0:0',
          }),
          implementation: u.text(f),
          calls: [...witnesses.values()].map(({ id, ...v }) => v),
        });
    }
  }
  return out;
}
module.exports = { analyze };

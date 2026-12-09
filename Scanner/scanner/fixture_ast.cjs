"use strict";

// Project sources are supplied in memory; the caller chooses the local compiler module.
// Imports can only read the caller's SHA-256-validated source map.
const fs = require("node:fs");
const solc = require(process.argv[2]);
const { sources, entry, taskEvidence } = JSON.parse(fs.readFileSync(0, "utf8"));
const input = JSON.stringify({
  language: "Solidity",
  sources: { [entry]: { content: sources[entry] } },
  settings: { outputSelection: { "*": { "": ["ast"], ...(taskEvidence && { "*": ["evm.methodIdentifiers"] }) } } },
});

function loadRegisteredImport(sourceUnit) {
  if (Object.hasOwn(sources, sourceUnit)) {
    return { contents: sources[sourceUnit] };
  }
  return { error: `Import is outside the registered Solidity sources: ${sourceUnit}` };
}

const raw = typeof solc.compileStandardWrapper === "function"
  ? solc.compileStandardWrapper(input, loadRegisteredImport)
  : solc.compile(input, { import: loadRegisteredImport });
const output = JSON.parse(raw);
function evidence(contract, unit) {
  const fields = contract.nodes.filter(n => n.nodeType === "VariableDeclaration" && n.stateVariable);
  const methods = contract.nodes.filter(n => n.nodeType === "FunctionDefinition").map(fn => {
    const calls = [];
    function visit(n) {
      if (!n || typeof n !== "object") return;
      if (n.nodeType === "FunctionCall") {
        const e = n.expression.nodeType === "FunctionCallOptions" ? n.expression.expression : n.expression;
        if (e.nodeType === "Identifier" || (e.nodeType === "MemberAccess" && e.expression.nodeType === "Identifier")) {
          const literalArgs = n.arguments.map(a => a.nodeType === "Literal" ? a.value : null);
          const delegate = e.memberName === "delegatecall" &&
            e.typeDescriptions?.typeIdentifier?.startsWith("t_function_baredelegatecall_");
          calls.push({src: n.src, declaration: e.referencedDeclaration, receiver: e.expression?.referencedDeclaration,
            ...(delegate && {operation: "delegatecall"}), literalArgs});
        }
      }
      for (const child of Object.values(n)) visit(child);
    }
    visit(fn.body);
    return {id: fn.id, kind: fn.kind, src: fn.src, selector: fn.functionSelector,
      overrides: fn.baseFunctions ?? [], implemented: !!fn.body, calls,
      returns: fn.returnParameters.parameters.map(p => p.typeDescriptions?.typeString)};
  });
  return {src: contract.src, methods, fields: fields.map(({id, name, src, mutability}) => ({id, name, src, mutability})),
    selectors: output.contracts?.[unit]?.[contract.name]?.evm?.methodIdentifiers ?? {}};
}
const asts = Object.fromEntries(
  Object.entries(output.sources ?? {})
    .filter(([, source]) => source.ast?.nodeType === "SourceUnit")
    .map(([sourceUnit, { ast }]) => [
      sourceUnit,
      {
        ...(taskEvidence && {compiler: solc.version()}),
        nodes: ast.nodes.filter(node => node.nodeType === "ContractDefinition").map(node => ({
          nodeType: node.nodeType,
          id: node.id,
          name: node.name,
          abstract: node.abstract,
          fullyImplemented: node.fullyImplemented,
          contractKind: node.contractKind,
          linearizedBaseContracts: node.linearizedBaseContracts,
          ...(taskEvidence && evidence(node, sourceUnit)),
          nodes: node.nodes
            .filter(member => member.nodeType === "VariableDeclaration")
            .map(({ nodeType, stateVariable, name, typeName }) => ({
              nodeType,
              stateVariable,
              name,
              typeName: typeName && {
                nodeType: typeName.nodeType,
                name: typeName.name,
                referencedDeclaration: typeName.referencedDeclaration,
              },
            })),
        })),
      },
    ]),
);
const errors = (output.errors ?? [])
  .filter(error => typeof error === "string" ? error.includes("Error:") : error.severity === "error")
  .map(error => typeof error === "string"
    ? { message: error }
    : { errorCode: error.errorCode, message: error.message, sourceLocation: error.sourceLocation });
process.stdout.write(JSON.stringify({ asts, errors }));

'use strict';

const {walk} = require('./rules/73-ast.cjs');
const locationKey = loc => JSON.stringify([loc.path,loc.start,loc.end]);

// solc IDs in separate compilation units are unrelated. Join only exact source spans.
function declarations(views) {
  const positions=new Map(), owners=[];
  for (const view of views.filter(v=>v.mode==='typed')) {
    for (const node of view.tree.nodes.filter(n=>n.nodeType==='ContractDefinition')) {
      const owner={view,node};
      owners.push(owner);
      positions.set(locationKey(view.location(node)),owner);
      for (const member of node.nodes) positions.set(locationKey(view.location(member)),{view,node:member,owner});
    }
  }
  function ref(view,id) {
    const location=view.references.get(id);
    return location && positions.get(locationKey(location));
  }
  function lineage(host) {
    const chain=host.node.linearizedBaseContracts?.map(id=>ref(host.view,id));
    return chain?.length && chain.every(c=>c?.node.nodeType==='ContractDefinition') ? chain : [];
  }
  return {owners,ref,lineage};
}

function selector(node) {
  if (node.functionSelector) return node.functionSelector;
  let types;
  if (node.nodeType==='FunctionDefinition') {
    types=node.parameters.parameters.map(p=>p.typeDescriptions.typeString.replace(/ (memory|storage|calldata)( ref| pointer)?/g,''));
  } else if (node.nodeType==='VariableDeclaration' && node.stateVariable) {
    types=[];
    let type=node.typeName;
    while (type.nodeType==='Mapping' || type.nodeType==='ArrayTypeName') {
      types.push(type.keyType?.typeDescriptions.typeString || 'uint256');
      type=type.valueType || type.baseType;
    }
  } else return null;
  return (node.name || node.kind || 'fallback')+'('+types.join(',')+')';
}

function publicFunctions(chain) {
  if (!chain.length) return [];
  const host=chain[0], seen=new Set(), overridden=new Set(), result=[];
  for (const owner of chain) {
    const {view,node:contract}=owner;
    for (const node of contract.nodes) {
      if (!['public','external'].includes(node.visibility) || node.isConstructor || node.kind==='constructor' ||
          (!node.kind && node.nodeType==='FunctionDefinition' && node.name===contract.name)) continue;
      for (const id of [...(node.baseFunctions||[]),node.superFunction]) {
        const loc=view.references.get(id);
        if (loc) overridden.add(locationKey(loc));
      }
      const key=selector(node);
      if (!key || seen.has(key)) continue;
      seen.add(key); // A public getter or an override can hide a base implementation.
      if (node.nodeType!=='FunctionDefinition' || !node.body || overridden.has(locationKey(view.location(node)))) continue;
      if ((owner===host || view.production(contract)) && !view.production(node)) continue;
      result.push({owner,view,node});
    }
  }
  return result;
}

function hosts(index) {
  return index.owners.filter(({view,node})=>view.production(node) && node.contractKind==='contract' &&
    !node.abstract && node.fullyImplemented!==false);
}

// Lexical type names are hints for the source reader. Only export unambiguous
// struct shapes whose declarations the compiler actually resolved for this file.
function structTypes(unit, nodesById) {
  const shapes=new Map();
  for (const n of walk(unit.tree)) {
    if (n.nodeType!=='UserDefinedTypeName') continue;
    const def=nodesById.get(n.referencedDeclaration ?? n.pathNode?.referencedDeclaration);
    if (def?.nodeType!=='StructDefinition') continue;
    const name=unit.text(n).trim().replace(/\s*\.\s*/g,' . ');
    const members=Object.fromEntries(def.members.map(m=>[m.name,m.typeDescriptions.typeString]));
    const shape=JSON.stringify(members);
    if (shapes.has(name) && shapes.get(name)!==shape) shapes.set(name,null);
    else shapes.set(name,shape);
  }
  return Object.fromEntries([...shapes].filter(([,shape])=>shape).map(([name,shape])=>[name,JSON.parse(shape)]));
}

module.exports={declarations, publicFunctions, hosts, selector, locationKey, structTypes};

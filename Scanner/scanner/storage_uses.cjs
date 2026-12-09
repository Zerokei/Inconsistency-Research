'use strict';
const {nodes} = require('./rules/73-ast.cjs');

function fieldUses(units) {
  const parents = new Map(), uses = new Map(), fields = new Map(), members = new Map();
  function visit(node, parent, path) {
    parents.set(node,parent);
    if (node.nodeType==='Identifier' && node.referencedDeclaration>0) {
      const id=node.referencedDeclaration;
      if (!uses.has(id)) uses.set(id,[]);
      uses.get(id).push(node);
      if (node.typeDescriptions?.typeString?.startsWith('mapping(')) {
        if (!fields.has(id)) fields.set(id,[]);
        fields.get(id).push({node,path});
      }
    }
    if (node.nodeType==='MemberAccess' && node.referencedDeclaration>0 && /^uint\d*$/.test(node.typeDescriptions?.typeString)) {
      const id=node.referencedDeclaration;
      if (!members.has(id)) members.set(id,[]);
      members.get(id).push({node,path});
    }
    for (const child of nodes(node)) visit(child,node,path);
  }
  for (const unit of units) visit(unit.tree,null,unit.path);

  // A scalar local preserves the use only if every reference to that local
  // terminates in a difference. A reassignment, escaped alias or mixed use fails.
  function differenceRead(node, seen) {
    const use=parents.get(node);
    if (use?.nodeType==='BinaryOperation' && use.operator==='-' && !use.function && use.rightExpression===node)
      return true;
    if (use?.nodeType!=='VariableDeclarationStatement' || use.initialValue!==node || use.declarations.length!==1)
      return false;
    const id=use.declarations[0]?.id, refs=uses.get(id);
    if (!refs?.length || seen.has(id)) return false;
    const next=new Set(seen).add(id);
    return refs.every(ref=>differenceRead(ref,next));
  }
  const result={};
  for (const [id,refs] of fields) {
    const differences=[];
    const confined=refs.every(({node,path})=>{
      const index=parents.get(node);
      if (index?.nodeType!=='IndexAccess' || index.baseExpression!==node) return false;
      const use=parents.get(index);
      if (use?.nodeType==='Assignment' && use.operator==='=' && use.leftHandSide===index) return true;
      if (!differenceRead(index,new Set())) return false;
      differences.push([path,...index.src.split(':').slice(0,2).map(Number)]);
      return true;
    });
    if (confined && differences.length) result[id]=differences;
  }
  // Also accept a lower-bound clamp when the very same comparison operands
  // occur as a subtraction in the non-underflow branch.
  function operand(n) {
    if (n?.nodeType==='Identifier') return ['id',n.referencedDeclaration];
    if (n?.nodeType==='MemberAccess' && n.referencedDeclaration>0)
      return ['member',operand(n.expression),n.referencedDeclaration];
    if (n?.nodeType==='IndexAccess') return ['at',operand(n.baseExpression),operand(n.indexExpression)];
    return null;
  }
  function clampRead(node) {
    const test=parents.get(node), branch=parents.get(test);
    if (test?.operator!=='<' || test.function || test.rightExpression!==node ||
        branch?.nodeType!=='IfStatement' || branch.condition!==test || !branch.falseBody) return false;
    const same=(a,b)=> {
      const left=JSON.stringify(operand(a));
      return !left.includes('null') && left===JSON.stringify(operand(b));
    };
    const pending=[branch.falseBody];
    while (pending.length) {
      const n=pending.pop();
      if (n.nodeType==='BinaryOperation' && n.operator==='-' && !n.function &&
          same(n.leftExpression,test.leftExpression) && same(n.rightExpression,node)) return true;
      pending.push(...nodes(n));
    }
    return false;
  }
  // Normalize a scalar mapping element and a scalar struct member to the
  // same direct-use inventory. Keep the historical difference-only view too.
  for (const [id,refs] of fields) {
    const leaves=[];
    for (const {node,path} of refs) {
      let current=node;
      while (parents.get(current)?.nodeType==='IndexAccess' && parents.get(current).baseExpression===current)
        current=parents.get(current);
      if (current===node || !/^uint\d*$/.test(current.typeDescriptions?.typeString)) break;
      leaves.push({node:current,path});
    }
    if (leaves.length===refs.length) members.set(id,leaves);
  }
  const offsets={...result};
  for (const [id,refs] of members) {
    const negative=[];
    if (refs.every(({node,path})=>{
      const parent=parents.get(node);
      if (parent?.nodeType==='Assignment' && parent.operator==='=' && parent.leftHandSide===node) return true;
      if (clampRead(node)) return true;
      if (!differenceRead(node,new Set())) return false;
      negative.push([path,...node.src.split(':').slice(0,2).map(Number)]);
      return true;
    }) && negative.length) offsets[id]=negative;
  }
  return {differenceFields:result,claimOffsets:offsets};
}
module.exports = {fieldUses};

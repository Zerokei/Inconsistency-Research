'use strict';
const fs=require('node:fs');
const {compile}=require('./compiler.cjs');
const {walk}=require('./rules/73-ast.cjs');

// Report the declaration selected by solc for a constructor-time creation.
// Return source coordinates, never make a historical instance/address claim.
function inspect(input,solc){
  const build=compile(input.sources,input.settings,solc);
  if(build.errors) return {compiler:solc.version(),errors:build.errors};
  const contracts=new Map(), targets=[], declarations={}, edges=[];
  for(const u of build.units) {
    declarations[u.path]=[];
    for(const node of u.tree.nodes){
      if(['PragmaDirective','ImportDirective'].includes(node.nodeType)) continue;
      const loc=u.location(node);
      const record={name:node.name||node.nodeType,path:u.path,start_line:loc.startLine,end_line:loc.endLine};
      declarations[u.path].push(record);
      if(node.nodeType!=='ContractDefinition') continue;
      contracts.set(node.id,{node,u,record});
      if(u.businessTargets.includes(node.name)) targets.push(node.id);
    }
  }
  const queue=[...targets], expanded=new Set();
  for(let i=0;i<queue.length;i++){
    const id=queue[i];
    if(expanded.has(id)) continue;
    expanded.add(id);
    const host=contracts.get(id);
    for(const baseId of host.node.linearizedBaseContracts){
      const owner=contracts.get(baseId);
      for(const member of owner.node.nodes){
        const initializer=member.nodeType==='VariableDeclaration' ? member.value :
          member.kind==='constructor'||member.isConstructor ? member : null;
        if(!initializer) continue;
        for(const call of walk(initializer)){
          if(call.nodeType!=='FunctionCall') continue;
          const expr=call.expression;
          const create=expr.nodeType==='FunctionCallOptions'?expr.expression:expr;
          if(create.nodeType!=='NewExpression') continue;
          const type=create.typeName, child=contracts.get(type.referencedDeclaration ?? type.pathNode?.referencedDeclaration);
          if(!child && owner.u.mode==='legacy_ast' && type.nodeType==='UserDefinedTypeName')
            return {compiler:solc.version(),errors:[owner.u.path+' 旧 AST 无法绑定构造时创建的合约声明']};
          if(!child || child.node.contractKind!=='contract' || child.node.abstract || child.node.fullyImplemented===false) continue;
          const excluded=input.auxiliary.includes(child.u.path) || /^(?:Mock|Test|Harness|Fake)(?:[A-Z_0-9]|$)|(?:Mock|Harness|Test)$/.test(child.node.name);
          edges.push({host:host.record,site:{path:owner.u.path,line:owner.u.lineAt(create)},child:child.record,excluded});
          if(!excluded) queue.push(child.node.id);
        }
      }
    }
  }
  return {compiler:solc.version(),edges,declarations,errors:[]};
}
const input=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(inspect(input,require(input.compiler||'solc'))));

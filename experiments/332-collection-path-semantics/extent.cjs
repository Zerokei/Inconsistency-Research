'use strict';
// Abstract values on a slice of calldata. No graph vocabulary or scoring data.
const {walk} = require('../../Scanner/scanner/rules/73-ast.cjs');
const {formals,type,expression} = require('../../Scanner/scanner/rules/218-model.cjs');
const literal = x => expression('literal', String(x));
const normal = state => ({normal:state, exits:[]});
const dynamic = p => p.typeName?.nodeType === 'ArrayTypeName' && !p.typeName.length;
const comparison = new Map([
  ['==',(a,b)=>a===b], ['!=',(a,b)=>a!==b], ['<',(a,b)=>a<b], ['>',(a,b)=>a>b],
  ['<=',(a,b)=>a<=b], ['>=',(a,b)=>a>=b], ['&&',(a,b)=>a&&b], ['||',(a,b)=>a||b],
]);
class Unsupported extends Error {}
function scalar(v) {
  if (v?.kind !== 'literal') return undefined;
  if (v.text === 'true' || v.text === 'false') return v.text === 'true';
  if (/^(?:[0-9]+|0x[0-9a-f]+)$/i.test(v.text)) return BigInt(v.text);
}
function evidence(m,node) {
  const a=m.evidence(node);
  return [a.source_sha256,a.start_line,a.end_line,a.start_byte,a.end_byte];
}
function specialize(Base) {
  return class ExtentIR extends Base {
    constructor(...args) {
      super(...args);
      this.extents=new WeakMap();
      this.lengthOrigins=new WeakMap();
      this.outputs=new Map();
      this.trace=[];
    }
    frame(properties,state) {
      const f=super.frame(properties,state);
      if (properties.kind==='entry') {
        formals(f.decl).forEach((p,i)=>{
          if (dynamic(p)) this.extents.set(f.arguments[i],{size:0n,source:['argument',i]});
        });
      }
      return f;
    }
    run(frame,state) {
      const result=super.run(frame,state);
      if (result.value) this.outputs.set(frame.id,result.value);
      return result;
    }
    record(f,node,kind,extra={}) {
      this.trace.push({frame:f.id,site:evidence(this.model,node),kind,...extra});
    }
    statement(node,f,state,placeholder) {
      if (!node || !state) return normal(state);
      if (node.nodeType==='InlineAssembly' || node.nodeType==='TryStatement')
        throw new Unsupported('opaque control or memory');
      if (node.nodeType==='IfStatement') {
        const predicate=this.evaluate(node.condition,f,state);
        const test=scalar(predicate);
        if (state.stopped) return normal(null);
        if (typeof test==='boolean') {
          this.record(f,node.condition,'branch',{value:test});
          return this.statement(test ? node.trueBody : node.falseBody,f,state,placeholder);
        }
        if (!this.consume('branches',f,node,state)) throw new Unsupported('branch bound');
        const arms=[];
        for (const [holds,body] of [[true,node.trueBody],[false,node.falseBody]]) {
          const start=this.trace.length;
          const branch=this.guarded(f,node.condition,state,'branch',predicate,holds);
          const result=this.statement(body,f,branch,placeholder);
          arms.push({result,trace:this.trace.splice(start)});
        }
        const live=arms.filter(a=>a.result.normal || a.result.exits.length);
        if (live.length>1) throw new Unsupported('multiple live branches');
        if (!live.length) return normal(null);
        this.trace.push(...live[0].trace);
        return live[0].result;
      }
      const flow=super.statement(node,f,state,placeholder);
      if (node.nodeType==='VariableDeclarationStatement' && !node.initialValue && flow.normal) {
        for (const d of node.declarations.filter(Boolean)) {
          if (/^uint\d*$/.test(type(d))) flow.normal.env.set(d.id,literal(0));
          if (type(d)==='bool') flow.normal.env.set(d.id,literal(false));
        }
      }
      return flow;
    }
    loop(node,f,initial,placeholder) {
      const state=this.statement(node.initializationExpression,f,initial,placeholder).normal;
      if (!state) return normal(null);
      if (node.nodeType==='DoWhileStatement') throw new Unsupported('post-test loop');
      const test=node.condition && scalar(this.evaluate(node.condition,f,state));
      if (state.stopped) return normal(null);
      if (test!==false) throw new Unsupported('loop not proven empty');
      const calls=[...walk(node.body)].filter(n=>n.nodeType==='FunctionCall').map(n=>({
        site:evidence(this.model,n), declaration:n.expression.referencedDeclaration ?? null,
        type:n.expression.typeDescriptions?.typeIdentifier || null}));
      this.record(f,node,'zero_iterations',{condition:evidence(this.model,node.condition),
        skipped_calls:calls});
      return normal(state);
    }
    assignment(node,f,state,value) {
      // The base IR omits bounds checks on index writes and assembly may change memory.
      for (const n of walk(node.leftHandSide)) {
        if (n.nodeType==='IndexAccess' && !type(n.baseExpression).startsWith('mapping('))
          throw new Unsupported('array index write');
        if (n.nodeType==='MemberAccess' && n.memberName==='length')
          throw new Unsupported('collection size mutation');
      }
      return super.assignment(node,f,state,value);
    }
    evaluate(node,f,state,options={}) {
      if (!node) return null;
      const kind=node.nodeType;
      if (kind==='IndexAccess' && !type(node.baseExpression).startsWith('mapping('))
        throw new Unsupported('array index read');
      if (kind==='Conditional' || kind==='IndexRangeAccess') throw new Unsupported('conditional or slice expression');
      if (kind==='UnaryOperation' && ['delete','++','--'].includes(node.operator) &&
          !['Identifier','IdentifierPath'].includes(node.subExpression.nodeType))
        throw new Unsupported('indirect mutation');
      if (node.function) throw new Unsupported('overloaded operator');
      // Cache already evaluated subexpressions by call frame and node. This avoids
      // evaluating a child twice (and replaying its side effects).
      const seen=(f.extentOperands ||= new Map());
      if (kind==='BinaryOperation' && ['&&','||'].includes(node.operator) &&
          [...walk(node.rightExpression)].some(n=>['FunctionCall','Assignment'].includes(n.nodeType) ||
            ['++','--','delete'].includes(n.operator))) {
        const lhs=scalar(this.evaluate(node.leftExpression,f,state,options));
        if (typeof lhs!=='boolean') throw new Unsupported('conditional evaluation');
        const result=(node.operator==='&&')===lhs ? this.evaluate(node.rightExpression,f,state,options) : literal(lhs);
        seen.set(node.id,result);
        return result;
      }
      let result=super.evaluate(node,f,state,options);
      const child=n=>seen.get(n?.id);
      if (kind==='FunctionCall' && result?.kind==='memory_allocation' &&
          node.expression.nodeType==='NewExpression' && dynamic(node.expression)) {
        const length=scalar(child(node.arguments[0]));
        if (typeof length==='bigint') {
          const source=['allocation',f.id,...evidence(this.model,node)];
          this.extents.set(result,{size:length,source});
          this.record(f,node,'allocation',{length:String(length),source,
            operand:evidence(this.model,node.arguments[0]), size_source:this.lengthOrigins.get(child(node.arguments[0])) || null});
        }
      } else if (result?.kind==='internal_result') {
        const actual=this.outputs.get(result.return_frame);
        if (this.extents.has(actual)) this.extents.set(result,this.extents.get(actual));
        const n=scalar(actual);
        if (n!==undefined) {
          result=literal(n);
          if (this.lengthOrigins.has(actual)) this.lengthOrigins.set(result,this.lengthOrigins.get(actual));
        }
      } else if (kind==='MemberAccess' && node.memberName==='length' && node.referencedDeclaration==null &&
                 this.extents.has(child(node.expression))) {
        const extent=this.extents.get(child(node.expression));
        result=literal(extent.size);
        this.lengthOrigins.set(result,extent.source);
        this.record(f,node,'size',{value:result.text,source:extent.source});
      } else if (kind==='UnaryOperation' && node.operator==='!' && typeof scalar(child(node.subExpression))==='boolean') {
        result=literal(!scalar(child(node.subExpression)));
      } else if (kind==='BinaryOperation' && comparison.has(node.operator)) {
        const a=scalar(child(node.leftExpression)),b=scalar(child(node.rightExpression));
        if (a!==undefined && typeof b===typeof a) result=literal(comparison.get(node.operator)(a,b));
      }
      if (kind==='FunctionCall' && !options.silent && ['require','assert'].includes(node.expression.name) &&
          !this.model.declarations.has(node.expression.referencedDeclaration)) {
        const answer=scalar(child(node.arguments[0]));
        this.record(f,node.arguments[0],'guard',{value:typeof answer==='boolean'?answer:null});
      }
      seen.set(node.id,result);
      return result;
    }
  };
}
module.exports={specialize,dynamic,Unsupported};

'use strict';
const {type}=require('../../Scanner/scanner/rules/218-model.cjs');

function role(v) {
  if (v?.kind==='entry_parameter') return v.parameter_id;
  if (v?.kind==='entry_sender') return 'sender:entry';
  if (v?.kind==='entry_contract') return 'execution:entry';
  if (v?.kind==='state_read') return 'state:'+v.declaration_id;
  return v?.directRole;
}

// Attach evidence to evaluated operands. Unsupported arithmetic and mixed
// returns lose the measurement. No re-evaluation of calls to get their values.
function provenance(Base) {
  return class extends Base {
    choose(values,paths) {
      const result=super.choose(values,paths);
      if (result?.kind==='path_choice' && values.length && values[0]?.measurement &&
          values.every(v=>v.measurement===values[0].measurement)) result.measurement=values[0].measurement;
      return result;
    }
    run(f,state) {
      const out=super.run(f,state);
      (this.outputs ||= new Map()).set(f.id,out.value);
      return out;
    }
    evaluate(node,f,state,options={}) {
      const result=super.evaluate(node,f,state,options);
      if (!node || !result) return result;
      const seen=(f.evaluations ||= new Map());
      const get=n=>seen.get(n?.id);
      if (result.kind==='external_result' && result.external_frame)
        result.measurement=result.external_frame;
      if (node.nodeType==='BinaryOperation' && node.operator==='-' && !node.function &&
          /^uint\d+$/.test(type(node))) {
        const left=get(node.leftExpression),right=get(node.rightExpression);
        if (left?.measurement && (right?.kind==='state_read' || right?.indexedReserve))
          result.measurement=left.measurement;
      }
      if (node.nodeType==='IndexAccess' && result.kind==='index') {
        const base=get(node.baseExpression),key=role(get(node.indexExpression));
        if (base?.kind==='state_read' && key &&
            /^mapping\(address => uint\d+\)$/.test(type(node.baseExpression)))
          result.indexedReserve={slot:base.declaration_id,key};
      }
      if (result.kind==='internal_result' && result.return_frame) {
        const actual=this.outputs?.get(result.return_frame);
        if (actual?.measurement) result.measurement=actual.measurement;
        if (actual?.value_id) result.value_id=actual.value_id;
        if (actual?.external_frame || actual?.quantity_call)
          result.quantity_call=actual.external_frame || actual.quantity_call;
        if (actual?.indexedReserve) result.indexedReserve=actual.indexedReserve;
        if (role(actual)) result.directRole=role(actual);
      }
      if (!result.value_id) {
        this.serial=(this.serial || 0)+1;
        result.value_id=this.serial;
      }
      seen.set(node.id,result);
      return result;
    }
  };
}

function facts(raw,model) {
  const reads=new Set(raw.frames.filter(f=>{
    const decl=model.declarations.get(f.declaration?.id);
    const returns=decl?.returnParameters?.parameters;
    return ['view','pure'].includes(decl?.stateMutability) && returns?.length===1 && /^uint\d+$/.test(type(returns[0]));
  }).map(f=>f.id));
  return raw.effects.map((e,i)=>({
    i, uint_read:e.kind==='external_call' && reads.has(e.frame) || undefined, measure:e.delta?.measurement,
    reserve_args:(e.arguments||[]).flatMap((v,j)=>v.indexedReserve?[{arg:j,...v.indexedReserve}]:[]),
    write_key:e.storage?.segments?.length===1 && role(e.storage.segments[0].key) || undefined,
    value_id:(e.delta || e.amount || e.third_argument)?.value_id,
    qty:(e.delta || e.amount || e.third_argument)?.external_frame || (e.delta || e.amount || e.third_argument)?.quantity_call,
    frame:e.frame
  })).filter(x=>x.uint_read || x.measure || x.reserve_args.length || x.write_key || x.qty || x.value_id);
}
module.exports={provenance,facts};

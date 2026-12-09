'use strict';
const {builtin,sender,evidence,type}=require('./128-authority.cjs');

// A closed, small Solidity fragment for the three ERC20 ledger operations.
// Every successful branch must implement exactly the appropriate debit/credit
// (or owner-keyed approval), with no additional writes or external calls.
function ledgerProof(ctx) {
  const fn=ctx.fn, name=fn.name, params=fn.parameters.parameters;
  const sig=params.map(type).join(',');
  if (!((name==='transfer'||name==='approve') && sig==='address,uint256' ||
        name==='transferFrom' && sig==='address,address,uint256')) return;
  if (fn.returnParameters.parameters.map(type).join()!=='bool' || fn.stateMutability==='payable') return;
  const from=name==='transferFrom'?'p0':'sender';
  const to=name==='transferFrom'?'p1':'p0', amount='p'+(params.length-1);
  const balanceKey=owner=>'balance('+owner+')', allowanceKey=(owner,spender)=>'allowance('+owner+','+spender+')';
  // Bind the ledger to the mapping exposed by its actual read interface.
  function getter(method,shape) {
    const fns=ctx.members.filter(n=>n.name===method && (n.body || n.stateVariable));
    if (fns.length!==1) return;
    const g=fns[0];
    if (g.stateVariable) return g.visibility==='public' && type(g)===shape ? g.id : undefined;
    if (g.modifiers.length || g.body.statements.length!==1) return;
    let e=g.body.statements[0].expression;
    for (const p of [...g.parameters.parameters].reverse()) {
      if (e?.nodeType!=='IndexAccess'||e.indexExpression.referencedDeclaration!==p.id) return;
      e=e.baseExpression;
    }
    const field=ctx.byId.get(e?.referencedDeclaration);
    if (g.body.statements[0].nodeType==='Return' && field?.stateVariable && type(field)===shape) return field.id;
  }
  const balance=getter('balanceOf','mapping(address => uint256)');
  const allowance=getter('allowance','mapping(address => mapping(address => uint256))');
  if ((name!=='approve' && balance===undefined)||(name!=='transfer' && allowance===undefined)) return;
  const unsupported=Symbol('unsupported');
  function stop(){throw unsupported;}
  const sites=new Map();
  function mark(kind,n){const fact={kind,...evidence(ctx,n)};sites.set(JSON.stringify(fact),fact);}
  function value(n,env) {
    if (!n||n.function||n.names?.length) stop();
    if (sender(n)) return 'sender';
    if (n.nodeType==='Identifier' && env.has(n.referencedDeclaration)) return env.get(n.referencedDeclaration);
    if (n.nodeType==='Literal') return n.kind==='string'?'string':String(n.value);
    if (n.nodeType==='IndexAccess') {
      const b=n.baseExpression;
      if (b.nodeType==='Identifier' && b.referencedDeclaration===balance) return balanceKey(value(n.indexExpression,env));
      if (b.nodeType==='IndexAccess' && b.baseExpression.referencedDeclaration===allowance)
        return allowanceKey(value(b.indexExpression,env),value(n.indexExpression,env));
    }
    if (n.nodeType==='FunctionCall') {
      if (n.kind==='typeConversion' && type(n)==='address' && n.arguments.length===1 && n.arguments[0].value==='0') return '0';
      const g=ctx.dispatch(n.expression);
      if (g?.name==='allowance' && allowance!==undefined && n.arguments.length===2 &&
          g===ctx.members.find(m=>m.name==='allowance'&&m.body))
        return allowanceKey(...n.arguments.map(a=>value(a,env)));
      if (!n.arguments.length && g && !g.modifiers.length && ['view','pure'].includes(g.stateMutability)) {
        const list=g.body.statements.filter(s=>!builtin(s.expression,'this'));
        if (list.length===1 && list[0].nodeType==='Return' && sender(list[0].expression)) return 'sender';
      }
    }
    if (n.nodeType==='MemberAccess' && n.memberName==='max' && type(n)==='uint256' &&
        builtin(n.expression.expression,'type') && n.expression.arguments[0]?.typeName?.name==='uint256') return 'MAX';
    if (n.nodeType==='BinaryOperation' && ['-','+','>=','!=','==','>'].includes(n.operator))
      return n.operator+'('+value(n.leftExpression,env)+','+value(n.rightExpression,env)+')';
    stop();
  }
  const credit=balanceKey(to), debit=balanceKey(from);
  const approval=allowanceKey('sender',to), spending=allowanceKey(from,'sender');
  const expected=name==='approve'?['approval']:['debit','credit'];
  function write(e,env,state) {
    const key=value(e.leftHandSide,env), rhs=value(e.rightHandSide,env), op=e.operator;
    let kind;
    const decrease=k=>(op==='-=' && rhs===amount)||(op==='=' && rhs==='-('+k+','+amount+')');
    const increase=k=>(op==='+=' && rhs===amount)||(op==='=' && rhs==='+('+k+','+amount+')');
    if (name==='approve' && op==='=' && key===approval && rhs===amount) kind='approval';
    if (name!=='approve' && key===debit && decrease(key) && state.guards.has('>=('+key+','+amount+')')) kind='debit';
    if (name!=='approve' && key===credit && increase(key)) kind='credit';
    if (name==='transferFrom' && key===spending && decrease(key) && state.guards.has('>=('+key+','+amount+')')) kind='spend';
    if (!kind || state.effects.includes(kind)) stop();
    // A cached balance read made before a debit cannot be used to credit a
    // possibly identical address after that debit.
    if (kind==='credit' && op==='=' && e.rightHandSide.leftExpression?.nodeType!=='IndexAccess') stop();
    state.effects.push(kind);mark(kind,e);
  }
  function block(stmts,env,state,stack) {
    for (const [i,s] of stmts.entries()) {
      const e=s.expression;
      if (['Block','UncheckedBlock'].includes(s.nodeType)) block(s.statements,new Map(env),state,stack);
      else if (s.nodeType==='VariableDeclarationStatement' && s.declarations.length===1 && s.declarations[0])
        env.set(s.declarations[0].id,value(s.initialValue,env));
      else if (s.nodeType==='ExpressionStatement' && e.nodeType==='Assignment') write(e,env,state);
      else if (s.nodeType==='ExpressionStatement' && e.nodeType==='FunctionCall') {
        if (e.names?.length) stop();
        if (builtin(e.expression,'require') || builtin(e.expression,'assert')) {
          if (!e.arguments.slice(1).every(a=>a.nodeType==='Literal')) stop();
          state.guards.add(value(e.arguments[0],env));
        } else {
          const sub=ctx.dispatch(e.expression);
          if (!sub||sub.modifiers.length||stack.includes(sub)||stack.length>10||sub.parameters.parameters.length!==e.arguments.length) stop();
          mark('internal_call',e);
          block(sub.body.statements,new Map(sub.parameters.parameters.map((p,j)=>[p.id,value(e.arguments[j],env)])),
            state,[...stack,sub]);
        }
      } else if (s.nodeType==='IfStatement') {
        // The only split in this fragment is the ERC20 infinite-allowance
        // exception. Check the finite branch before summarizing both paths.
        if (name!=='transferFrom'||s.falseBody||value(s.condition,env)!=='!=('+spending+',MAX)'||state.effects.length) stop();
        const finite={guards:new Set(state.guards),effects:[]};
        block(s.trueBody.statements||[s.trueBody],new Map(env),finite,stack);
        if (finite.effects.join()!=='spend') stop();
        state.effects.push('spend');mark('unlimited_allowance_exception',s.condition);
      } else if (s.nodeType==='EmitStatement') {
        const event=s.eventCall;
        if (ctx.byId.get(event.expression.referencedDeclaration)?.nodeType!=='EventDefinition') stop();
        for (const a of event.arguments) value(a,env);
      } else if (s.nodeType==='Return') {
        if (stack.length!==1 || stack[0]!==fn || i!==stmts.length-1 ||
            stmts!==fn.body.statements || value(e,env)!=='true') stop();
      } else stop();
    }
  }
  if (fn.modifiers.length || fn.body.statements.at(-1)?.nodeType!=='Return') return;
  const state={effects:[],guards:new Set()};
  try {
    block(fn.body.statements,new Map(params.map((p,i)=>[p.id,'p'+i])),state,[fn]);
    const required=name==='transferFrom'?['spend',...expected]:expected;
    if (state.effects.join()!==required.join()) return;
    return {kind:'caller_scoped_ledger',operation:name,entry:evidence(ctx,fn),evidence:[...sites.values()]};
  } catch (error) {if(error!==unsupported) throw error;}
}
// Conservation within one asset's sub-ledger: the whole body moves exactly
// the same units from the caller to a beneficiary, with checked arithmetic.
function scopedTransfer(ctx) {
  const fn=ctx.fn, steps=fn.body.statements;
  if (Number(ctx.version.split('.')[1])<8 || fn.modifiers.length || fn.stateMutability==='payable' ||
      steps.length!==2 || steps.some(s=>s.nodeType!=='ExpressionStatement')) return;
  const [sub,add]=steps.map(s=>s.expression);
  if (sub.nodeType!=='Assignment'||sub.operator!=='-=' || add.nodeType!=='Assignment'||add.operator!=='+=') return;
  const param=n=>n?.nodeType==='Identifier' && fn.parameters.parameters.find(p=>p.id===n.referencedDeclaration);
  const amount=param(sub.rightHandSide);
  if (!amount || !/^uint\d+$/.test(type(amount)) || param(add.rightHandSide)!==amount) return;
  const [debit,credit]=[sub,add].map(e=>e.leftHandSide);
  if (debit.nodeType!=='IndexAccess'||credit.nodeType!=='IndexAccess'||!sender(debit.indexExpression) ||
      type(param(credit.indexExpression))!=='address') return;
  const lhs=debit.baseExpression, rhs=credit.baseExpression;
  if (lhs.nodeType!=='IndexAccess'||rhs.nodeType!=='IndexAccess'||!param(lhs.indexExpression) ||
      param(rhs.indexExpression)!==param(lhs.indexExpression) || lhs.baseExpression.nodeType!=='Identifier' ||
      rhs.baseExpression.nodeType!=='Identifier'||lhs.baseExpression.referencedDeclaration!==rhs.baseExpression.referencedDeclaration) return;
  const mapping=ctx.byId.get(lhs.baseExpression.referencedDeclaration);
  if (!mapping?.stateVariable || mapping.visibility!=='public'||type(debit)!==type(amount)) return;
  return {kind:'caller_scoped_units',entry:evidence(ctx,fn),evidence:[evidence(ctx,mapping),evidence(ctx,sub),evidence(ctx,add)]};
}
module.exports={ledgerProof,scopedTransfer};

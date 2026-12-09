"""Independent final review of anonymous Solidity packets, in a fresh process."""
from copy import deepcopy
from decimal import Decimal
from importlib.util import spec_from_file_location, module_from_spec
import json
from pathlib import Path
import re
import subprocess
import sys

EXP = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = spec_from_file_location(name, file)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


base = load('discovery254', EXP/'254-call-identity-reachability/detector.py')
interp = load('prefix241', EXP/'241-authorization-false-rejection/detector.py')
walk = base.walk


def slot(n):
    return n['src'].split(':')[0]


def scalar_cut(u, r):
    """A committed change needs a writer. Prove its unconditional rollback after the write."""
    host = u.contracts[r['authority_host']]
    functions = [f for f in u.functions(host) if base.runtime(f)]
    sites = [(f, i, s['expression']) for f in functions for i, s in enumerate(f['body']['statements'])
             if s.get('expression', {}).get('nodeType') == 'FunctionCall'
             and u.loc(s['expression']) == r['call']
             and base.symbol(s['expression']['expression']) == r['target'].split('.')[-1]
             and r['operation'] == host['name']+'.'+f['name']]
    if len(sites) != 1:
        return []
    writer, end, call = sites[0]
    # The projection only covers typed Solidity scalar storage. Hidden storage writes,
    # successful assembly exits and polymorphic internal function values are out of scope.
    _, unknown = base.surface(u,host)
    if unknown or writer.get('modifiers') or any(n['nodeType']=='InlineAssembly' and
           re.search(r'\b(?:return|stop|selfdestruct|sstore|delegatecall|callcode)\s*\(',u.text(n))
           for f in functions for n in walk(f['body'])):
        return []
    receiver = u.decl(call['expression'].get('expression',{}))
    if not receiver.get('stateVariable') or call['expression']['nodeType'] != 'MemberAccess':
        return []
    stmts = writer['body']['statements']
    out = []
    for start, stmt in enumerate(stmts[:end]):
        expr = stmt.get('expression',{})
        lhs = expr.get('subExpression') if expr.get('operator')=='++' else expr.get('leftHandSide')
        if not lhs or lhs['nodeType']!='Identifier':
            continue
        field = u.decl(lhs)
        if not field.get('stateVariable') or not re.fullmatch('uint[0-9]+|bool',field['typeDescriptions']['typeString']):
            continue
        writes = [w for f in functions for w in u.writes(f) if w['id']==field['id']]
        if len(writes)!=1 or writes[0]['offset']!=int(slot(expr)):
            continue
        # Only straight-line arithmetic/assignment can intervene, with no early commit.
        if any(s['nodeType']!='ExpressionStatement' or any(n['nodeType'] in
               ('FunctionCall','FunctionCallOptions','InlineAssembly') for n in walk(s))
               for s in stmts[start:end]):
            continue
        out.append(dict(field=field['name'],write=u.loc(expr),callback=u.loc(call),
                        sole_runtime_writer=r['operation'],operator=expr['operator']))
    return out


def mandatory_guard(u, record):
    c = u.contracts[record['target'].split('.')[0]]
    targets = [f for f in u.functions(c) if u.loc(f)==record['entry'] and f.get('modifiers')]
    if len(targets)!=1:
        return False
    wrappers = [u.decl(m['modifierName']) for m in targets[0]['modifiers']]
    family = u.functions(c)
    def exact(f):
        return f.get('body') and not any(f['id'] in g.get('baseFunctions',[]) or
                                         f['id'] in g.get('baseModifiers',[]) for g in family)
    def forced(f, seen):
        if not exact(f) or f['id'] in seen:
            return False
        for s in f['body']['statements']:
            e = s.get('expression',{})
            if s['nodeType']!='ExpressionStatement' or e.get('nodeType')!='FunctionCall':
                return False
            if interp.builtin_require(e):
                cond = e['arguments'][0]
                if u.loc(cond)!=record['checks'] or cond.get('operator')!='==':
                    return False
                parts=[u.term(cond[k]) for k in ('leftExpression','rightExpression')]
                helpers=[u.decl(n['expression']) for n in walk(cond) if n['nodeType']=='FunctionCall']
                return ('sender' in parts and tuple(record['required_field']) in parts and all(
                        exact(g) and not g.get('modifiers') and not any(n['nodeType']=='FunctionCall'
                        for n in walk(g['body'])) for g in helpers))
            target=u.decl(e['expression'])
            return (e['expression']['nodeType']=='Identifier' and target.get('body') and
                    not target.get('modifiers') and forced(target,seen|{f['id']}))
        return False
    def check_only(f, seen):
        if not exact(f) or f['id'] in seen or f.get('modifiers'):
            return False
        for s in f['body']['statements']:
            e=s.get('expression',{})
            if e.get('nodeType')!='FunctionCall':
                return False
            if interp.builtin_require(e):
                # Require arguments may read storage via plain, side-effect-free getters.
                if any(not exact(g) or g.get('modifiers') or any(
                        n['nodeType'] not in ('Block','Return','Identifier','MemberAccess')
                        for n in walk(g['body'])) for arg in e['arguments'] for sub in walk(arg)
                        if sub['nodeType']=='FunctionCall' for g in [u.decl(sub['expression'])]):
                    return False
            elif not check_only(u.decl(e['expression']),seen|{f['id']}):
                return False
        return True
    for mod in wrappers:
        if forced(mod,set()):
            return True
        if not exact(mod):
            break
        stmts=mod['body']['statements']
        if not stmts or stmts[-1]['nodeType']!='PlaceholderStatement' or not all(
                s.get('expression',{}).get('nodeType')=='FunctionCall' and
                check_only(u.decl(s['expression']['expression']),set()) for s in stmts[:-1]):
            break
    return False


class PhasePrefix(interp.Prefix):
    """Concrete prefix from a source-defined phase. No unconstrained external return values."""
    def value(self,key,n):
        typ=n['typeDescriptions']['typeString']
        if key in self.state or typ.startswith('mapping('):
            return super().value(key,n)
        raise interp.Unsupported('unestablished phase storage: '+key)

    def expr(self,n):
        if n.get('operator')=='>=' and self.p.text(n['leftExpression'])=='msg.value':
            # In this fragment msg.value is first used as a lower bound. Choose exact
            # payment and retain it as a fixed transaction value on the verification pass.
            minimum=self.expr(n['rightExpression'])
            self.minimum_value=max(getattr(self,'minimum_value',0),minimum)
        if n['nodeType']=='Literal' and n.get('subdenomination')=='ether':
            return int(Decimal(n['value'])*10**18)
        if n['nodeType']=='FunctionCall':
            typ=n['expression'].get('typeDescriptions',{}).get('typeIdentifier','')
            if typ.startswith('t_function_abiencodepacked_') and len(n['arguments'])==1:
                arg=n['arguments'][0]
                if arg['typeDescriptions']['typeString']=='address':
                    return self.expr(arg).to_bytes(20,'big')
            if typ.startswith('t_function_keccak256_') and len(n['arguments'])==1:
                data=self.expr(n['arguments'][0])
                sha3=EXP/'16-gt-evidence-sufficiency-audit/environment/solcjs/node_modules/js-sha3'
                value=subprocess.check_output(['node','-e',
                    "console.log(require(process.argv[1]).keccak256(Buffer.from(process.argv[2],'hex')))",
                    str(sha3),data.hex()],text=True)
                return bytes.fromhex(value.strip())
        return super().expr(n)

    def invoke(self,fid,args):
        fn=self.p.functions[fid]
        if not any(m.get('arguments') for m in fn.get('modifiers',[])):
            return super().invoke(fid,args)
        # Interpret ordinary one-placeholder wrappers in nesting order and evaluate their
        # actual arguments in the function's frame. Formal ids have compiler-wide identity.
        if self.depth>=24:
            raise interp.Unsupported('call depth')
        outer=self.env
        self.depth+=1
        self.trace.append(self.p.label(fid))
        self.env={d['id']:v for d,v in zip(fn['parameters']['parameters'],args,strict=True)}
        try:
            tails=[]
            for m in fn['modifiers']:
                mod=self.p.functions[m['modifierName']['referencedDeclaration']]
                values=[self.expr(a) for a in (m.get('arguments') or [])]
                self.env.update({d['id']:v for d,v in zip(mod['parameters']['parameters'],values,strict=True)})
                ss=mod['body']['statements']
                split=[i for i,s in enumerate(ss) if s['nodeType']=='PlaceholderStatement']
                if len(split)!=1 or sum(n['nodeType']=='PlaceholderStatement' for n in walk(mod['body']))!=1:
                    raise interp.Unsupported('nonlinear modifier')
                self.trace.append(self.p.label(mod['id']))
                for s in ss[:split[0]]:
                    self.statement(s)
                tails.append(ss[split[0]+1:])
            value=None
            try:
                self.statement(fn['body'])
            except interp.Returned as ret:
                value=ret.args[0]
            for tail in reversed(tails):
                for s in tail:
                    self.statement(s)
            if fn['returnParameters']['parameters'] and value is None:
                raise interp.Unsupported('implicit modifier-wrapped return')
            return value
        finally:
            self.env=outer
            self.depth-=1


def thresholds(p,writer,entries):
    for call in walk(p.functions[writer]['body']):
        if call['nodeType']!='FunctionCall' or not interp.builtin_require(call):
            continue
        cond=call['arguments'][0]
        if cond.get('operator')!='>=':
            continue
        idx,limit=cond['leftExpression'],cond['rightExpression']
        if idx['nodeType']!='IndexAccess' or idx['baseExpression']['nodeType']!='Identifier':
            continue
        key=idx['indexExpression']
        cap=p.nodes.get(limit.get('referencedDeclaration'),{}).get('value',{})
        if key['nodeType']!='Identifier' or cap.get('kind')!='number' or not cap['value'].isdigit():
            continue
        field=idx['baseExpression']['referencedDeclaration']
        if not all(p.nodes.get(i,{}).get('stateVariable') for i in
                   [field,key['referencedDeclaration'],limit['referencedDeclaration']]):
            continue
        for fid in sorted({j for e in entries for j in p.reachable(e)}):
            # A normal producer checks the same threshold and calls the gated transition
            # there. On the below-threshold fallthrough it increments the very same cell.
            body=p.functions[fid]['body']['statements']
            for i,branch in enumerate(body):
                test=branch.get('condition',{})
                if (branch['nodeType']!='IfStatement' or branch.get('falseBody') or
                    test.get('operator')!='>=' or
                    test['rightExpression'].get('referencedDeclaration')!=limit['referencedDeclaration']):
                    continue
                def same_cell(n):
                    return (n.get('nodeType')=='IndexAccess' and
                            n['baseExpression'].get('referencedDeclaration')==field and
                            n['indexExpression'].get('referencedDeclaration')==key['referencedDeclaration'])
                arm=branch['trueBody']
                calls=arm.get('statements',[arm])
                if not (same_cell(test['leftExpression']) and len(calls)==1 and
                        calls[0].get('expression',{}).get('expression',{}).get('referencedDeclaration')==writer):
                    continue
                for step in body[i+1:]:
                    e=step.get('expression',{})
                    if e.get('operator')=='++' and same_cell(e['subExpression']):
                        yield idx,int(cap['value']),p.line(e)
                        break


def phase_trials(source,packet,r):
    p=interp.Program(source,{'instances':packet['instances'],'bindings':packet['edges']})
    caller=r['sender']
    fid,site,dest,_,_=next(edge for edge in p.external if edge[3:]==(caller,r['receiver'])
                            and p.label(edge[0])==r['operation'] and p.line(edge[1])==r['call'][1])
    guard,cond,polarity=next(c for f in p.reachable(dest) for c in p.checks[f] if p.line(c[0])==r['checks'][1])
    entries=[i for i in p.functions if p.public(i) and fid in p.reachable(i) and
             p.owner[i]==p.owner[fid]]
    families={instance:{p.nodes[i]['name'] for i in p.types[kind]['linearizedBaseContracts']}
              for instance,kind in packet['instances'].items() if kind in p.types}
    family=families[caller]
    out=[]
    for idx,limit,increment in thresholds(p,fid,entries):
        for entry in entries:
            run=PhasePrefix(p,guard['id'],0,1,2**159)
            run.instance=caller
            # Concrete public, post-construction clock sample and elementary constructor
            # initializers. Seed only state referenced by a successfully interpreted prefix.
            for instance,bases in families.items():
                run.instance=instance
                for fn_id,fn in p.functions.items():
                    if fn.get('kind')!='constructor' or p.owner[fn_id] not in bases:
                        continue
                    for s in fn['body']['statements']:
                        expr=s.get('expression',{})
                        lhs=expr.get('leftHandSide',{})
                        if expr.get('operator')=='=' and lhs.get('nodeType')=='Identifier':
                            rhs=expr['rightHandSide']
                            if all(n['nodeType'] in ('BinaryOperation','Literal','Identifier','MemberAccess')
                                   for n in walk(rhs)):
                                try:
                                    run.expr(expr)
                                except interp.Unsupported:
                                    pass
            run.instance=caller
            # Try a later block using time constants found in this contract's constructors.
            durations=[run.expr(n) for fn in p.functions.values() if fn.get('kind')=='constructor'
                       and p.owner[fn['id']] in family for n in walk(fn['body'])
                       if n.get('subdenomination') in ('hours','days','minutes','weeks','seconds')]
            run.now+=1+max(durations,default=0)
            key=f'{run.expr(idx["baseExpression"])}[{run.expr(idx["indexExpression"])}]'
            run.state[key]=limit
            receipt=dict(entry=p.label(entry),phase={key:limit},counter_increment_line=increment,
                         timestamp=run.now)
            try:
                args=[]
                for d in p.functions[entry]['parameters']['parameters']:
                    typ=d['typeDescriptions']['typeString']
                    if typ.startswith('bytes32[]'):
                        args.append([])
                    elif typ.startswith('uint') or typ=='address':
                        args.append(1)
                    elif typ.startswith('string'):
                        args.append('')
                    else:
                        raise interp.Unsupported('argument '+typ)
                initial=deepcopy(run.state)
                try:
                    run.invoke(entry,args)
                except interp.AtGuard:
                    payment=getattr(run,'minimum_value',0)
                    run=PhasePrefix(p,guard['id'],0,run.now,2**159)
                    run.instance,run.state,run.balance=caller,initial,payment
                    run.invoke(entry,args)
                receipt['outcome']='path not taken'
            except interp.AtGuard:
                run.env=run.at
                run.instance,run.subject=run.at_frame
                passed=bool(run.expr(cond))==polarity
                receipt.update(outcome='identity rejected' if not passed and
                               run.at_frame==(r['receiver'],caller) and p.label(fid) in run.trace and
                               p.label(dest) in run.trace else 'unconfirmed guard',trace=run.trace,
                               msg_value=run.balance)
            except (interp.Rejected,interp.Unsupported) as exc:
                receipt['outcome']=str(exc) or 'earlier rejection'
            out.append(receipt)
    return out


def forward_evidence(units,r):
    u=units[r['entry'][0]]
    fn=next(f for f in u.functions(u.contracts[r['target'].split('.')[0]]) if u.loc(f)==r['entry'])
    receipts=[]
    for s in fn['body']['statements']:
        e=s.get('expression',{})
        if e.get('nodeType')!='FunctionCall' or e['expression']['nodeType']!='Identifier':
            continue
        callee=u.decl(e['expression'])
        for a,param in zip(e['arguments'],callee.get('parameters',{}).get('parameters',[])):
            for n in walk(callee.get('body')):
                if n.get('operator')!='=' or n['rightHandSide'].get('referencedDeclaration')!=param['id']:
                    continue
                lhs=u.decl(n['leftHandSide'])
                if not lhs.get('stateVariable'):
                    continue
                fields=[u.text(x['leftHandSide']) for x in walk(fn['body']) if x.get('nodeType')=='Assignment'
                        and x['leftHandSide'].get('expression',{}).get('referencedDeclaration')==a.get('referencedDeclaration')
                        and a.get('referencedDeclaration') and int(slot(x))<int(slot(s))]
                if fields:
                    receipts.append(dict(fields=fields,copy=u.text(n),where=u.loc(n),call=u.loc(s)))
    missing=[]
    provided={c for unit in units for c in unit.contracts}
    for unit in units:
        host=unit.contracts.get(r['authority_host'])
        if not host or unit.mode!='syntax':
            continue
        imports={Path(n['file']).stem for n in unit.tree['nodes'] if n['nodeType']=='ImportDirective'}
        for f in unit.functions(host):
            if f.get('visibility') not in ('public','external') or f.get('kind')!='function' or f.get('stateMutability') in ('pure','view'):
                continue
            for n in walk(f['body']):
                if n['nodeType']=='FunctionCall':
                    target=n['expression'].get('expression',{}).get('name')
                    if target in imports-provided:
                        missing.append(dict(entry=f['name'],call=unit.text(n),where=unit.loc(n)))
    blockers=[]
    guard_completion=None
    if not r['binding']:
        # With no fixed role, an account-valued completion satisfies this equality.
        # This is a guard countermodel, not evidence about actual deployed ownership.
        query='(declare-const role (_ BitVec 160)) (declare-const caller (_ BitVec 160)) '
        query+='(assert (distinct caller (_ bv0 160))) (assert (= role caller)) (check-sat)'
        answer=subprocess.check_output(['z3','-in'],input=query,text=True).strip()
        guard_completion=dict(query=query,result=answer,field=r['required_field'])
        blockers.append('same-case authority identity unknown')
    if missing:
        blockers.append('runtime holder helper implementation absent')
    return dict(authority_source=r['binding'][0] if r['binding'] else 'unbound',
                account_guard_completion=guard_completion, observed_writeback=receipts,
                unresolved_runtime_calls=missing, decisive_input_gaps=blockers)


def analyze(packet):
    raw=base.detect(packet)
    units=[base.Unit(s,i) for i,s in enumerate(packet['units'])]
    for r in raw['records']:
        r['baseline']={k:r.pop(k) for k in ('reason','obligations','verdict',
                        'unique_transition_proved','prefix_witnessed','prefix_trials') if k in r}
        r['verdict']=r['baseline']['verdict']
        if r['mechanism']=='missing_forward':
            r['review']=forward_evidence(units,r)
            r['reason']=r['review']['decisive_input_gaps'] or r['baseline'].get('obligations',[])
            continue
        unit=units[r['call'][0]]
        cut=scalar_cut(unit,r)
        forced=mandatory_guard(units[r['entry'][0]],r)
        trials=phase_trials(packet['units'][unit.index],packet,r) if cut and forced else []
        r['review']=dict(rollback_cut=cut,guard_mandatory=forced,phase_trials=trials,
                         witness_scope='source-defined threshold prestate; deployment history unverified')
        if (cut and forced and r['solver']['frame_and_guard']=='unsat' and
                any(t['outcome']=='identity rejected' for t in trials)):
            r['verdict']='direct'
        r['reason']=('sole scalar write rolls back at a mandatory incompatible callback; public phase witness'
                     if r['verdict']=='direct' and trials else r['baseline'].get('reason'))
    return raw


if __name__=='__main__':
    print(json.dumps(analyze(json.load(sys.stdin))))

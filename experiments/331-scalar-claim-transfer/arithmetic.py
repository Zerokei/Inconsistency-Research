"""Check unsigned balance direction during extraction, independently of authorisation."""
import re
import subprocess


def bind_return(summary,model,frame_id):
    frame=model.frames[frame_id]
    def bind(node):
        op,*xs=node
        if op=='literal':
            return node
        if op=='state':
            return ['value','R'+str(xs[0])]
        if op=='argument':
            value=model.val(frame['args'][xs[0]])
            return ['value',value] if value!='missing' else None
        if op=='read':
            calls=[e for e in model.own if e['k']=='external_call' and model.frames[e['f']]['p']==frame_id
                   and e['at'][0]==frame['def'][0] and e['at'][3:]==xs and
                   f"return:frame:{e['f']}" in model.values[frame['out']].get('o',[])]
            return ['value',model.val(calls[0]['return_value'])] if len(calls)==1 else None
        args=[bind(x) for x in xs]
        return [op,*args] if all(x is not None for x in args) else None
    return bind(summary)


def certificate(x,expr):
    # The value shared by the two assignments stays symbolic; its magnitude
    # is immaterial. Test directional semantics only on completed uint updates.
    names={}
    def symbol(term):
        if re.fullmatch(r'[0-9]+',term):
            return str(int(term))
        return names.setdefault(term,'v'+str(len(names)))
    def encode(node):
        op,*xs=node
        if op=='value':
            return symbol(xs[0])
        if op=='literal':
            assert re.fullmatch(r'[0-9]+',xs[0])
            return xs[0]
        if op not in ('+','-','ite','==','!=','<','<=','>','>='):
            raise ValueError(op)
        smt={'==':'=','!=':'distinct'}.get(op,op)
        return '('+smt+' '+' '.join(encode(child) for child in xs)+')'
    def bounded(node):
        op,*xs=node
        if op in ('value','literal'):
            return 'true'
        if op=='ite':
            c,a,b=xs
            return f'(and {bounded(c)} (ite {encode(c)} {bounded(a)} {bounded(b)}))'
        conditions=[bounded(child) for child in xs]
        if op in ('+','-'):
            val=encode(node)
            conditions.extend([f'(<= 0 {val})',f'(<= {val} {2**256-1})'])
        return '(and '+' '.join(conditions)+')'
    source=symbol('R'+str(x.origin.slot))
    dest=symbol('R'+str(x.recipient.slot))
    qty=symbol(x.quantity)
    roles=[symbol(u.role) for u in (x.origin,x.recipient)]
    residual=encode(expr)
    bounds=bounded(expr)
    text=['(set-logic QF_LIA)']
    for label in names.values():
        text.extend((f'(declare-const {label} Int)',f'(assert (and (<= 0 {label}) (<= {label} {2**256-1})))'))
    text.extend((f'(assert (distinct {roles[0]} {roles[1]}))',f'(assert {bounds})',
                 f'(define-fun srcAfter () Int (- (+ {source} {residual}) {qty}))',
                 f'(define-fun dstAfter () Int (+ {dest} {qty}))',f'(assert (>= {source} {qty}))',
                 f'(assert (> {qty} 0))',f'(assert (<= (+ {source} {residual}) {2**256-1}))',
                 f'(assert (<= dstAfter {2**256-1}))','(push)',f'(assert (> {qty} {residual}))','(check-sat)','(push)',f'(assert (= {residual} 0))',
                 '(check-sat)','(pop)','(push)',f'(assert (or (>= srcAfter {source}) (<= dstAfter {dest})))',
                 '(check-sat)','(pop)','(pop)','(push)',f'(assert (>= {residual} {qty}))','(check-sat)','(pop)'))
    script='\n'.join(text)+'\n'
    results=subprocess.run(['z3','-in'],input=script,text=True,capture_output=True,check=True,timeout=15).stdout.splitlines()
    if len(results)!=4 or not all(r in ('sat','unsat') for r in results):
        raise ValueError(results)
    return dict(expression=expr,script=script,answers=results)

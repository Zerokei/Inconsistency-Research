"""Lower an inferred change of account control to the existing anonymous rule."""
from scanner.authorization.graph import Graph
from .influence import derived
from scanner.authorization.terms import both,path
from .scalar_claim import amount,fixed_casts


def graph_for(m,movement,receipts):
    x=movement
    scope=[x.origin.asset,'R'+str(x.origin.slot),'R'+str(x.recipient.slot)]
    g=Graph(m,x.debit,scope,x.origin.role)
    derived(g,x.debit,'trigger transfer from existing claim',
            [dict(role='U',origin='entry invocation',quantity=x.quantity)], [x.debit['at'],x.credit['at']])
    # On this slice the decrease is real, has enough existing funds, and goes
    # to an independently spendable claim. This is a sufficient source state.
    constraints=[m.guards_for(x.credit),('distinct',x.origin.role,x.recipient.role),
                 ('>=',x.surplus,'0'),('>',x.quantity,x.surplus),
                 ('>=',scope[1],x.quantity),*fixed_casts(m)]
    g.path.extend(g.predicate(f) for f in constraints)
    g.held('chooser',x.origin.role,'control of source claim')
    g.flow(x.origin.role, x.recipient.role, g.object_node('resource',x.origin.asset), g.operation, 'claim')
    for role in x.authorities:
        g.designated('chooser',role,'explicit authority at movement')
    for payment,basis in receipts:
        g.principal_funding([payment],basis,
                both(path(payment['c']),('>',m.val(amount(payment)),'0')))
    return g

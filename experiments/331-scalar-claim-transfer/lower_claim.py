"""Lower an inferred change of account control to the existing anonymous rule."""
from scanner.authorization.graph import Graph
from scanner.authorization.terms import both,path
from claims import amount,fixed_casts


def graph_for(m,movement,receipts):
    x=movement
    scope=[x.origin.asset,'R'+str(x.origin.slot),'R'+str(x.recipient.slot)]
    g=Graph(m,x.debit,scope,x.origin.role)
    # On this slice the decrease is real, has enough existing funds, and goes
    # to an independently spendable claim. This is a sufficient source state.
    constraints=[m.guards_for(x.credit),('distinct',x.origin.role,x.recipient.role),
                 ('>=',x.surplus,'0'),('>',x.quantity,x.surplus),
                 ('>=',scope[1],x.quantity),*fixed_casts(m)]
    g.path.extend(g.predicate(f) for f in constraints)
    g.basis('chooser',x.origin.role,'control of source claim')
    for role in x.authorities:
        g.basis('chooser',role,'explicit authority at movement')
    for payment,basis in receipts:
        g.basis('chooser','U',basis,
                both(path(payment['c']),('>',m.val(amount(payment)),'0')))
    return g

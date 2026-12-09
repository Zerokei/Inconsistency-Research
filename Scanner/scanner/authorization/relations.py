"""Closed vocabulary of the anonymous authorization graph. Nodes use local term references."""

SCHEMA = 'authorization-operation/v1'
ENDPOINTS = {
    'FLOW': ('A', 'A'), 'HOLDS': ('A', 'O'), 'ISSUES': ('A', 'O'),
    'PARTY': ('O', 'A'), 'BIND': ('O', 'O'),
    'DECIDES': ('A', 'O'), 'ALLOWS': ('A', 'O'),
}
PARTIES = {'source', 'recipient', 'operator', 'target', 'verifier'}
LINKS = {'scope', 'part', 'consideration'}
SLOTS = PARTIES | {'trigger', 'resource', 'instruction'}
OBJECTS = {'operation', 'resource', 'grant', 'instruction'}
FIELDS = {
    'FLOW': {'when','resource','operation','unit'}, 'HOLDS': {'when','state'}, 'ISSUES': {'when'},
    'PARTY': {'when','role'}, 'BIND': {'when','relation'},
    'DECIDES': {'slot','field','scope','resource','value'},
    'ALLOWS': {'slot','field','scope','resource','axis','bound','support'},
}

# Source descriptions are translated once, before the anonymous solver boundary.
CHOICES = {
    'instruction': 'instruction', 'registered instruction': 'instruction',
    'dispatch target': 'target', 'executed market': 'target', 'registered market': 'target',
    'registered policy selection': 'verifier', 'attesting instance': 'verifier',
    'spender': 'operator', 'allowance update': 'operator',
    'debit': 'source', 'redeemable debit': 'source', 'relayed account debit': 'source',
    'exercise condition': 'source', 'unsettled account entitlement': 'source',
    'scalar claim transfer': 'source', 'payment source': 'source',
    'destination': 'recipient', 'ledger destination': 'recipient', 'ledger credit': 'recipient',
    'issuance': 'recipient', 'registered record delivery': 'recipient',
    'custody asset choice': 'resource', 'reserve payout asset': 'resource',
    'control plane write': 'resource',
}


class Relations:
    def __init__(self):
        self.nodes = []
        self.edges = []
        self.node_ids = {}

    def node(self, kind, keys):
        key = (kind, *keys)
        if key not in self.node_ids:
            self.node_ids[key] = len(self.nodes)
            self.nodes.append(dict(type='A' if kind == 'address' else 'O', kind=kind, keys=list(keys)))
        return self.node_ids[key]

    def edge(self, kind, src, dst, **attrs):
        if (self.nodes[src]['type'], self.nodes[dst]['type']) != ENDPOINTS[kind]:
            raise ValueError(f'Invalid endpoints for {kind}')
        edge = dict(kind=kind, src=src, dst=dst, **attrs)
        if edge not in self.edges:
            self.edges.append(edge)
        return self.edges.index(edge)


def check_graph(graph, value, boolean):
    nodes, edges = graph['nodes'], graph['edges']

    def at(rows, index):
        if type(index) is not int or not 0 <= index < len(rows):
            raise ValueError('Invalid graph reference')
        return rows[index]

    def node(index, expected=None):
        n = at(nodes, index)
        if expected and n['kind'] != expected:
            raise ValueError('Wrong object kind')
        return n

    for n in nodes:
        if set(n)!={'type','kind','keys'}:
            raise ValueError('Unexpected node attributes')
        if n['type']=='A' and n['kind']=='address' and len(n['keys'])==1:
            pass
        elif n['type']!='O' or n['kind'] not in OBJECTS or not n['keys']:
            raise ValueError('Invalid typed node')
        for key in n['keys']:
            value(key)
    for i, e in enumerate(edges):
        kind = e['kind']
        if kind not in FIELDS or set(e) != FIELDS[kind] | {'kind','src','dst'}:
            raise ValueError('Unexpected relation or attributes')
        if ENDPOINTS.get(kind) != (node(e['src'])['type'], node(e['dst'])['type']):
            raise ValueError('Invalid relation or endpoint types')
        if kind in ('DECIDES', 'ALLOWS'):
            node(e['dst'], 'operation')
            node(e['resource'], 'resource')
            if e['slot'] not in SLOTS or e['field'] not in SLOTS:
                raise ValueError('Invalid protected slot')
            for key in e['scope']:
                value(key)
            if kind=='DECIDES':
                value(e['value'])
            else:
                value(e['bound'])
                if e['axis'] not in ('chooser','object') or not e['support']:
                    raise ValueError('Unsubstantiated authorization')
                for ref in e['support']:
                    if at(edges,ref)['kind'] in ('DECIDES','ALLOWS') or ref>=i:
                        raise ValueError('Authorization must cite preceding facts')
            continue
        for f in e['when']:
            boolean(f)
        if kind=='PARTY' and e['role'] not in PARTIES:
            raise ValueError('Unknown party role')
        if kind=='BIND' and e['relation'] not in LINKS:
            raise ValueError('Unknown binding')
        if kind=='BIND' and e['relation']=='consideration':
            node(e['src'],'operation')
            node(e['dst'],'operation')
        if kind=='HOLDS':
            node(e['dst'],'resource')
        if kind=='HOLDS' and e['state'] not in ('before','after'):
            raise ValueError('Unknown holding state')
        if kind=='ISSUES' and node(e['dst'])['kind'] not in ('grant','instruction'):
            raise ValueError('An issuer must identify a grant or signed instruction')
        if kind=='FLOW':
            node(e['resource'],'resource')
            node(e['operation'],'operation')
            if e['unit'] not in ('asset','claim'):
                raise ValueError('Unknown flow unit')


def authorized_bounds(nodes, facts, basis):
    """Join *only* the cited proof. Return terms allowed to fill the constrained axis."""
    op, resource = basis['dst'], basis['resource']
    scopes = {(f['src'],f['dst']) for f in facts if f['kind']=='BIND' and f['relation']=='scope'}
    payments = {f['src'] for f in facts if f['kind']=='BIND' and f['relation']=='consideration' and f['dst']==op}
    parts = {f['dst'] for f in facts if f['kind']=='BIND' and f['relation']=='part' and f['src']==op}
    affected = {resource}
    grants = {g for g,r in scopes if r in affected and nodes[g]['kind']=='grant'}
    role = 'operator' if basis['axis']=='chooser' else basis['field']
    instructions = {g for g in (f['src'] for f in facts if f['kind']=='PARTY') if nodes[g]['kind']=='instruction'}
    def address(node):
        return nodes[node]['keys'][0]

    if instructions:
        # The same signed object and resource must be cited. Address aliases
        # may be equal on only some paths, so hand each join to the solver.
        for g in instructions:
            if (g,resource) not in scopes:
                continue
            issuers = [address(f['src']) for f in facts if f['kind']=='ISSUES' and f['dst']==g]
            sources = [address(f['dst']) for f in facts if f['kind']=='PARTY' and f['src']==g and f['role']=='source']
            holders = [address(f['src']) for f in facts if f['kind']=='HOLDS' and f['state']=='before' and f['dst']==resource]
            for f in facts:
                if f['kind']=='PARTY' and f['src']==g and f['role']==role:
                    for issuer in issuers:
                        for source in sources:
                            for holder in holders:
                                yield address(f['dst']), ((issuer,source),(issuer,holder))
        return
    member_of = {(f['src'],f['dst']) for f in facts if f['kind']=='BIND' and f['relation']=='part'}
    for f in facts:
        if f['kind']=='HOLDS' and f['state']=='before' and (
                f['dst'] in affected or (f['dst'],resource) in scopes or any((p,f['dst']) in scopes for p in payments)):
            yield address(f['src']), ()
        if f['kind']=='PARTY' and f['src'] in grants and f['role']==role:
            yield address(f['dst']), ()
        if f['kind']=='FLOW' and basis['axis']=='chooser':
            payment = f['operation'] in payments and (f['operation'],f['resource']) in scopes
            claim = (f['unit']=='claim' and f['operation'] in parts | {op}
                     and (f['resource']==resource or (resource,f['resource']) in member_of))
            for party in facts:
                if party['kind']!='PARTY' or party['src']!=f['operation']:
                    continue
                if payment and party['role']=='recipient':
                    yield address(f['src']), ((address(party['dst']),address(f['dst'])),)
                if claim and party['role']=='source':
                    yield address(f['src']), ((address(party['dst']),address(f['src'])),)
    if basis['axis']=='object' and basis['field']=='resource':
        for g,r in scopes:
            if g in grants and r!=resource and nodes[r]['kind']=='resource' and len(nodes[r]['keys'])==1:
                yield nodes[r]['keys'][0], ()

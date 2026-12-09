"""Combine independent source observations on the same successful path before solving."""
from .relations import Relations, SCHEMA
from .rule import classify


class Terms:
    def __init__(self):
        self.rows = []
        self.ids = {}
        self.functions = {}

    def import_from(self, graph):
        names = {v:k for k,v in graph.ids.items()}
        symbols = {v:k for k,v in graph.symbols.items()}
        remap = []
        for i,(op,*args) in enumerate(graph.terms):
            if op in ('atom','constant'):
                key = names[i]
                if key[0] != 'v':  # a transported callee term belongs to that particular call
                    key = (graph.effect.get('f'),graph.effect.get('i'),key)
                row = [op]
            elif op=='integer':
                key = (op,*args)
                row = [op,*args]
            else:
                head = [op]
                if op=='uf':
                    sym,*args = args
                    head.append(self.functions.setdefault(symbols[sym],len(self.functions)))
                row = [*head, *(remap[x] for x in args)]
                key = tuple(row)
            if key not in self.ids:
                self.ids[key] = len(self.rows)
                self.rows.append(row)
            remap.append(self.ids[key])
        return remap


class PathGraphs:
    def __init__(self):
        self.arenas = {}
        self.paths = {}
        self.sources = {}

    def add(self, source, kind=None):
        exported = source.export(kind)
        arena = self.arenas.setdefault(source.model, Terms())
        terms = arena.import_from(source)
        conditions = tuple(sorted({terms[k] for k in exported['path']}))
        key = (source.model,conditions)
        if key not in self.paths:
            self.paths[key] = Relations(), len(self.paths)
        graph, path_id = self.paths[key]
        nodes = [graph.node(n['kind'],[terms[t] for t in n['keys']]) for n in exported['nodes']]
        remap = []
        decision = None
        bases = iter(zip(source.provenance,source.basis_sites,strict=True))
        sites = self.sources.setdefault(path_id, {})
        for local, edge in enumerate(exported['edges']):
            tag = edge['kind']
            attrs = {}
            for name, val in edge.items():
                if name in ('kind','src','dst'):
                    continue
                if name in ('scope','when'):
                    val = [terms[t] for t in val]
                elif name in ('bound','value'):
                    val = terms[val]
                elif name in ('resource','operation'):
                    val = nodes[val]
                elif name=='support':
                    val = [remap[i] for i in val]
                attrs[name] = val
            ref = graph.edge(tag,nodes[edge['src']],nodes[edge['dst']],**attrs)
            label = {}
            evidence = set(source.fact_sites.get(local, ()))
            for term in edge.get('when', ()):
                evidence.update(source.guard_sites.get(term, ()))
            if tag=='ALLOWS':
                name, locations = next(bases)
                label = {'basis':name}
                evidence.update(locations)
            origins = sites.setdefault(ref,[])
            records = [dict(site=list(s),role='evidence',**label) for s in sorted(evidence)]
            if source.effect.get('at'):
                records.append(dict(site=source.effect['at'],role='effect',frame=source.effect['f'],
                                    effect=source.effect['i'],**label))
            for item in records:
                if item not in origins:
                    origins.append(item)
            remap.append(ref)
            if tag=='DECIDES':
                decision = ref
        return path_id, decision, terms

    def solve(self):
        result = []
        for (model,conditions),(graph,path_id) in self.paths.items():
            data = dict(schema=SCHEMA,terms=self.arenas[model].rows,path=list(conditions),
                        nodes=graph.nodes,edges=graph.edges)
            answer = classify(data)
            decisions = [i for i,e in enumerate(graph.edges) if e['kind']=='DECIDES']
            result.append(dict(graph=data,sources=self.sources[path_id],feasible=answer['feasible'],decisions=decisions,risk=answer['risk']))
        return result

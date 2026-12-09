"""Recover the participant and consideration of one settled persistent record."""
from collections import defaultdict
from .influence import derived
from functools import lru_cache

from .graph import Graph
from .terms import path


class Records:
    def __init__(self, model):
        self.m = model
        self.obs = model.references
        self.nodes = self.obs['terms']
        self.shape = lru_cache(None)(self.shape)

    def shape(self, ref):
        """Alpha-normalized declaration path. Uncertain values never serve as record identities."""
        if not ref:
            return None
        tag,*args = self.nodes[ref]
        if tag=='choice':
            shapes={self.shape(v) for v,_ in args[0]}
            return shapes.pop() if len(shapes)==1 else None
        if tag=='arg':
            return ('argument',self.m.inputs[args[0]][0])
        if tag=='unknownIndex':
            return ('unknown index', *args)
        if tag in ('caller','calldataAddress','storageAt','state','num','self','localField'):
            return (tag,*args)
        if tag in ('index','field'):
            base=self.shape(args[0])
            key=self.shape(args[1]) if tag=='index' else args[1]
            if base is not None and key is not None:
                return tag,base,key
        return None

    def snippet(self, loc):
        file,_,_,lo,hi=loc
        return self.m.source[file][lo:hi].decode()[:220]

    def fields(self):
        for w in self.obs['stores']:
            target=self.shape(w['ref'])
            if target and target[0]=='field' and w['op']=='=':
                yield target[1],target[2],self.shape(w['value']),w

    def transfers(self):
        for e in self.m.pulls:
            info=self.obs['effects'].get(str(e['i']))
            if info and self.shape(info['from'])==('self',):
                yield e,*(self.shape(info[k]) for k in ('to','quantity','asset'))

    def instructions(self,e):
        f=e['f']
        while f:
            frame=self.m.frames[f]
            if frame['line']:
                yield frame['line']
            f=frame['p']


def normalize(record):
    """Identify a subset where a successful array subscript denotes the only element."""
    if not record or record[0]!='index':
        return None
    _,container,item=record
    if item[0]!='index' or item[1][0]!='argument' or item[2][0] not in ('num','unknown index'):
        return None
    if item[2][0]=='num' and int(item[2][1])!=0:
        return None
    return container,item[1]


def booking(views):
    writes=defaultdict(list)
    for v in views:
        entries=list(v.fields())
        for rec,role,person,stored in entries:
            key=normalize(rec)
            if not key or not person or person[0] not in ('argument','caller','calldataAddress'):
                continue
            for other,qty,value,amount in entries:
                if other!=rec or role==qty or not value or value[0]!='index' or value[1][0]!='argument':
                    continue
                if amount['f']==stored['f'] and amount['c']==stored['c']:
                    writes[key,role,qty].append((v,stored,amount))
    for v in views:
        for e,to,amount,_ in v.transfers():
            if not to or not amount or to[0]!='field' or amount[0]!='field' or to[1]!=amount[1]:
                continue
            key=normalize(to[1])
            for writer,stored,credit in writes.get((key,to[2],amount[2]),[]):
                yield key,to[2],amount[2],writer,stored,credit,v,e


def delivery_context(view,payment):
    # The original source at the enclosing call and its immediately attached
    # branch comment can name the intended participant even through a transfer wrapper.
    for loc in view.instructions(payment):
        file,_,_,lo,_=loc
        lines=view.m.source[file][:lo].decode().splitlines()
        for pos in range(len(lines)-2,max(-1,len(lines)-10),-1):
            if lines[pos].strip().startswith('//'):
                return (lines[pos].strip()+'\n'+view.snippet(loc))[:400]
            if 'function ' in lines[pos] or lines[pos].strip()=='}':
                break
    return view.snippet(payment['at'])


def descendants(node):
    if not isinstance(node,tuple):
        return
    yield node
    for child in node[1:]:
        yield from descendants(child)


def identity_guards(v, to, key, role, clear, order):
    for k,term in v.obs['tests'].items():
        seq=v.obs['guardOrder'][k]
        if seq>=clear['seq'] or (to[0]=='localField' and any(seq<w['seq']<order and
                (w['f'],w['base'],w['field'])==to[1:] for w in v.obs['localWrites'])):
            continue
        if any(seq<w['seq']<clear['seq'] and (s:=v.shape(w['ref'])) and s[0]=='field'
               and s[2]==role and normalize(s[1])==key for w in v.obs['stores']):
            continue
        op,*args=v.nodes[term]
        if op!='op' or args[0] not in ('==','!='):
            continue
        a,b=map(v.shape,args[2:4])
        for field,other in ((a,b),(b,a)):
            if field and field[0]=='field' and field[2]==role and normalize(field[1])==key and other==to:
                positive=(args[0]=='==')==v.m.ir['conds'][int(k)]['yes']
                if positive:
                    yield int(k)


def decisions(models):
    views=[Records(m) for m in models if m.references.get('terms')]
    for key,role,qty,writer,stored,credit,refunder,refund in booking(views):
        for v in views:
            for clear in v.obs['stores']:
                record=v.shape(clear['ref'])
                if clear['op']!='delete' or normalize(record)!=key:
                    continue
                amounts=[r for r in v.obs['accumulations'] if r['seq']<clear['seq'] and
                         (s:=v.shape(r['ref'])) and s[0]=='field' and s[2]==qty and normalize(s[1])==key]
                if not amounts:
                    continue
                for pay,to,item,asset in v.transfers():
                    if pay.get('family')!='erc721' or not to or not item or not asset:
                        continue
                    order=v.obs['effects'][str(pay['i'])]['seq']
                    if order<=clear['seq'] or item!=('index',key[1],('num','0')):
                        continue
                    collected=amounts[-1]
                    settlements=[int(k) for k,info in v.obs['guardFields'].items() if info['f']==collected['f']
                                 and [collected['base'],collected['field']] in info['fields']
                                 and collected['seq']<v.obs['guardOrder'][k]<order]
                    if not settlements:
                        continue
                    # The asset lookup and record lookup must use the same pool and asset key.
                    container=key[0]
                    if container[0]!='index' or container[1][0]!='field':
                        continue
                    if not any(n[0]=='index' and n[2]==container[2] and n[1][0]=='field'
                               and n[1][1]==container[1][1] for n in descendants(asset)):
                        continue
                    transport=[r for r in v.m.forwarding if to[0]=='calldataAddress' and r['offset']==to[1]]
                    if to[0]=='calldataAddress' and not transport:
                        continue
                    if to[0]=='field' and normalize(to[1])==key:
                        recipient=f'record.field.{to[2]}'
                    elif to[0]=='argument':
                        recipient=to[1]
                    elif to[0]=='caller':
                        recipient='U'
                    elif to[0]=='calldataAddress':
                        recipient='U'
                    elif to[0]=='localField':
                        recipient='member('+','.join(map(str,to[1:]))+')'
                    else:
                        continue
                    identities=tuple(identity_guards(v,to,key,role,clear,order))
                    required=set((*clear['c'],*collected['c'],*pay['c'],*v.m.root_end))
                    explicit=(to[0]=='field' and normalize(to[1])==key and to[2]==role) or bool(required.intersection(identities))
                    receipt=None
                    if not explicit:
                        ctx=dict(registration=writer.snippet(stored['at']),consideration=writer.snippet(credit['at']),
                                 delivery=delivery_context(v,pay))
                        answer=v.m.decider.beneficiary(ctx)
                        site=dict(kind='record beneficiary',site=pay['at'],**answer)
                        if site not in v.m.semantic_sites:
                            v.m.semantic_sites.append(site)
                        if answer['choice']!='yes':
                            continue
                        receipt=answer['request_sha256']
                    holder=f'record.field.{role}'
                    graph=Graph(v.m,pay,[str(container),key[1][1]],recipient)
                    derived(graph,pay,'deliver the selected record',[dict(role=key[1][1],origin='record selection')],
                            [collected['at'],clear['at'],pay['at']])
                    graph.path.extend(graph.predicate(f) for f in [
                        path(clear['c']),path(collected['c']),path(settlements),('=',f'length({key[1][1]})','1')])
                    graph.designated('object',holder,'record participant receiving the consideration',role='recipient',
                                     sites=[stored['at'],credit['at'],collected['at']])
                    for k in identities:
                        graph.designated('object',recipient,'same-record recipient equality',('g',k),role='recipient')
                    evidence=dict(registration=stored['at'],consideration=credit['at'],refund=refund['at'],
                                  read=collected['at'],settlement=[v.m.ir['conds'][k]['at'] for k in settlements],close=clear['at'],delivery=pay['at'],
                                  role_field=role,amount_field=qty,recipient_source=to,transport=transport,collection=key[1][1],
                                  explicit_binding=explicit,semantic_request=receipt)
                    yield v.m,pay,graph,evidence

"""Build a bounded source graph from facts.json. No model or network calls.

The statement reader supports the constructs present in the saved function
fragments. It is not a Solidity compiler, points-to analysis or policy detector.
Run with uv run python build_graph.py.
"""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
INPUT = HERE / 'facts.json'
OUTPUT = HERE / 'semantic-graph.json'


def digest(value):
    return hashlib.sha256(value).hexdigest()


TOKEN = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[A-Za-z_$][\w$]*|0x[0-9a-fA-F]+|\d+|\|\||&&|==|!=|>=|<=|\+=|-=|=>|\*\*|[^\s]')


def tokens(text):
    return [(m.group(), m.start(), m.end()) for m in TOKEN.finditer(text)
            if not m.group().startswith(('//', '/*'))]


class Statements:
    """Read only blocks, if/else, unchecked and semicolon statements; fail closed."""
    def __init__(self, unit):
        self.unit = unit
        self.text = unit['source']['text']
        self.ts = tokens(self.text)
        self.i = next(i for i,t in enumerate(self.ts) if t[0] == '{')

    def peek(self):
        return self.ts[self.i][0]

    def group(self, opening, closing):
        assert self.peek() == opening
        first = self.i
        depth = 0
        while self.i < len(self.ts):
            t = self.ts[self.i][0]
            self.i += 1
            depth += (t == opening) - (t == closing)
            if depth == 0:
                return first, self.i - 1
        raise ValueError('Unclosed group')

    def stmt(self, unchecked=False):
        first = self.i
        value = self.peek()
        if value == '{':
            self.i += 1
            children = []
            while self.peek() != '}':
                children.append(self.stmt(unchecked))
            self.i += 1
            return {'kind':'block','children':children,'first':first,'last':self.i-1}
        if value == 'unchecked':
            self.i += 1
            child = self.stmt(True)
            assert child['kind'] == 'block'
            return child
        if value in {'for','while','do','try','assembly'}:
            raise ValueError(f'Unsupported statement {value} in {self.unit["id"]}')
        if value == 'if':
            self.i += 1
            left,right = self.group('(',')')
            expression = self.text[self.ts[left][2]:self.ts[right][1]].strip()
            yes = self.stmt(unchecked)
            no = None
            if self.i < len(self.ts) and self.peek() == 'else':
                self.i += 1
                no = self.stmt(unchecked)
            return {'kind':'if','expression':expression,'yes':yes,'no':no,
                    'first':first,'last':self.i-1,'unchecked':unchecked}
        depth = 0
        while self.i < len(self.ts):
            t = self.ts[self.i][0]
            depth += (t in {'(', '['}) - (t in {')',']'})
            self.i += 1
            if t == ';' and depth == 0:
                kind = value if value in {'return','revert','require','_','emit'} else 'statement'
                return {'kind':kind,'first':first,'last':self.i-1,'unchecked':unchecked}
            if t in {'{','}'} and depth == 0:
                raise ValueError(f'Unexpected block in statement: {self.unit["id"]}')
        raise ValueError('Statement without semicolon')


class Builder:
    def __init__(self):
        self.raw = INPUT.read_bytes()
        self.data = json.loads(self.raw)
        self.units = {u['id']:u for u in self.data['units']}
        self.facts = {f['id']:f for f in self.data['facts']}
        self.calls = {c['id']:c for c in self.data['call_bindings']}
        self.nodes = {}
        self.edges = []
        self.evidence = {}
        self.edge_keys = set()
        self.contexts = {}
        self.flow_records = []
        self.by_unit_calls = defaultdict(list)
        self.by_unit_facts = defaultdict(list)
        self.local = defaultdict(dict)
        self.params = {}
        self.state_names = {}
        self.accessors = {a['unit']:a for a in self.data['accessor_returns']}
        self.frontier = {}
        self.unmatched = []
        self.bases = {c['name']:c['base_names_in_source_order'] for c in self.data['contract_declarations']}
        for c in self.calls.values(): self.by_unit_calls[c['unit']].append(c)
        for f in self.facts.values(): self.by_unit_facts[f['unit']].append(f)

    def ev(self, pointer, source=None):
        payload = {'facts_pointer':pointer}
        if source is not None: payload['source'] = source
        key = 'evidence:' + digest(json.dumps(payload,sort_keys=True).encode())[:16]
        self.evidence[key] = payload
        return key

    def node(self, nid, node_type, evidence, **attrs):
        evidence = sorted(set(evidence))
        value = {'id':nid,'type':node_type,'evidence':evidence,**attrs}
        if nid in self.nodes:
            old = self.nodes[nid]
            assert old['type'] == node_type, nid
            old['evidence'] = sorted(set(old['evidence'] + evidence))
        else:
            self.nodes[nid] = value
        return nid

    def edge(self, kind, src, dst, evidence, **attrs):
        assert src in self.nodes and dst in self.nodes, (kind,src,dst)
        evidence = sorted(set(evidence))
        assert evidence, (kind,src,dst)
        value = {'type':kind,'source':src,'target':dst,'evidence':evidence,**attrs}
        signature = json.dumps(value,sort_keys=True)
        if signature not in self.edge_keys:
            self.edge_keys.add(signature)
            value['id'] = 'edge:' + digest(signature.encode())[:18]
            self.edges.append(value)
        return value

    def source_ev(self, uid, start, end, text=None):
        u = self.units[uid]
        ls = u['source']['text'].splitlines()
        off = start - u['source']['start_line']
        source = {'file':u['source']['file'],'start_line':start,'end_line':end,
                  'text':'\n'.join(ls[off:off+end-start+1])}
        return self.ev('/units/' + str(self.unit_indices[uid]) + '/source',source)

    def basics(self):
        self.unit_indices = {u['id']:i for i,u in enumerate(self.data['units'])}
        self.fact_indices = {f['id']:i for i,f in enumerate(self.data['facts'])}
        self.call_indices = {c['id']:i for i,c in enumerate(self.data['call_bindings'])}
        for i,d in enumerate(self.data['declarations']):
            ev = self.ev(f'/declarations/{i}',d['source'])
            self.node(d['id'],'storage_declaration',[ev],name=d['qualified_name'],
                      storage_location=('storage_reference_field_template' if d['id']=='state.counterValue' else 'contract_storage'))
            if d['id'] != 'state.counterValue': self.state_names[d['qualified_name'].split('.')[-1]] = d['id']
        for i,c in enumerate(self.data['constants']):
            self.node('constant:'+c['name'],'constant',[self.ev(f'/constants/{i}',c['source'])],name=c['name'])
        for i,c in enumerate(self.data['contract_declarations']):
            ev = self.ev(f'/contract_declarations/{i}',c['source'])
            self.node('contract:'+c['name'],'contract_declaration',[ev],name=c['name'])
        for i,c in enumerate(self.data['contract_declarations']):
            ev = self.ev(f'/contract_declarations/{i}',c['source'])
            for pos,base in enumerate(c['base_names_in_source_order']):
                self.node('contract:'+base,'contract_declaration',[ev],name=base,
                          declaration_available=any(x['name']==base for x in self.data['contract_declarations']))
                self.edge('inherits','contract:'+c['name'],'contract:'+base,[ev],source_order=pos,linearization_computed=False)
        for uid,u in self.units.items():
            ev = self.ev(f'/units/{self.unit_indices[uid]}',u['source'])
            self.node('unit:'+uid,'unit',[ev],unit_id=uid,name=u['qualified_name'],unit_kind=u['kind'])
            contract = u['qualified_name'].split('.')[0]
            self.edge('declares_unit','contract:'+contract,'unit:'+uid,[ev])
            self.params[uid] = {}
            for p in u['parameters']:
                nid = 'symbol:'+p['symbol']
                self.node(nid,'formal_parameter',[ev],name=p['name'],solidity_type=p['type'],unit=uid,position=p['position'])
                self.params[uid][p['name']] = nid
                self.edge('declares_parameter','unit:'+uid,nid,[ev],position=p['position'])
        for i,b in enumerate(self.data['local_value_bindings']):
            ev = self.ev(f'/local_value_bindings/{i}',b['source'])
            nid = 'symbol:'+b['symbol']
            self.node(nid,'local_binding',[ev],unit=b['unit'],name=b['name'],binding_kind=b['binding_kind'],expression=b['expression'],line=b['source']['start_line'])
            self.local[b['unit']][b['name']] = (nid,b)
            self.edge('declares_local','unit:'+b['unit'],nid,[ev])
        for fid,f in self.facts.items():
            ev = self.ev(f'/facts/{self.fact_indices[fid]}',f['source'])
            self.node('fact:'+fid,'fact',[ev],fact_id=fid,kind=f['kind'],operation=f['operation'],unit=f['unit'],
                      conditions=f['conditions'],predicate=f.get('predicate'),write=f.get('write'),
                      input_call_binding=f.get('call_binding'),call_request=f.get('call'))
            self.edge('contains_fact','unit:'+f['unit'],'fact:'+fid,[ev])
        for i,a in enumerate(self.data['source_annotations']):
            ev = self.ev(f'/source_annotations/{i}',a['source'])
            nid = self.node('annotation:'+a['id'],'source_comment',[ev],text=a['source']['text'],executable=False)
            target = 'unit:'+a['attachment'] if a['attachment'] in self.units else 'constant:'+a['attachment']
            if target in self.nodes: self.edge('annotates',nid,target,[ev],interpretation='verbatim comment; no rule inferred')

    def resolve(self, call):
        """Resolve only overriding definitions present in the saved root hierarchy."""
        nominal = call['callee_declaration']
        if call['dispatch_syntax'] in {'super','library','using_library','base_constructor'}:
            return nominal, 'facts_explicit_declaration'
        name = self.units[nominal]['qualified_name'].split('.',1)[1].split('(')[0]
        types = [p['type'] for p in self.units[nominal]['parameters']]
        def ancestors(name, seen=None):
            seen=set() if seen is None else seen
            if name in seen: return seen
            seen.add(name)
            for base in self.bases.get(name,[]): ancestors(base,seen)
            return seen
        root_hierarchy=ancestors(self.data['scope']['root_contract'])
        matches = [uid for uid,u in self.units.items()
                   if u['qualified_name'].split('.',1)[1].split('(')[0] == name
                   and [p['type'] for p in u['parameters']] == types
                   and u['qualified_name'].split('.')[0] in root_hierarchy]
        maximal=[candidate for candidate in matches if not any(
            other!=candidate and self.units[candidate]['qualified_name'].split('.')[0]
            in ancestors(self.units[other]['qualified_name'].split('.')[0])
            for other in matches)]
        if len(maximal)==1:
            return maximal[0], 'unique_most_derived_recorded_definition'
        if not maximal: return nominal, 'facts_nominal_declaration_outside_recorded_root_hierarchy'
        return nominal, 'unresolved_incomparable_recorded_definitions_nominal_only'

    def context_env(self, context, uid, evidence):
        env = {}
        for p in self.units[uid]['parameters']:
            if context == uid:
                env[p['name']] = self.params[uid][p['name']]
            else:
                nid = 'symbol:'+context+'::'+p['name']
                self.node(nid,'modifier_instance_parameter',evidence,unit=uid,context=context,name=p['name'],position=p['position'])
                env[p['name']] = nid
        return env

    def control(self):
        # The body fragments are parsed without looking up any additional source.
        for uid,u in self.units.items():
            self.create_context(uid,uid)
        for uid,u in self.units.items():
            mods = u['modifier_invocations']
            if u['kind']=='modifier':
                continue
            inside_entry = self.contexts[uid]['body_entry']
            inside_exit = self.contexts[uid]['body_exit']
            for index in reversed(range(len(mods))):
                m = mods[index]
                ctx = f'{uid}@modifier:{index}'
                ev = self.ev(f'/units/{self.unit_indices[uid]}/modifier_invocations/{index}',m['source'])
                self.create_context(ctx,m['declaration'],application_evidence=[ev])
                inst = self.contexts[ctx]
                assert len(inst['holes']) == 1
                hole,resume = inst['holes'][0]
                # Replace the generic placeholder summary with the wrapped body.
                self.edge('control_flow',hole,inside_entry,[ev],outcome='modifier_body',mode='expanded',modifier_context=ctx)
                self.edge('control_flow',inside_exit,resume,[ev],outcome='normal_return_to_modifier',mode='expanded',modifier_context=ctx)
                self.edge('control_flow',inst['revert'],self.contexts[uid]['revert'],[ev],
                          outcome='propagate_modifier_revert',mode='expanded',modifier_context=ctx)
                for actual,param in zip(m['arguments'],self.units[m['declaration']]['parameters']):
                    val = self.expr(uid,uid,actual,m['source']['start_line'],[ev])
                    self.edge('binds_modifier_argument',val,inst['env'][param['name']],[ev],context=ctx,position=param['position'])
                self.edge('modifier_instance_of',inst['entry'],'unit:'+m['declaration'],[ev],application_index=index,host_unit=uid)
                inside_entry,inside_exit = inst['entry'],inst['exit']
            ev = self.nodes['unit:'+uid]['evidence']
            self.edge('control_flow',self.contexts[uid]['entry'],inside_entry,ev,outcome='enter',mode='expanded')
            self.edge('control_flow',inside_exit,self.contexts[uid]['exit'],ev,outcome='normal_exit',mode='expanded')

    def create_context(self, ctx, uid, application_evidence=None):
        u = self.units[uid]
        ev = self.nodes['unit:'+uid]['evidence'] + (application_evidence or [])
        info = {'uid':uid,'holes':[],'env':self.context_env(ctx,uid,ev)}
        for label in ['entry','exit','body_entry','body_exit','revert']:
            info[label] = self.node(f'flow:{ctx}:{label}','execution_boundary',ev,unit=uid,context=ctx,boundary=label)
        self.contexts[ctx] = info
        parser = Statements(u)
        tree = parser.stmt()
        assert parser.i == len(parser.ts), uid

        def build(stmt, continuation):
            kind = stmt['kind']
            if kind == 'block':
                for child in reversed(stmt['children']): continuation = build(child,continuation)
                return continuation
            ts = parser.ts
            a,b = ts[stmt['first']][1],ts[stmt['last']][2]
            start = u['source']['start_line'] + parser.text[:a].count('\n')
            end = u['source']['start_line'] + parser.text[:b].count('\n')
            source_ev = self.source_ev(uid,start,end)
            evidence = [source_ev] + (application_evidence or [])
            nid = self.node(f'flow:{ctx}:{a}','execution_point',evidence,unit=uid,context=ctx,
                            statement_kind=kind,fragment=parser.text[a:b],start_line=start,end_line=end,
                            unchecked=stmt.get('unchecked',False),expression=stmt.get('expression'))
            rec = {'node':nid,'unit':uid,'context':ctx,'start':start,'end':end,'kind':kind,'evidence':evidence,
                   'continuation':continuation,'fragment':parser.text[a:b]}
            self.flow_records.append(rec)
            for f in self.by_unit_facts[uid]:
                if f['source']['start_line'] != start: continue
                want = 'if' if f['operation']=='conditional_control' and f['source']['text'].lstrip().startswith('if') else None
                if f['operation']=='conditional_control' and want is None: want='require'
                if f['operation']=='unconditional_revert': want='revert'
                if want and kind != want: continue
                if not want and kind in {'if','require'}: continue
                self.edge('realizes_fact',nid,'fact:'+f['id'],evidence+self.nodes['fact:'+f['id']]['evidence'],context=ctx)
            if kind == 'if':
                yes = build(stmt['yes'],continuation)
                no = build(stmt['no'],continuation) if stmt['no'] else continuation
                for outcome,target in [('true',yes),('false',no)]:
                    self.edge('control_flow',nid,target,evidence,outcome=outcome,predicate=stmt['expression'],mode='expanded')
                self.expr(ctx,uid,stmt['expression'],start,evidence,consumer=nid)
            elif kind == 'require':
                text = parser.text[a:b]
                call = re.search(r'\brequire\s*\(',text)
                inner = self.call_parts(text,call.end()-1)[0]
                self.expr(ctx,uid,inner[0],start,evidence,consumer=nid)
                for outcome,target in [('true',continuation),('false',info['revert'])]:
                    self.edge('control_flow',nid,target,evidence,outcome=outcome,predicate=inner[0],mode='expanded')
            elif kind == 'revert':
                self.edge('control_flow',nid,info['revert'],evidence,outcome='revert',mode='expanded')
            elif kind == 'return':
                self.edge('control_flow',nid,info['body_exit'],evidence,outcome='return',mode='expanded')
            elif kind == '_':
                resume = self.node(nid+':resume','modifier_resume',evidence,context=ctx,unit=uid)
                info['holes'].append((nid,resume))
                self.edge('control_flow',nid,resume,evidence,outcome='opaque_wrapped_body_return',mode='unbound_modifier_template')
                self.edge('control_flow',resume,continuation,evidence,outcome='continue',mode='expanded')
            else:
                self.edge('control_flow',nid,continuation,evidence,outcome='normal_completion',mode='expanded')
            return nid

        first = build(tree,info['body_exit'])
        self.edge('control_flow',info['body_entry'],first,ev,outcome='enter_body',mode='expanded')
        if u['kind']=='modifier':
            self.edge('control_flow',info['entry'],info['body_entry'],ev,outcome='enter_modifier',mode='expanded')
            self.edge('control_flow',info['body_exit'],info['exit'],ev,outcome='modifier_exit',mode='expanded')

    @staticmethod
    def call_parts(text, opening):
        depth = 0
        parts = []
        last = opening + 1
        quote = None
        escaped = False
        for i in range(opening,len(text)):
            ch=text[i]
            if quote:
                if escaped: escaped=False
                elif ch=='\\': escaped=True
                elif ch==quote: quote=None
                continue
            if ch in {'"',"'"}: quote=ch;continue
            if ch in '([': depth+=1
            elif ch in ')]':
                depth-=1
                if depth==0:
                    if text[last:i].strip(): parts.append(text[last:i].strip())
                    return parts,i
            elif ch==',' and depth==1:
                parts.append(text[last:i].strip());last=i+1
        raise ValueError('Unclosed expression arguments: '+text)

    def expr(self, ctx, uid, text, line, evidence, consumer=None, guards=(), substitutions=None, seen=(), as_reference=False):
        # Expressions retain their code spelling and scoped operands; this is not
        # expression equivalence, address aliasing or storage-version analysis.
        substitutions = substitutions or {}
        key = json.dumps([ctx,uid,text,line,list(guards),substitutions,as_reference],sort_keys=True)
        nid = 'expression:'+digest(key.encode())[:20]
        fresh = nid not in self.nodes
        self.node(nid,'expression',evidence,text=text,scope=ctx,declaration_unit=uid,line=line,
                  activation_guards=list(guards),substitutions=substitutions)
        if consumer: self.edge('uses_value',consumer,nid,evidence)
        if not fresh: return nid
        env = dict(self.params[uid]) if ctx==uid else dict(self.contexts[ctx]['env'])
        for name,(symbol,binding) in self.local[uid].items():
            if binding['source']['start_line'] <= line: env[name]=symbol
        clean = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', lambda m:' '*len(m.group()), text)
        # Short-circuit evaluation stays conditional. The outer expression only
        # depends on its subexpressions; it does not assert both are evaluated.
        ts=tokens(clean)
        depth=0
        boolean_splits=[]
        for token,start,end in ts:
            depth += (token in {'(','['}) - (token in {')',']'})
            if depth==0 and token in {'||','&&'}:
                boolean_splits.append((token,start,end))
        if boolean_splits:
            # Split at lowest precedence first. No algebraic simplification.
            token,start,end=next((x for x in boolean_splits if x[0]=='||'),boolean_splits[0])
            left,right=text[:start].strip(),text[end:].strip()
            lhs=self.expr(ctx,uid,left,line,evidence,guards=guards,substitutions=substitutions,seen=seen)
            rhs=self.expr(ctx,uid,right,line,evidence,guards=tuple(guards)+({'expression':left,'required_value':token=='&&','scope':ctx},),substitutions=substitutions,seen=seen)
            self.edge('operand',nid,lhs,evidence,position=0)
            self.edge('operand',nid,rhs,evidence,position=1,short_circuit_operator=token)
            return nid
        for name,target in env.items():
            if re.search(r'(?<![\w$.])'+re.escape(name)+r'(?![\w$])',clean):
                if name in substitutions:
                    self.edge('uses_symbol',nid,substitutions[name],evidence,original_formal=target)
                else: self.edge('uses_symbol',nid,target,evidence)
        for name in [x['name'] for x in self.data['constants']]:
            if re.search(r'(?<![\w$.])'+re.escape(name)+r'(?![\w$])',clean):
                self.edge('uses_constant',nid,'constant:'+name,evidence)
        for builtin in ['msg.sender','block.timestamp','block.chainid','address(this)','address(0)']:
            if builtin in text:
                bn='builtin:'+builtin
                self.node(bn,'builtin_expression',evidence,text=builtin,scope_semantics='Current internal EVM call context; external token boundaries are not expanded.')
                self.edge('uses_builtin',nid,bn,evidence)
        for name,state in self.state_names.items():
            if name in env: continue  # lexical shadowing is not a storage read
            pattern=r'(?<![\w$.])'+re.escape(name)+r'(?![\w$])'
            for match in re.finditer(pattern,clean):
                rest=text[match.end():]
                access=name
                # Retain nested indexes and fields (e.g. role members) verbatim.
                while rest.startswith(('[','.')):
                    if rest[0]=='[':
                        level=1;j=1
                        while level and j<len(rest):
                            level+=(rest[j]=='[')-(rest[j]==']');j+=1
                        access+=rest[:j];rest=rest[j:]
                    else:
                        m=re.match(r'\.[A-Za-z_$][\w$]*',rest)
                        if not m: break
                        access+=m.group();rest=rest[m.end():]
                cell=self.cell(ctx,uid,access,state,evidence,substitutions)
                self.edge('references_storage' if as_reference else 'reads_storage',nid,cell,evidence,
                          activation_guards=list(guards),access='storage reference computation' if as_reference else 'potential evaluation at this expression occurrence')
        # Expand only accessors with return expressions recorded in facts.json.
        accessor_names = {self.units[x]['qualified_name'].split('.',1)[1].split('(')[0]:x for x in self.accessors}
        for match in re.finditer(r'(?<![\w$.])([A-Za-z_$][\w$]*)\s*\(',clean):
            name=match.group(1)
            if name not in accessor_names: continue
            callee=accessor_names[name]
            if callee in seen: continue
            args,_=self.call_parts(text,match.end()-1)
            params=self.units[callee]['parameters']
            if len(args)!=len(params): continue
            app=self.node(nid+':accessor:'+str(match.start()),'accessor_application',evidence,unit=callee,scope=ctx,arguments=args,activation_guards=list(guards))
            self.edge('has_accessor_application',nid,app,evidence)
            self.edge('accessor_definition',app,'unit:'+callee,evidence+self.nodes['unit:'+callee]['evidence'])
            bound={}
            for p,arg in zip(params,args):
                actual=self.expr(ctx,uid,arg,line,evidence,guards=guards,substitutions=substitutions,seen=seen)
                bound[p['name']]=actual
                self.edge('binds_accessor_argument',actual,self.params[callee][p['name']],evidence,accessor_context=app,position=p['position'])
            a=self.accessors[callee]
            ae=self.ev('/accessor_returns/'+str(self.data['accessor_returns'].index(a)),a['source'])
            result=self.expr(callee,callee,a['return_expression'],a['source']['start_line'],[ae]+evidence,guards=guards,substitutions=bound,seen=seen+(callee,))
            self.edge('accessor_result',app,result,evidence+[ae],accessor_context=app)
        return nid

    def cell(self, ctx, uid, text, state, evidence, substitutions=None):
        key=json.dumps([ctx,uid,text,state,substitutions or {}],sort_keys=True)
        nid='storage_access:'+digest(key.encode())[:20]
        self.node(nid,'symbolic_storage_access',evidence,text=text,scope=ctx,unit=uid,substitutions=substitutions or {},
                  identity='Symbolic access pattern, not a concrete slot or a proven alias.')
        self.edge('storage_family',nid,state,evidence)
        env=(self.params[uid] if ctx==uid else self.contexts[ctx]['env'])
        for name,param in env.items():
            if re.search(r'(?<![\w$.])'+re.escape(name)+r'(?![\w$])',text):
                target=(substitutions or {}).get(name,param)
                self.edge('storage_address_operand',nid,target,evidence,formal_name=name,
                          semantics='Scoped symbolic index/base dependency, not address equality.')
        return nid

    def data_flow(self):
        for uid,bindings in list(self.local.items()):
            for name,(nid,b) in bindings.items():
                ev=self.nodes[nid]['evidence']
                expr=self.expr(uid,uid,b['expression'],b['source']['start_line'],ev,as_reference=b['binding_kind']=='storage_reference')
                self.edge('initialized_from',nid,expr,ev,binding_kind=b['binding_kind'])
        for fid,f in self.facts.items():
            nid='fact:'+fid;ev=self.nodes[nid]['evidence'];uid=f['unit'];line=f['source']['start_line']
            if f.get('predicate'):
                self.expr(uid,uid,f['predicate']['expression'],line,ev,consumer=nid)
            if f.get('write'):
                w=f['write'];state=w['storage_declaration']
                cell=self.cell(uid,uid,w['target'],state,ev)
                self.edge('writes_storage',nid,cell,ev,operator=w['operator'],value=w.get('value_expression'),
                          persistence='Only on normal execution; enclosing transaction can revert.')
                # Indices/base are dependencies, not reads of the replaced value.
                for name,param in self.params[uid].items():
                    if re.search(r'\b'+re.escape(name)+r'\b',w['target']):
                        self.edge('storage_address_operand',cell,param,ev)
                if w['operator'] in {'+=','-='}:
                    self.edge('reads_storage',nid,cell,ev,reason='compound assignment reads prior value')
                if w.get('value_expression'):
                    self.expr(uid,uid,w['value_expression'],line,ev,consumer=nid)
            if f.get('call'):
                call=f['call']
                for expr in [call.get('target_expression','')]+call.get('arguments',[]):
                    if expr: self.expr(uid,uid,expr,line,ev,consumer=nid)
        for a in self.data['accessor_returns']:
            uid=a['unit'];ev=self.nodes['unit:'+uid]['evidence']
            value=self.expr(uid,uid,a['return_expression'],a['source']['start_line'],ev)
            self.edge('returns_value','unit:'+uid,value,ev)

    def call_flow(self):
        for ctx,info in list(self.contexts.items()):
            uid=info['uid']
            for call in self.by_unit_calls[uid]:
                if call['dispatch_syntax']=='base_constructor':
                    ev=self.ev('/call_bindings/'+str(self.call_indices[call['id']]),call['source'])
                    self.unmatched.append({'call_binding':call['id'],'reason':'Base-constructor invocation retained as declaration/binding; full constructor linearization not represented.','evidence':[ev]})
                    rec=None
                else:
                    possible=[r for r in self.flow_records if r['context']==ctx and r['start']<=call['source']['start_line']<=r['end']
                              and r['kind'] not in {'if','require'}]
                    possible.sort(key=lambda r:r['end']-r['start'])
                    if not possible: raise ValueError('Unattached call '+call['id'])
                    rec=possible[0]
                ev=self.ev('/call_bindings/'+str(self.call_indices[call['id']]),call['source'])
                target,resolution=self.resolve(call)
                nid=self.node('call:'+ctx+':'+call['id'],'call_site',[ev],call_binding=call['id'],context=ctx,unit=uid,
                              nominal_callee=call['callee_declaration'],resolved_callee=target,resolution=resolution,
                              dispatch_syntax=call['dispatch_syntax'],conditions=call['conditions'])
                resolution_evidence=[ev]+self.nodes['unit:'+target]['evidence']+self.nodes['unit:'+call['callee_declaration']]['evidence']
                if target!=call['callee_declaration']:
                    for declaration in self.data['contract_declarations']:
                        resolution_evidence+=self.nodes['contract:'+declaration['name']]['evidence']
                self.edge('calls',nid,'unit:'+target,resolution_evidence,resolution=resolution)
                if resolution.startswith('unresolved_'):
                    self.unmatched.append({'call_binding':call['id'],'reason':resolution,'evidence':resolution_evidence})
                if 'fact:'+call['id'] in self.nodes:
                    self.edge('implements_call_fact',nid,'fact:'+call['id'],[ev],context=ctx)
                    self.edge('describes_call','fact:'+call['id'],nid,[ev],context=ctx)
                for arg,p in zip(call['arguments'],self.units[target]['parameters']):
                    actual=self.expr(ctx,uid,arg['actual_expression'],call['source']['start_line'],[ev])
                    self.edge('binds_argument',actual,self.params[target][p['name']],[ev]+self.nodes['unit:'+target]['evidence'],
                              call_frame=nid,position=arg['position'],nominal_formal=arg['formal'],
                              semantics='Frame-scoped value binding; never globally unify the parameter nodes.')
                if rec:
                    self.edge('at_execution_point',nid,rec['node'],[ev]+rec['evidence'])
                    self.edge('invoke',rec['node'],self.contexts[target]['entry'],[ev],call_frame=nid,stack_action='push')
                    self.edge('return_from_call',self.contexts[target]['exit'],rec['continuation'],[ev],call_frame=nid,stack_action='pop_same_frame')
                    self.edge('propagate_revert',self.contexts[target]['revert'],info['revert'],[ev],call_frame=nid,stack_action='unwind_same_frame')
                    for edge in self.edges:
                        if edge['type']=='control_flow' and edge['source']==rec['node'] and edge.get('outcome')=='normal_completion':
                            edge['mode']='normal_return_summary_only'
                            edge['requires_normal_return_of']=nid
        # Attach the two library wrapper calls absent from the original call list
        # as explicit frontier items; no external token storage effect is invented.
        for fid in ['E10','E11','E12']:
            ev=self.nodes['fact:'+fid]['evidence']
            self.unmatched.append({'fact':fid,'reason':'Recorded call request is not an expanded call-binding implementation; retain wrapper/external-call boundary.','evidence':ev})

    def opaque_calls(self):
        """Expose unexpanded call-like expressions in the retained body fragments."""
        accessor_names={self.units[x]['qualified_name'].split('.',1)[1].split('(')[0] for x in self.accessors}
        primitive={'require','revert','if','address','uint8','uint256','bytes','bytes32','bool','type',
                   'IERC20','keccak256','abi.encode','abi.encodeWithSelector','abi.decode'}
        for rec in self.flow_records:
            if rec['context']!=rec['unit'] or rec['kind'] in {'emit','revert','_'}: continue
            text=rec['fragment']
            if rec['kind']=='if':
                match=re.search(r'\bif\s*\(',text)
                text=self.call_parts(text,match.end()-1)[0][0]
            observed=set()
            for match in re.finditer(r'(?<![\w$])([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*\(',text):
                name=match.group(1)
                if name in primitive or name in accessor_names or name in observed: continue
                observed.add(name)
                short=name.split('.')[-1]
                known=[c for c in self.by_unit_calls[rec['unit']]
                       if c['source']['start_line']==rec['start']
                       and self.units[c['callee_declaration']]['qualified_name'].split('.',1)[1].split('(')[0]==short]
                if known: continue
                args,_=self.call_parts(text,match.end()-1)
                nid=self.node(rec['node']+':opaque:'+str(match.start()),'opaque_call_expression',rec['evidence'],
                              unit=rec['unit'],callee_spelling=name,arguments=args,
                              expansion='No input call binding/body summary selected for execution expansion; success, state effects and return semantics remain unknown.')
                self.edge('has_unexpanded_call',rec['node'],nid,rec['evidence'],
                          evaluation='Potential nested expression evaluation; no argument evaluation order asserted.')
                self.edge('opaque_failure',rec['node'],self.contexts[rec['context']]['revert'],rec['evidence'],
                          opaque_operation=nid,certainty='possible; callee implementation not expanded')
                for edge in self.edges:
                    if edge['type']=='control_flow' and edge['source']==rec['node']:
                        edge.setdefault('requires_normal_completion_of_opaque_calls',[]).append(nid)
                self.unmatched.append({'node':nid,'unit':rec['unit'],'callee':name,
                                       'reason':'Call-like expression retained without an executable callee expansion.','evidence':rec['evidence']})

    def build(self):
        self.basics()
        self.control()
        self.data_flow()
        self.call_flow()
        self.opaque_calls()
        # Summary edge attributes are finalized after call attachment.
        for edge in self.edges:
            payload={k:v for k,v in edge.items() if k!='id'}
            edge['id']='edge:'+digest(json.dumps(payload,sort_keys=True).encode())[:18]
        # Unit fragments also contain calls not listed among the 47 input binding
        # records (e.g. previews, ECDSA and ABI helpers). Their source text is kept,
        # but no unrecorded implementation or effect is guessed.
        counts={'nodes':len(self.nodes),'edges':len(self.edges),
                'node_types':dict(Counter(n['type'] for n in self.nodes.values())),
                'edge_types':dict(Counter(e['type'] for e in self.edges))}
        graph={
            'schema_version':'0.1.0','stage':'source_semantic_graph',
            'input':{'path':'facts.json','sha256':digest(self.raw),'source_files':self.data['source_files']},
            'construction':{'method':'Deterministic graph assembly plus bounded statement/expression reading of source fragments embedded in facts.json.',
                            'compiler_ast_used':False,'model_calls':0,'additional_source_files_read':False,
                            'root_contract':self.data['scope']['root_contract']},
            'semantics':{
                'execution':'Body CFGs, instantiated modifier prefix/body/suffix order, source-call frames and matched normal/revert returns.',
                'traversal':'Use control_flow mode=expanded plus invoke/return_from_call/propagate_revert with a call stack. Never treat all return edges as freely interchangeable. normal_return_summary_only edges require successful callee completion. Unbound modifier templates are not executable body summaries.',
                'state':'Storage-family relationships and scoped symbolic access patterns; shared families do not prove identical index values, write-to-read reachability or concrete slots.',
                'binding':'Each binds_argument edge is conditional on its call_frame. Formal symbols are reusable declaration templates, not globally equal addresses. Modifier application symbols are separately scoped.',
                'reads':'Expression reads can be conditional; short-circuit activation guards remain explicit. Accessor summaries expand only recorded return expressions.',
                'annotations':'Source comments remain non-executable evidence nodes; no policy extracted.',
                'effects':'Input SET/EFFECT call requests remain requests; local writes are subject to transaction rollback.',
            },
            'coverage':{'input_scope':self.data['scope'],'all_input_facts_included':True,
                        'all_input_call_bindings_included':True,'whole_program_graph':False,
                        'limits':[
                            'Only statements/definitions retained in facts.json are represented; no full Solidity AST, storage-version analysis, alias solver or SMT feasibility check.',
                            'Virtual resolution selects a unique most-derived definition among saved root-hierarchy declarations; incomparable candidates remain unresolved. This is not complete compiler C3 resolution over missing definitions.',
                            'Calls not listed in input call_bindings are not assigned new executable implementations. Recorded accessors are data summaries, not expanded call-stack executions.',
                            'Expression argument evaluation order is not synthesized; arithmetic/ABI implicit reverts, callback/reentrancy targets and external token storage are not expanded.',
                            'Base-constructor invocation B47 has bindings but no complete constructor-order CFG.',
                            'No transitive expected rules, vulnerability classifications, attack paths or recommended checks are produced.',
                        ]},
            'nodes':list(self.nodes.values()),'edges':self.edges,'evidence':self.evidence,
            'frontier':self.unmatched,'summary':counts,
        }
        validate(graph,self.data)
        return graph


def validate(graph, facts):
    nodes={n['id']:n for n in graph['nodes']}
    assert len(nodes)==len(graph['nodes'])
    assert len({e['id'] for e in graph['edges']})==len(graph['edges'])
    for e in graph['edges']:
        assert e['source'] in nodes and e['target'] in nodes
        assert e['evidence'] and all(x in graph['evidence'] for x in e['evidence'])
    for n in nodes.values():
        assert n['evidence'] and all(x in graph['evidence'] for x in n['evidence'])
    assert {n['fact_id'] for n in nodes.values() if n['type']=='fact'}=={f['id'] for f in facts['facts']}
    assert {n['call_binding'] for n in nodes.values() if n['type']=='call_site'}=={c['id'] for c in facts['call_bindings']}
    realized={e['target'] for e in graph['edges'] if e['type']=='realizes_fact'}
    assert {'fact:'+f['id'] for f in facts['facts']} <= realized
    assert not {'rules','findings','vulnerabilities','expected_policy'} & graph.keys()


def write_overview(graph):
    nodes={n['id']:n for n in graph['nodes']}
    selected=['B33','B35','B40','B41','B26','B42','B37']
    calls=[next(n for n in nodes.values() if n['type']=='call_site' and n['call_binding']==bid and '@modifier:' not in n['context']) for bid in selected]
    aliases={}
    for call in calls:
        for uid in [call['unit'],call['resolved_callee']]:
            if uid not in aliases: aliases[uid]='U'+str(len(aliases))
    diagram=['flowchart TD']
    for uid,alias in aliases.items():
        label=nodes['unit:'+uid]['name'].split('(')[0]
        diagram.append(f'    {alias}["{label}"]')
    for call in calls:
        conditions=call['conditions']['enclosing_branches']
        label=call['call_binding']+(' / '+ ' and '.join(conditions) if conditions else '')
        diagram.append(f'    {aliases[call["unit"]]} -->|"{label}"| {aliases[call["resolved_callee"]]}')
    rows=[]
    for call in calls:
        args=sorted([e for e in graph['edges'] if e['type']=='binds_argument' and e['call_frame']==call['id']],key=lambda e:e['position'])
        binding='; '.join(nodes[e['target']]['name']+' ← '+nodes[e['source']]['text'] for e in args)
        rows.append('| '+call['call_binding']+' | `'+call['unit']+'` → `'+call['resolved_callee']+'` | '+binding+' |')
    summary=graph['summary']
    text='''# Ethena 源码语义图：阶段二

输入为同目录 `facts.json`。建图器只读取该文件及其中保留的源码片段，不读取漏洞报告、修复或先前规则恢复输出。没有调用模型。本阶段只组织源码事实关系。

产物：`semantic-graph.json` 为完整机器可读图；`graph-validation.json` 为保存后的只读校验结果。`build_graph.py` 和 `validate_graph.py` 保留构建与校验入口。

'''+f"包含 {summary['nodes']} 个节点、{summary['edges']} 条边，保留全部 90 条输入事实、47 处原始调用绑定。modifier 实例化后有 {summary['node_types']['call_site']} 个调用位置节点；这些是结构展开计数，不是新事实或检测成果。\n\n"+'''
## 关系的含义

| 关系 | 说明 |
|---|---|
| `reads_storage` / `writes_storage` | 显式写入或表达式／已记录访问器的状态读取 |
| `storage_family` / `storage_address_operand` | 连接存储声明及索引、基址依赖；不证明两个符号地址相等 |
| `references_storage` | 取得 storage 引用，区别于读取该位置的值 |
| `initialized_from` / `uses_symbol` | 局部变量来源与作用域内的值依赖 |
| `binds_argument` | 按调用帧、位置绑定实参与解析后形参；保留原声明的形参引用 |
| `binds_modifier_argument` | 将宿主参数／常量绑定到独立 modifier 实例 |
| `control_flow` | 条件分支、正常完成、return、revert，以及 modifier 前缀／函数体／后缀 |
| `invoke` / `return_from_call` / `propagate_revert` | 调用、同帧返回及异常传播；遍历时必须匹配调用栈 |
| `accessor_result` / `operand` | 有源码返回表达式的访问器摘要，以及保留短路条件的操作数关系 |
| `has_unexpanded_call` / `opaque_failure` | 未展开实现的调用边界及其可能失败出口 |
| `annotates` | 源码原注释；不作为可执行检查或推导出的规则 |

每个节点和每条边都引用 `evidence`。证据保存输入 JSON Pointer、源码文件 ID、行号及原文；可由 `source_files` 定位原始 Solidity 文件及哈希。

## 调用关系摘要

下图仅是完整图中的调用关系投影，不表示各条调用都必然发生或图中的左右位置代表执行顺序。条件、modifier、返回匹配及具体参数依赖以 JSON 图为准。

```mermaid
'''+ '\n'.join(diagram)+'''
```

| 输入调用 ID | 声明调用位置 → 当前已记录继承关系下的目标 | 位置绑定 |
|---|---|---|
'''+ '\n'.join(rows)+'''

原始参数名属于各自函数作用域。即使两个函数的参数都叫 `owner`，图也不会自动将它们合并；只有相应调用帧上的实参绑定才连接二者。`caller`、`receiver` 等地址既不被预设为相等，也不被预设为不同。

## 读取和执行时的边界

- 图是输入事实范围内的部分语义图。语句片段解析器支持本次保存的 block、if/else、unchecked、require、return、revert 和 modifier 占位符；没有使用 Solidity 编译器 AST。
- 虚函数目标只在已保存声明与继承关系中选择唯一更具体的定义；这不替代完整编译器的 C3 线性化。`super` 与明确的库调用保留输入的声明目标。
- 同一存储声明下的两次访问，只有在索引、作用域、调用帧等条件匹配时才可能指向同一位置。本轮没有求解地址别名、状态版本或写入到读取的可达性。
- `normal_return_summary_only` 边只能在被调用函数正常返回时使用；它们不能与展开模式混用来跳过被调用函数中的检查。`unbound_modifier_template` 是模板占位，不是实际函数体路径。
- `||` 与 `&&` 的右操作数保留短路激活条件。没有合并成协议预期约束，也没有求解完整路径可行性。
- 未展开调用及所缺实现列在 `frontier` 中。没有为其补造返回语义、外部状态变化或回调目标。基类构造调用 B47 保留参数绑定，但没有完整构造顺序 CFG。

复建及只读复核（在仓库根目录执行）：

```sh
uv run --offline python docs/analysis/2026-10-19-ethena-source-facts/build_graph.py
uv run --offline python docs/analysis/2026-10-19-ethena-source-facts/validate_graph.py
```

输入 facts SHA-256：`'''+graph['input']['sha256']+'''`。
'''
    (HERE/'semantic-graph.md').write_text(text)


def main():
    graph=Builder().build()
    OUTPUT.write_text(json.dumps(graph,ensure_ascii=False,indent=2)+'\n')
    write_overview(graph)
    print(json.dumps({'output':str(OUTPUT),'input_sha256':graph['input']['sha256'],**graph['summary']},ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()

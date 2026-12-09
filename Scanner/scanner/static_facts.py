"""Detector-independent operations and source bindings for one compiled entry."""


class EntryOperations:
    def __init__(self, ir):
        self.all_effects = [dict(e) if 'slot' in e else e for e in ir['effects']]
        self.effects = [e for e in self.all_effects if not e.get('caught') and not e.get('conditional')]
        self.writes = [e for e in self.effects if 'slot' in e]
        self.settlements = {}
        self.claim_posts = set()
        self.offset_resets = {}

    def normalize_writes(self, model):
        for w in self.writes:
            if w["op"] != "set" or not w.get("value"):
                continue
            val = model.values[w["value"]]
            keys = w["slot"]["seg"]
            if val.get("op") not in ("+","-") or len(val.get("x",())) != 2 or not keys:
                continue
            actual = "R"+str(w["slot"]["id"])+ "".join(
                "."+v if k=="field" else "["+model.val(v)+"]" for k,v in keys)
            lhs,delta = val["x"]
            if model.val(lhs)==actual and "state:"+str(w["slot"]["id"]) in model.values[lhs].get("o",()):
                w.update(op="subtract" if val["op"]=="-" else "add",delta=delta)

    def context(self, model):
        frames = [dict(parent=f['p'],kind=f['k'],instance=model.val(f['at']),caller=model.val(f['sender']),
                       site=f['line'],definition=f['def'],success=f.get('end')) for f in model.frames[1:]]
        guards = [dict(site=c['at'],frame=c['f'], **({'alternatives':c['or']} if 'or' in c else
                       {'value':model.val(c['v']),'holds':c['yes']})) for c in model.ir['conds'][1:]]
        return dict(frames=[None,*frames],guards=[None,*guards])

    def export(self, model):
        rows = []
        for effect in self.all_effects:
            row = dict(effect=effect['i'], kind=effect['k'], frame=effect['f'], at=effect['at'],
                       guards=effect['c'])
            for flag in ('conditional','caught'):
                if effect.get(flag):
                    row[flag] = True
            if 'slot' in effect:
                slot = effect['slot']
                row.update(storage=slot['id'], keys=[[t,k if t=='field' else model.val(k)]
                           for t,k in slot['seg']], operation=effect['op'])
            for k in ('value','delta','target','sender','operator','from','to','asset','receiver','amount'):
                if effect.get(k):
                    row[k] = model.val(effect[k])
            if 'args' in effect:
                row['arguments'] = [model.val(i) for i in effect['args']]
            if proof := self.settlements.get(effect['i']):
                row['settlement'] = proof
            if proof := self.offset_resets.get(effect['i']):
                row['offset_reset'] = proof
            rows.append(row)
        return rows


def local_frame(model, frame):
    while frame:
        current = model.frames[frame]
        if current['k'] not in {'entry','modifier','internal','library_internal'}:
            return False
        frame = current['p']
    return True

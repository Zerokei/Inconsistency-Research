"""Typed comparisons on this effect's successful path, independent of declaration names."""

def local_frame(model, frame):
    while frame:
        current = model.frames[frame]
        if current['k'] not in {'entry','modifier','internal','library_internal'}:
            return False
        frame = current['p']
    return True

def required_roles(model, effect, immutable_addresses):
    if not local_frame(model,effect['f']):
        return
    # Only positive equality tests unavoidable at the effect or at successful exit.
    for guard in dict.fromkeys([*effect['c'],*(model.root_end or [])]):
        c = model.ir['conds'][guard]
        if not c.get('v') or not local_frame(model,c['f']):
            continue
        value = model.values[c['v']]
        if (value.get('op'),c['yes']) not in {('==',True),('!=',False)} or len(value.get('x',())) != 2:
            continue
        left,right = (model.values[i] for i in value['x'])
        for caller,role in ((left,right),(right,left)):
            if caller['k'] != 'entry_sender' or role['k'] != 'state_read':
                continue
            # Some compact binary operands omit declaration_id but keep its unique origin.
            origins = role.get('o',[])
            if len(origins)==1 and origins[0].startswith('state:'):
                decl = int(origins[0].split(':')[1])
                if decl in immutable_addresses and role.get('d',decl)==decl:
                    yield (guard,'R'+str(decl))

"""Extend the frozen evidence detector with a structural, candidate-only traversal."""
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / '241-authorization-false-rejection'
sys.path.insert(0, str(BASE))
import detector as baseline


def contains(node, target):
    return any(child['id'] == target for child in baseline.walk(node))


def denied(stmt):
    if stmt['nodeType'] in ('Return', 'RevertStatement'):
        return True
    expr = stmt.get('expression', {})
    if expr.get('nodeType') != 'FunctionCall':
        return False
    if baseline.call_name(expr) == 'revert':
        return True
    return baseline.builtin_require(expr) and expr['arguments'][0].get('value') == 'false'


def prefix_before(program, body, target):
    """Source obligations on the structural route to a call or guard."""
    steps = []
    def visit(node):
        if node['id'] == target:
            return
        kind = node['nodeType']
        if kind in ('Block', 'UncheckedBlock'):
            for stmt in node['statements']:
                if contains(stmt, target):
                    visit(stmt)
                    break
                expr = stmt.get('expression', {})
                if denied(stmt):
                    steps.append(dict(kind='blocked', line=program.line(stmt), code=program.text(stmt)))
                    break
                if expr.get('nodeType') == 'FunctionCall' and baseline.builtin_require(expr):
                    steps.append(dict(kind='requires', line=program.line(stmt), code=program.text(expr['arguments'][0])))
                if stmt['nodeType'] == 'IfStatement' and baseline.revert_only(stmt['trueBody']):
                    cond = stmt['condition']
                    steps.append(dict(kind='branch', line=program.line(cond),
                                      code=program.text(cond), taken=False))
        elif kind in ('IfStatement', 'WhileStatement', 'ForStatement', 'DoWhileStatement'):
            condition = node.get('condition')
            branches = ('trueBody', 'falseBody') if kind == 'IfStatement' else ('body',)
            for name in branches:
                branch = node.get(name)
                if branch and contains(branch, target):
                    if condition and kind != 'DoWhileStatement':
                        steps.append(dict(kind='branch', line=program.line(condition),
                                          code=program.text(condition), taken=name != 'falseBody'))
                    visit(branch)
    visit(body)
    return steps


def summarize_modifier(program, invocation):
    mid = invocation['modifierName']['referencedDeclaration']
    definition = program.functions.get(mid)
    item = dict(kind='modifier', line=program.line(invocation), call=program.text(invocation),
                status='pending')
    if definition is None:
        item['unresolved_definition'] = True
        return item
    item['definition_line'] = program.line(definition)
    item['parameterized'] = bool(definition['parameters']['parameters'])
    body = definition['body']
    placeholders = [s for s in baseline.walk(body) if s['nodeType'] == 'PlaceholderStatement']
    if not placeholders:
        item['status'] = 'blocked'
        return item
    statements = body['statements']
    index = next((i for i, s in enumerate(statements) if s['nodeType'] == 'PlaceholderStatement'), None)
    if index is None or len(placeholders) != 1:
        return item
    prefix = statements[:index]
    if any(denied(s) for s in prefix):
        item['status'] = 'blocked'
    elif prefix and all(s['nodeType'] == 'IfStatement' and not s.get('falseBody') for s in prefix):
        # If every branch is false, control falls through to the placeholder.
        # Evaluation of the arguments/conditions and feasibility remain separate.
        item['fallthrough_if'] = [dict(code=program.text(s['condition']), value=False,
                                      line=program.line(s['condition'])) for s in prefix]
    return item


def summarize_path(program, frames):
    steps = []
    for fid, site in frames:
        fn = program.functions[fid]
        for mod in fn.get('modifiers', []):
            if mod['id'] == site['id']:
                steps.append(dict(kind='modifier', line=program.line(mod), call=program.text(mod),
                                  status='descend', parameterized=bool(mod.get('arguments'))))
                break  # Descend into this modifier; it may contain the disputed guard.
            item = summarize_modifier(program, mod)
            steps.append(item)
            if item['status'] == 'blocked':
                return steps
        steps.extend(prefix_before(program, fn['body'], site['id']))
        if any(step['kind'] == 'blocked' for step in steps):
            return steps
        steps.append(dict(kind='site', frame=program.label(fid), line=program.line(site),
                          code=program.text(site)))
    return steps


def paths_to_evidence(program, row):
    by_label = row['function']
    guards = [(fid, check) for fid, checks in program.checks.items() if program.label(fid) == by_label
              for check, _, _ in checks if program.line(check) == row['guard_line']]
    for guard_fn, check in guards:
        origins = [(guard_fn, [(guard_fn, check)])]
        if row['route'] == 'mandatory_callback':
            ev = row['evidence']
            origins = []
            for fid, call, dest, src, target in program.external:
                if (src, target, program.line(call)) != (ev['subject'], ev['target'], ev['required_call_line']):
                    continue
                path = program.reachable(dest).get(guard_fn)
                if path is not None:
                    origins.append((fid, [(fid, call), *((f, s) for f, s, _ in path), (guard_fn, check)]))
        for origin, tail in origins:
            for entry in program.functions:
                if not program.public(entry):
                    continue
                if row['route'] == 'explicit_policy' and program.functions[entry]['name'] != row['evidence']['operation']:
                    continue
                path = program.reachable(entry).get(origin)
                if path is not None:
                    yield entry, [(f, s) for f, s, _ in path] + tail


def detect(packet):
    result = baseline.detect(packet)
    program = baseline.Program(packet['source'], packet['graph'])
    for row in result['evidence']:
        if row['verdict'] == 'excluded':
            continue
        continuations = []
        for entry, frames in paths_to_evidence(program, row):
            steps = summarize_path(program, frames)
            if not any(s.get('parameterized') or s.get('unresolved_definition') for s in steps):
                continue
            reached = steps[-1]['kind'] == 'site' and steps[-1]['line'] == row['guard_line']
            continuations.append(dict(entry=program.label(entry), structurally_reached_guard=reached,
                                      steps=steps))
        if continuations:
            row['conditional_paths'] = continuations
    return result


if __name__ == '__main__':
    print(json.dumps(detect(json.load(sys.stdin))))

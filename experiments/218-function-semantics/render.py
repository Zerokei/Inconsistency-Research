"""Render a bounded source-aligned view of a complete semantic IR packet."""

from collections import Counter
import json
import re
import textwrap


VISIBLE_ANCHORS = 14
GENERIC_EFFECTS = {'state_write', 'event', 'creation_intent', 'external_call', 'low_level_call'}


def one_line(value, limit=130):
    text = re.sub(r'\s+', ' ', str(value)).strip()
    return text if len(text) <= limit else text[:limit - 1] + '…'


def tree_value(value):
    if isinstance(value, list):
        return '[' + ', '.join(tree_value(item) for item in value) + ']'
    if isinstance(value, bool):
        return str(value).lower()
    if not isinstance(value, dict):
        return str(value)
    display = value.get('text') or value.get('name') or value.get('symbol')
    if display is not None:
        origins = value.get('origins', [])
        origin_text = ','.join(one_line(origin, 64) for origin in origins)
        return one_line(display) + (f' {{{origin_text}}}' if origin_text else '')
    if 'role' in value and 'basis' in value:
        return f"{value['role']} ({value['basis']})"
    return one_line(json.dumps(value, ensure_ascii=False, separators=(',', ':')))


def fields(row, names):
    rendered = []
    for name in names:
        value = row.get(name)
        if value in (None, [], {}):
            continue
        if name == 'conditions' and len(value) > 6:
            value = [*value[:6], f'… (+{len(value) - 6})']
        rendered.append(f'{name}={tree_value(value)}')
    return ' '.join(rendered)


def fence(language, contents):
    delim = '`' * max(3, 1 + max(map(len, re.findall(r'`+', contents)), default=0))
    return [f'{delim}{language}', contents, delim]


def position(evidence):
    start, end = evidence['start_line'], evidence['end_line']
    return f'L{start}' if start == end else f'L{start}–L{end}'


def excerpt(evidence, max_lines, max_chars):
    text = evidence['text']
    lines = text.splitlines(keepends=True)
    prefix = ''.join(lines[:max_lines])[:max_chars].rstrip('\n')
    return prefix, len(lines) > max_lines or len(text) > max_chars


def frame_label(frame):
    declaration = frame.get('declaration') or {}
    qualified = '.'.join(filter(None, (declaration.get('contract'), declaration.get('signature'))))
    arguments = fields(frame, ('parent', 'receiver', 'sender', 'execution_address', 'execution_contract',
                               'dispatch', 'arguments', 'conditions'))
    return ' '.join(filter(None, (str(frame['id']), frame['kind'], qualified, arguments)))


def semantic_label(category, row):
    if category == 'frame':
        return frame_label(row)
    names = {
        'effect': ('frame', 'confidence', 'operation', 'method', 'name', 'arguments', 'location', 'target', 'ledger', 'asset',
                   'family', 'operator', 'source', 'from', 'to', 'owner', 'spender', 'approved', 'role',
                   'account', 'recipient', 'beneficiary', 'amount', 'value', 'before', 'after', 'receiver',
                   'payer', 'token_id', 'quantity', 'third_argument', 'amount_or_token_id', 'vault',
                   'caller', 'assets', 'shares', 'share_receiver', 'delta', 'debit_amount', 'credit_amount',
                   'equal_delta_expression', 'supply_value', 'balance_value', 'selector', 'execution_address',
                   'argument_binding', 'calldata_layout_verified', 'basis_effects', 'conditions'),
        'condition': ('frame', 'predicate', 'holds', 'alternatives'),
    }
    details = {**row, **(row.get('semantic') or {})}
    return ' '.join(filter(None, (str(row['id']), row['kind'], fields(details, names[category]))))


def rank(category, row):
    depth = len(row['path']) - 1
    if category == 'effect':
        if row['kind'] not in GENERIC_EFFECTS:
            return 0, depth
        if row.get('ledger'):
            return 1, depth
        return 4, depth
    if category == 'condition':
        return (1 if depth <= 1 else 3), depth
    return (2 if depth <= 2 else 5), depth


def anchored_records(ir, evidence_sha):
    groups = {}
    for category, records, anchor in (
        ('effect', ir['effects'], 'evidence'),
        ('effect', ir['effects'], 'encoding_evidence'),
        ('condition', ir['conditions'], 'evidence'),
        ('frame', ir['frames'][1:], 'callsite'),
    ):
        for row in records:
            evidence = row.get(anchor)
            if not evidence or evidence['source_sha256'] != evidence_sha:
                continue
            key = evidence['start_byte'], evidence['end_byte']
            group = groups.setdefault(key, {'evidence': evidence, 'facts': []})
            label = semantic_label(category, row)
            if anchor == 'encoding_evidence':
                label += ' [encoding_evidence]'
            group['facts'].append((rank(category, row), label))
    for group in groups.values():
        group['facts'].sort(key=lambda fact: fact[0])
    return sorted(groups.values(), key=lambda group: (group['facts'][0][0], group['evidence']['start_byte']))


def markdown(packet, json_name):
    sample, source, ir = packet['sample'], packet['source'], packet['ir']
    target = sample['target']
    root = ir['frames'][0]
    qualified = f"{target['contract']}.{target['signature']}"
    title = f"{sample['id']:03} · {qualified}" if sample['id'] is not None else qualified
    lines = [
        f'# {title}', '',
        f"源码 `{source['path']}`", '',
        f"SHA-256 `{source['sha256']}` · solc `{packet['compiler']}`", '',
        f'[完整 IR JSON]({json_name})', '',
    ]
    if packet['registry_version'] is not None:
        lines.extend([f"registry_version `{packet['registry_version']}` · `{sample['case_id']}`", ''])

    evidence = root['declaration']['evidence']
    code, trimmed = excerpt(evidence, 100, 8000)
    lines.extend([f'## 入口 · {position(evidence)}', '', *fence('solidity', code), ''])
    if trimmed:
        lines.extend(['入口源码在此处节选，JSON 的入口声明证据保留完整文本。', ''])
    params = ', '.join(f"{p['id']} {p['type']} {p['name']}" for p in ir['parameters'])
    lines.extend([*fence('text', f'{frame_label(root)}\nparameters: {params or "[]"}'), ''])

    groups = anchored_records(ir, source['sha256'])
    keep = min(VISIBLE_ANCHORS, len(groups))
    lines.extend([
        '## 源码与 IR 对照', '',
        f"提取到 {len(ir['frames'])} 条调用帧、{len(ir['conditions'])} 条条件、{len(ir['effects'])} 条效果。"
        f'以下展示 {keep}/{len(groups)} 处源码位置，优先展示资产动作、账本写入和入口附近的条件。', '',
    ])
    for group in sorted(groups[:keep], key=lambda item: item['evidence']['start_byte']):
        evidence = group['evidence']
        code, trimmed = excerpt(evidence, 12, 1600)
        facts = '\n'.join(textwrap.fill(one_line(label, 600), width=112, subsequent_indent='  ',
                                       break_long_words=False, break_on_hyphens=False)
                          for _, label in group['facts'][:4])
        lines.extend([f'### {position(evidence)}', '', *fence('solidity', code), '', *fence('text', facts), ''])
        if trimmed or len(group['facts']) > 4:
            lines.extend(['本处为节选，完整条目见 JSON。', ''])

    limits = ir['bounds']
    count = Counter(str(u.get('reason', u.get('kind', 'unknown'))) for u in ir['unresolved'])
    lines.extend(['## 分析边界', '', f"触及展开预算 `{str(bool(limits['truncated'])).lower()}`。", ''])
    if count:
        lines.extend(f'- `{one_line(reason)}` × {num}' for reason, num in sorted(count.items()))
        lines.append('')
    return '\n'.join(lines)

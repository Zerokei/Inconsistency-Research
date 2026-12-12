"""Standalone presentations of a Q1 analysis. Rendering never reruns the solver."""

from __future__ import annotations

import html
import json
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from .graph import AuthorizationGraph
from .schema import And, Constraint, Eq, Flag, MoneyEdge, Neq, NodeKind, Not, Or, RejectedEvidence
from .solver import AnalysisReport, CustodyReleaseProof, EdgeAnalysis

__all__ = ["render_text", "render_mermaid", "render_svg", "render_html"]

_TITLE = "Q1 授权分析"
_BLUE, _GREEN, _RED, _GRAY = "#1D4ED8", "#15803D", "#DC2626", "#475569"
_NODES = {
    "caller": ("#DBEAFE", _BLUE),
    "reachable": ("#DCFCE7", _GREEN),
    "alarm": ("#FEE2E2", _RED),
    "user": ("#F1F5F9", _GRAY),
    "contract": ("#F1F5F9", _GRAY),
}
_STATUS = {"SAFE": _GREEN, "SUSPICIOUS": _RED, "PATH_INFEASIBLE": _GRAY}
# Stroke, label background and label text, respectively.
_INKS = {
    "money": (_BLUE, "#EFF6FF", _BLUE),
    "shield": (_BLUE, "#DCFCE7", _GREEN),
    "alarm": (_RED, "#FEE2E2", _RED),
    "auth": (_GREEN, "#DCFCE7", _GREEN),
    "rejected": (_GRAY, "#FEE2E2", "#991B1B"),
    "infeasible": (_GRAY, "#F1F5F9", _GRAY),
}


def _formula(clause: Constraint) -> str:
    match clause:
        case Eq(a, b):
            return f"{a} = {b}"
        case Neq(a, b):
            return f"{a} ≠ {b}"
        case Flag(name, expected):
            return name if expected else f"¬{name}"
        case Not(child):
            return f"¬({_formula(child)})"
        case And(parts):
            return "(" + _conjunction(parts) + ")" if parts else "⊤"
        case Or(parts):
            return "(" + " ∨ ".join(map(_formula, parts)) + ")" if parts else "⊥"
    raise TypeError(f"Unsupported constraint {clause!r}")


def _conjunction(clauses: Iterable[Constraint]) -> str:
    return " ∧ ".join(map(_formula, clauses)) or "⊤"


def _rejection(item: RejectedEvidence) -> str:
    context = [f"{k}={v}" for k, v in (
        ("subject", item.subject), ("grantee", item.meta.get("grantee")),
        ("asset", item.meta.get("asset")), ("edge", item.target_edge_id),
        ("source", item.source_ref),
    ) if v is not None]
    if item.guard:
        context.append("guard = " + _conjunction(item.guard))
    return " · ".join([f"✗ {item.code.value} [{item.rejection_id}]", item.message, *context])


def _money_description(edge: MoneyEdge) -> str:
    return f"{edge.edge_id} · {edge.src} → {edge.dst} · {edge.asset} ({edge.amount})"


def _details(graph: AuthorizationGraph, item: EdgeAnalysis) -> Iterable[str]:
    edge = graph.money_edges[item.edge_id]
    yield f"guard = {_conjunction(edge.guard)}"
    for proof in item.coverage_proof:
        when = _conjunction(proof.when)
        if proof.shield_id is None:
            yield f"{proof.rule} · when {when} · auth_chain = {' → '.join(proof.auth_chain) or '∅'}"
        else:
            shield = graph.edge_shields[proof.shield_id]
            line = f"🛡 {shield.kind.value} · {proof.rule} · when {when} · shield_id = {shield.shield_id}"
            if proof.counter_edge_path:
                line += f" · counter_edge_path = {' → '.join(proof.counter_edge_path)}"
            if isinstance(proof, CustodyReleaseProof):
                line += f" · delivery_edge_id = {proof.delivery_edge_id}"
            yield line
    if item.status == "EDGE_INFEASIBLE":
        yield "路径约束 Φ_p 与该边的 guard 无法同时满足。"
    witness = item.counterexample
    if witness is not None:
        yield "反例 partitions = " + " | ".join("{" + ", ".join(part) + "}" for part in witness.partitions)
        yield "flags = " + json.dumps(witness.flags, ensure_ascii=False, sort_keys=True)
        yield "reach = {" + ", ".join(witness.reach) + "}"
        yield "missing_reason = " + witness.missing_reason
        if not item.diagnostic_breaks:
            yield "diagnostic_breaks = ∅"
        for rejection in item.diagnostic_breaks:
            yield "diagnostic_breaks · " + _rejection(rejection)


def _heading(graph: AuthorizationGraph, item: EdgeAnalysis) -> str:
    symbol = {"SUSPICIOUS": "🚨 ", "COVERED_SHIELD": "🛡 "}.get(item.status, "")
    return f"{symbol}{item.status} · {_money_description(graph.money_edges[item.edge_id])}"


def _non_q1(graph: AuthorizationGraph, report: AnalysisReport) -> Iterable[str]:
    for item in report.non_q1_edges:
        yield f"{item.status} · {_money_description(graph.money_edges[item.edge_id])}"


def render_text(graph: AuthorizationGraph, report: AnalysisReport, *, title: str | None = None) -> str:
    """Return a Markdown-compatible diagnostic report."""
    lines = [f"# {title or _TITLE}", "", f"总判定 **{report.verdict}**", "", "## 节点与约束", ""]
    for kind in NodeKind:
        names = [n.node_id + (f" ({n.role_hint})" if n.role_hint else "")
                 for n in graph.nodes.values() if n.kind == kind]
        lines.append(f"- {kind.value} · {', '.join(names) or '∅'}")
    lines.extend(["", f"Φ_p = {_conjunction(graph.path_constraints)}", "", "## Q1 用户资金出边", ""])
    for item in report.checked_edges:
        lines.extend([f"### {_heading(graph, item)}", ""])
        lines.extend("- " + line for line in _details(graph, item))
        lines.append("")
    if not report.checked_edges:
        lines.extend(["无", ""])
    lines.extend(["## 非 Q1 合约出边", ""])
    lines.extend(["- " + s for s in _non_q1(graph, report)] or ["无"])
    lines.extend(["", "## 拒绝的授权证据", ""])
    lines.extend(["- " + _rejection(r) for r in graph.rejected_evidence] or ["无"])
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class _Link:
    src: str
    dst: str
    kind: str
    label: str
    ref: str
    annotation: bool = False


def _node_styles(graph: AuthorizationGraph, report: AnalysisReport) -> dict[str, str]:
    styles = {n.node_id: n.kind.value.lower() for n in graph.nodes.values()}
    for item in report.checked_edges:
        src = graph.money_edges[item.edge_id].src
        if item.status == "COVERED_REACH" and styles[src] == "user":
            styles[src] = "reachable"
        elif item.status == "SUSPICIOUS" and graph.nodes[src].kind == NodeKind.USER:
            styles[src] = "alarm"
    return styles


def _links(graph: AuthorizationGraph, report: AnalysisReport) -> Iterable[_Link]:
    for a in graph.auth_edges.values():
        yield _Link(a.grantee, a.owner, "auth", f"auth A1 ({a.asset})", a.edge_id)
    checked = {item.edge_id: item for item in report.checked_edges}
    for edge in graph.money_edges.values():
        item = checked.get(edge.edge_id)
        kind, prefix = "money", "money:"
        if item is not None:
            if item.status == "SUSPICIOUS":
                kind, prefix = "alarm", "🚨"
            elif item.status == "COVERED_SHIELD":
                modes = dict.fromkeys(p.rule for p in item.coverage_proof if p.shield_id is not None)
                kind, prefix = "shield", "🛡 " + " / ".join(modes) + ":"
            elif item.status == "EDGE_INFEASIBLE":
                kind, prefix = "infeasible", "EDGE_INFEASIBLE:"
        yield _Link(edge.src, edge.dst, kind, f"{prefix} {edge.asset} ({edge.amount})", edge.edge_id)
    for r in graph.rejected_evidence:
        grantee = r.meta.get("grantee")
        known_grantee = grantee if isinstance(grantee, str) and grantee in graph.nodes else None
        label = f"✗ {r.code.value}"
        if known_grantee is not None and r.subject in graph.nodes:
            yield _Link(known_grantee, r.subject, "rejected", label, r.rejection_id)
        else:
            anchor = r.subject if r.subject in graph.nodes else known_grantee
            if anchor is not None:
                yield _Link(anchor, anchor, "rejected", label, r.rejection_id, annotation=True)


def _single_line(value: str) -> str:
    return " ".join(value.splitlines())


def _mm_label(value: str) -> str:
    # Mermaid uses #NN; entities inside quoted labels. Encode grammar delimiters
    # and HTML metacharacters in one pass so input cannot introduce entities.
    return re.sub(r"""["'&<>#|\x60\\{}\[\]%;]""", lambda m: f"#{ord(m[0])};", _single_line(value))


def render_mermaid(graph: AuthorizationGraph, report: AnalysisReport, *, title: str | None = None) -> str:
    """Return a standalone Mermaid flowchart using generated, grammar-safe IDs."""
    lines = ["flowchart LR", f"  accTitle: {_mm_label(title or _TITLE)}", f"  accDescr: {report.verdict}"]
    ids = {key: f"n{i}" for i, key in enumerate(graph.nodes)}
    for key, style in _node_styles(graph, report).items():
        label = f'"{_mm_label(key)}"'
        shape = f"({label})" if style == "contract" else f"(({label}))"
        lines.append(f"  {ids[key]}{shape}:::{style}")
    for i, link in enumerate(_links(graph, report)):
        if link.annotation:
            lines.append(f'  {ids[link.src]} -.- note{i}["{_mm_label(link.label)}"]')
        else:
            arrow = "-.->" if link.kind in ("rejected", "infeasible") else "-->"
            lines.append(f'  {ids[link.src]} {arrow}|"{_mm_label(link.label)}"| {ids[link.dst]}')
        lines.append(f"  linkStyle {i} stroke:{_INKS[link.kind][0]},stroke-width:2px")
    for name, (fill, stroke) in _NODES.items():
        lines.append(f"  classDef {name} fill:{fill},stroke:{stroke},stroke-width:2px")
    return "\n".join(lines) + "\n"


def _escape(value: str) -> str:
    # XML 1.0 disallows these code points even as numeric entities.
    clean = re.sub(r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "�", value)
    return html.escape(clean, quote=True)


def _width(label: str, size: int) -> int:
    cells = sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1
                for c in _single_line(label) if not unicodedata.combining(c))
    return max(1, round(cells * size * 0.62))


def _text(x: float, y: float, label: str, *, size: int = 14, color: str = "#0F172A") -> str:
    return (f'<text x="{x:g}" y="{y:g}" fill="{color}" font-size="{size}" text-anchor="middle" '
            f'textLength="{_width(label, size)}" lengthAdjust="spacingAndGlyphs">'
            f'{_escape(_single_line(label))}</text>')


def _lanes(links: list[_Link], centers: dict[str, float]) -> list[int]:
    """Assign signed arc heights. Reserve the full span of each edge and pill."""
    pairs = defaultdict(list)
    for i, link in enumerate(links):
        pair = tuple(sorted((centers[link.src], centers[link.dst])))
        pairs[pair].append(i)
    occupied = defaultdict(list)
    lanes = [0] * len(links)
    # Short spans nest under long spans. Parallel edges share a midpoint,
    # appearing on opposite sides of the baseline at equal distances.
    for (a, b), indices in sorted(pairs.items(), key=lambda pair: pair[0][1] - pair[0][0]):
        midpoint = (a + b) / 2
        half = max(_width(links[i].label, 13) / 2 + 20 for i in indices)
        lo, hi = min(a - 8, midpoint - half), max(b + 8, midpoint + half)
        signs = (-1, 1) if len(indices) > 1 else (-1,)
        level = 1
        for start in range(0, len(indices), len(signs)):
            batch = indices[start:start + len(signs)]
            while any(lo <= right and left <= hi
                      for sign in signs for left, right in occupied[sign * level]):
                level += 1
            for sign, i in zip(signs, batch):
                lane = sign * level
                occupied[lane].append((lo, hi))
                lanes[i] = lane
            level += 1
    return lanes


def render_svg(graph: AuthorizationGraph, report: AnalysisReport, *, title: str | None = None) -> str:
    """Draw an XML SVG with collision-free label lanes and direction-specific arrowheads."""
    heading = title or _TITLE
    links = list(_links(graph, report))
    styles = _node_styles(graph, report)
    radius = max([26, *(_width(key, 15) / 2 + 12 for key in graph.nodes)])
    gap = 2 * radius + 70
    centers = {key: i * gap for i, key in enumerate(graph.nodes)}
    lanes = _lanes(links, centers)
    # Extend the canvas for labels that overhang the end nodes and for self-loops.
    left, right = -radius, max(centers.values(), default=0) + radius
    for link in links:
        mid = (centers[link.src] + centers[link.dst]) / 2
        half = max(radius + 18, _width(link.label, 13) / 2 + 12)
        left, right = min(left, mid - half), max(right, mid + half)
    width = max(360, right - left + 48, _width(heading, 21) + 48)
    centers = {k: x + (width - right - left) / 2 for k, x in centers.items()}
    baseline = 60 + radius + 38 * abs(min([0, *lanes]))
    footer = baseline + radius + 38 * max([0, *lanes]) + 30
    height = footer + 50
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="q1-title q1-desc" '
        f'width="{width:g}" height="{height:g}" viewBox="0 0 {width:g} {height:g}" font-family="ui-monospace, monospace">',
        f'<title id="q1-title">{_escape(heading)}</title>',
        f'<desc id="q1-desc">{report.verdict} · {len(report.checked_edges)} 条 Q1 出边</desc>',
        '<defs>',
    ]
    for name, (stroke, _, _) in _INKS.items():
        out.append(f'<marker id="arrow-{name}" viewBox="0 0 10 10" markerWidth="7" markerHeight="7" '
                   f'refX="10" refY="5" orient="auto"><path d="M0 0 L10 5 L0 10 Z" fill="{stroke}"/></marker>')
    out.extend(['</defs>', '<rect width="100%" height="100%" fill="white"/>',
                _text(width / 2, 31, heading, size=21)])
    labels = []
    for link, lane in zip(links, lanes):
        sign = 1 if lane > 0 else -1
        x1, x2 = centers[link.src], centers[link.dst]
        mid = (x1 + x2) / 2
        y = baseline + sign * radius + lane * 38
        # Contract ports sit on the horizontal side of the rounded rectangle.
        def port(key: str) -> float:
            if styles[key] == "contract":
                return baseline + sign * 20
            return baseline + sign * radius * (0.8 if link.src == link.dst else 1)

        y1, y2 = port(link.src), port(link.dst)
        if link.annotation:
            port_y = baseline + sign * (20 if styles[link.src] == "contract" else radius)
            path = f"M{x1:g} {port_y:g} L{x1:g} {y:g}"
        elif link.src == link.dst:
            dx = 0.6 * radius
            control = (4 * y - y1) / 3
            path = (f"M{x1 - dx:g} {y1:g} C{x1 - radius - 18:g} {control:g} "
                    f"{x1 + radius + 18:g} {control:g} {x1 + dx:g} {y1:g}")
        else:
            control = 2 * y - (y1 + y2) / 2
            path = f"M{x1:g} {y1:g} Q{mid:g} {control:g} {x2:g} {y2:g}"
        stroke, fill, ink = _INKS[link.kind]
        dash = ' stroke-dasharray="6 4"' if link.kind in ("rejected", "infeasible") else ""
        ref = _escape(link.ref)
        marker = "" if link.annotation else f' marker-end="url(#arrow-{link.kind})"'
        endpoints = link.src if link.annotation else f"{link.src} → {link.dst}"
        out.append(f'<path data-edge="{ref}" d="{path}" fill="none" stroke="{stroke}" stroke-width="2"'
                   f'{dash}{marker}><title>{ref} · {_escape(endpoints)}</title></path>')
        pill = _width(link.label, 13) + 18
        labels.append(f'<g data-label="{ref}"><rect x="{mid - pill/2:g}" y="{y - 12:g}" '
                      f'width="{pill}" height="24" rx="12" fill="{fill}"/>'
                      + _text(mid, y + 4, link.label, size=13, color=ink) + '</g>')
    out.extend(labels)
    for key, style in styles.items():
        x = centers[key]
        fill, ink = _NODES[style]
        out.append(f'<g data-node="{_escape(key)}" fill="{fill}" stroke="{ink}" stroke-width="2">')
        if style == "contract":
            out.append(f'<rect x="{x-radius:g}" y="{baseline-20:g}" width="{2*radius:g}" height="40" rx="8"/>')
        else:
            out.append(f'<circle cx="{x:g}" cy="{baseline:g}" r="{radius:g}"/>')
        out.extend(['<g stroke="none">', _text(x, baseline + 5, key, size=15, color=ink), '</g></g>'])
    out.extend([f'<rect x="16" y="{footer:g}" width="{width-32:g}" height="36" rx="8" fill="#F8FAFC"/>',
                _text(width / 2, footer + 24, report.verdict, size=17, color=_STATUS[report.verdict]), '</svg>'])
    return "\n".join(out)


def _html_list(items: Iterable[str]) -> str:
    body = "".join(f"<li>{_escape(line)}</li>" for line in items)
    return f"<ul>{body}</ul>" if body else "<p>无</p>"


def render_html(graph: AuthorizationGraph, report: AnalysisReport, *, title: str | None = None) -> str:
    """Return an offline HTML document with the SVG and the solver's evidence."""
    heading = _escape(title or _TITLE)
    cards = []
    for item in report.checked_edges:
        color = _RED if item.status == "SUSPICIOUS" else _GRAY if item.status == "EDGE_INFEASIBLE" else _GREEN
        cards.append(f'<article style="border-left-color:{color}"><h3>{_escape(_heading(graph, item))}</h3>'
                     + _html_list(_details(graph, item)) + "</article>")
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{heading}</title><style>
* {{box-sizing:border-box}} body {{font:16px/1.65 system-ui,sans-serif;color:#0f172a;background:#f8fafc;
max-width:76rem;margin:auto;padding:clamp(1rem,4vw,3rem);overflow-wrap:anywhere}}
h1,h2,h3 {{line-height:1.35}} h3 {{font-size:1rem;margin-top:0}}
figure,article {{margin:1rem 0;padding:1rem;background:white;border:1px solid #cbd5e1;border-radius:8px}}
figure {{overflow-x:auto}} svg {{display:block;margin:auto}} article {{border-left:4px solid}}
ul {{padding-left:1.5rem}} li+li {{margin-top:.35rem}}
</style></head><body><main><h1>{heading}</h1><p>总判定 <strong style="color:{_STATUS[report.verdict]}">{report.verdict}</strong></p>
<p>Φ_p = {_escape(_conjunction(graph.path_constraints))}</p>
<figure>{render_svg(graph, report, title=title)}</figure>
<h2>Q1 用户资金出边</h2>{''.join(cards) or '<p>无</p>'}
<h2>非 Q1 合约出边</h2>{_html_list(_non_q1(graph, report))}
<h2>拒绝的授权证据</h2>{_html_list(_rejection(r) for r in graph.rejected_evidence)}</main></body></html>"""

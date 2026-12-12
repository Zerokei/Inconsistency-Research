"""Public API for the hand-authored single-path Q1 authorization graph."""

from .graph import AuthorizationGraph
from .builder import Q1GraphBuilder
from .loader import CaseRunResult, build_from_case_dict, load_case_file, load_suite, parse_constraint, run_case_dict
from .render import render_html, render_mermaid, render_svg, render_text
from .schema import (
    And, AuthEdge, Constraint, EdgeShield, Eq, Flag, MoneyAction, MoneyEdge, Neq,
    Node, NodeKind, Not, Or, PersonAuthKind, RejectedEvidence, RejectionCode,
    ShieldKind, ShieldMode, asset_matches,
)
from .solver import AnalysisReport, Counterexample, CoverageProof, EdgeAnalysis, NonQ1Edge, analyze_q1
from .webapp import create_server, serve

__all__ = [
    "AuthorizationGraph", "Constraint", "Eq", "Neq", "Flag", "And", "Or", "Not",
    "Node", "NodeKind", "MoneyEdge", "MoneyAction", "AuthEdge", "PersonAuthKind",
    "EdgeShield", "ShieldKind", "ShieldMode", "RejectedEvidence", "RejectionCode",
    "asset_matches", "AnalysisReport", "Counterexample", "CoverageProof", "EdgeAnalysis",
    "NonQ1Edge", "analyze_q1",
    "Q1GraphBuilder", "parse_constraint", "build_from_case_dict", "load_case_file",
    "load_suite", "run_case_dict", "CaseRunResult", "render_text", "render_mermaid",
    "render_svg", "render_html", "create_server", "serve",
]

"""Command-line entry points for one Q1 case or a regression suite."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .loader import _suite_cases, load_case_file, load_suite, run_case_dict
from .render import render_html, render_mermaid, render_svg, render_text
from .webapp import serve


def _print_json(value):
    print(json.dumps(value, indent=2, ensure_ascii=False))


def _suite(args):
    cases = load_suite(args.path)
    index = load_case_file(args.verified_uses) if args.verified_uses else None
    results = [run_case_dict(case, verified_uses=index) for case in cases]
    passed = sum(r.passed_expectations for r in results)
    if args.json:
        _print_json({"total": len(results), "passed": passed, "cases": [r.to_dict() for r in results]})
    else:
        width = max([len("CASE"), *(len(r.case_id) for r in results)])
        print(f"{'CASE':<{width}}  {'EXPECTED':<16}  {'ACTUAL':<16}  CHECK")
        for case, result in zip(cases, results):
            expected = case.get("expected_verdict", "—")
            check = "PASS" if result.passed_expectations else "FAIL"
            print(f"{result.case_id:<{width}}  {expected:<16}  {result.report.verdict:<16}  {check}")
            for message in result.mismatches:
                print(f"  {message}")
        print(f"{passed}/{len(results)} passed")
    return int(args.strict and passed != len(results))


def _case(args):
    case = load_case_file(args.path)
    if "cases" in case:
        if not args.case_id:
            raise ValueError("--case-id is required when selecting from a suite")
        cases = _suite_cases(case)
        case = next((item for item in cases if item["case_id"] == args.case_id), {})
    if args.case_id and case.get("case_id") != args.case_id:
        raise ValueError(f"unknown case ID: {args.case_id}")
    index = load_case_file(args.verified_uses) if args.verified_uses else None
    result = run_case_dict(case, verified_uses=index)
    if args.format == "json":
        output = json.dumps(result.to_dict(), indent=2, ensure_ascii=False)
    else:
        renderer = {"text": render_text, "mermaid": render_mermaid,
                    "svg": render_svg, "html": render_html}[args.format]
        output = renderer(result.graph, result.report, title=case.get("title", result.case_id))
        if args.format == "text":
            check = "PASS" if result.passed_expectations else "FAIL"
            output += "\n".join(["", f"Expectations: {check}", *result.mismatches])
    if not output.endswith("\n"):
        output += "\n"
    if args.out is None:
        sys.stdout.write(output)
    else:
        args.out.write_text(output, encoding="utf-8")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="q1_graph")
    commands = parser.add_subparsers(dest="command", required=True)
    suite = commands.add_parser("suite", help="run a suite and check expectations")
    suite.add_argument("--strict", action="store_true", help="return 1 on expectation mismatch")
    case = commands.add_parser("case", help="show the graph and analysis for one case")
    case.add_argument("--case-id", help="select a case from a suite")
    case.add_argument("--out", type=Path, help="write the result to a UTF-8 file")
    formats = case.add_mutually_exclusive_group()
    formats.add_argument("--format", choices=("text", "json", "mermaid", "svg", "html"), default="text")
    formats.add_argument("--json", dest="format", action="store_const", const="json", help="alias for --format json")
    suite.add_argument("--json", action="store_true", help="print machine-readable results")
    for cmd in (suite, case):
        cmd.add_argument("path")
        cmd.add_argument("--verified-uses", type=Path, help="coordinator use-receipt index for the sealed scene")
    web = commands.add_parser("serve", help="start the local Q1 graph web interface")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8765)
    web.add_argument("--suite", type=Path, help="load cases from this suite")
    web.add_argument("--open", dest="open_browser", action="store_true", help="open the browser")
    args = parser.parse_args(argv)
    try:
        if args.command == "serve":
            serve(args.host, args.port, suite_path=args.suite, open_browser=args.open_browser)
            return 0
        return _suite(args) if args.command == "suite" else _case(args)
    except (KeyError, OSError, ValueError, TypeError) as exc:
        parser.exit(2, f"q1_graph: {exc}\n")

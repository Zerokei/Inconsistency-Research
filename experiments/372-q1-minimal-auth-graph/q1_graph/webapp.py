"""Local HTTP interface to the hand-authored Q1 case runner."""

from __future__ import annotations

import json
import webbrowser
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .loader import _suite_cases, load_case_file, run_case_dict
from .execution_context import prepare
from .report_views import assemble_views
from .loader import run_prepared
from .render import render_mermaid, render_svg, render_text
from .snippets import REPO_ROOT, build_source_view


EXPERIMENT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SUITE = EXPERIMENT_DIR / "cases" / "q1_suite.json"
GT_SUITE = EXPERIMENT_DIR / "cases" / "q1_gt_r412_v4.json"
INDEX_HTML = Path(__file__).resolve().parent / "static" / "index.html"
MAX_BODY_BYTES = 1024 * 1024


def _read_extracted_python(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    relative = Path(value)
    if relative.is_absolute() or relative.suffix != ".py":
        return None
    try:
        path = (REPO_ROOT / relative).resolve(strict=True)
        if path.is_relative_to(REPO_ROOT) and path.suffix == ".py" and path.is_file():
            return path.read_text(encoding="utf-8")
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def analyze_payload(payload: dict[str, Any], *, report_view=False) -> dict[str, Any]:
    """Analyze one editable case without altering the caller's facts."""
    if not isinstance(payload, dict):
        raise ValueError("expected a JSON object")
    case = {"case_id": "custom_case", "title": "自定义路径", **payload}
    for key in ("case_id", "title"):
        if not isinstance(case[key], str):
            raise ValueError(f"{key} must be a string")
    if not isinstance(case.get("expected_edge_statuses", {}), dict):
        raise ValueError("expected_edge_statuses must be a JSON object")
    if not isinstance(case.get("expected_rejection_codes", []), list):
        raise ValueError("expected_rejection_codes must be a JSON array")
    title = case["title"]
    facts = case.get("facts")
    if not isinstance(facts, list):
        raise ValueError("facts must be a JSON array")
    indices = case.pop("disabled_fact_indices", [])
    if not isinstance(indices, list) or any(
        type(i) is not int or not 0 <= i < len(facts) for i in indices
    ):
        raise ValueError("disabled_fact_indices must be an array of valid fact indices")
    disabled = set(indices)
    constraints = case.get("path_constraints", [])
    if not isinstance(constraints, list):
        raise ValueError("path_constraints must be a JSON array")
    indices = case.pop("disabled_constraint_indices", [])
    if not isinstance(indices, list) or any(
        type(i) is not int or not 0 <= i < len(constraints) for i in indices
    ):
        raise ValueError("disabled_constraint_indices must be an array of valid constraint indices")
    disabled_constraints = set(indices)
    case, context = prepare(case)
    if context:
        origins = context.ctx["compiled_origins"]
        origins["constraints"] = [o for i, o in enumerate(origins["constraints"])
                                  if i not in disabled_constraints]
    result = run_prepared({**case, "facts": [fact for i, fact in enumerate(case["facts"]) if i not in disabled],
                            "path_constraints": [c for i, c in enumerate(case.get("path_constraints", []))
                                                 if i not in disabled_constraints]}, context)
    graph, report = result.graph, result.report
    graph_data = graph.to_dict()
    if report_view and context is None:
        # Give legacy inputs a report frame without introducing new solver identities or constraints.
        instance = "S" if "S" in case.get("contracts", ["S"]) else "当前实例（未绑定）"
        graph_data["execution_context"] = {
            "frames": [{"id": "entry", "kind": "ENTRY", "code": instance, "storage": instance,
                        "sender": case.get("caller", "U"), "source_ref": "单帧输入的默认入口"}],
            "deployment": {}, "compiled_origins": {"items": {}, "shields": {}, "constraints": []},
        }
    return {
        "ok": True, "case_id": result.case_id, "title": title,
        "graph": graph_data, "report": report.to_dict(),
        "expectations": {"passed": result.passed_expectations, "mismatches": list(result.mismatches)},
        "svg": render_svg(graph, report, title=title),
        "mermaid": render_mermaid(graph, report, title=title),
        "text": render_text(graph, report, title=title),
        "source_view": build_source_view(case, graph, report, disabled_fact_indices=disabled,
                                         disabled_constraint_indices=disabled_constraints),
        "extracted_python": _read_extracted_python(case.get("extracted_script")),
    }


def build_suite_payload(suite_path: Path) -> dict[str, Any]:
    path = Path(suite_path).resolve()
    data = load_case_file(path)
    rows = []
    groups = {case_id: group for group in data.get("case_groups", [])
              for case_id in group["case_ids"]}
    for case in _suite_cases(data):
        extraction_status = case.get("extraction_status", "completed")
        group = groups.get(case["case_id"], {})
        partial = (extraction_status == "incomplete" and group.get("show_partial_graph") is True
                   and isinstance(case.get("execution_context"), dict) and isinstance(case.get("facts"), list))
        if extraction_status == "incomplete" and not partial:
            verdict, passed, checked = "INCOMPLETE", False, ()
        else:
            result = run_case_dict(case)
            verdict = result.report.verdict
            passed = None if partial and "expected_verdict" not in case else result.passed_expectations
            checked = result.report.checked_edges
        display = group.get("display_expectations", {}).get(case["case_id"])
        title = case.get("title", case["case_id"])
        if group.get("project"):
            title = f"{case['case_id']} · {group['project']} · {title}"
        rows.append({
            "case_id": case["case_id"], "title": title,
            "category": case.get("category", group.get("label", "")), "notes": case.get("notes", ""),
            **({"partial_graph": True} if partial else {}),
            **({"display_expectation": display} if display else {}),
            "verdict": verdict, "expected_verdict": case.get("expected_verdict"),
            "passed_expectations": passed, "edge_count": len(checked),
            "suspicious_count": sum(edge.status == "SUSPICIOUS" for edge in checked),
            "extraction_status": extraction_status,
            **{key: case[key] for key in ("project", "ref_id", "extracted_script") if key in case},
            "case": case,
        })
    display_path = path.relative_to(EXPERIMENT_DIR) if path.is_relative_to(EXPERIMENT_DIR) else path
    return {"ok": True, "suite_path": str(display_path), "schema_version": data.get("schema_version"),
            "cases": rows, **{key: data[key] for key in ("suite_id", "title", "summary", "by_group", "case_groups", "report_runs")
                              if key in data}}


def get_templates_payload() -> dict[str, Any]:
    quixotic = ("datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6"
                "-01-report/buggy/MainContractFlattened.sol")
    anyswap = "datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report"
    router = f"{anyswap}/buggy/MainContractFlattened.sol"
    token = f"{anyswap}/fixed/AnyswapV6ERC20.sol"

    def template(case_id, name, description, users, facts, constraints=(), source_refs=()):
        case = {"case_id": case_id, "title": name, "caller": "U", "contracts": ["S"],
                "users": users, "path_constraints": list(constraints), "facts": facts}
        if source_refs:
            case["source_refs"] = list(source_refs)
        return {"id": case_id, "name": name, "description": description, "case": case}

    return {"ok": True, "templates": [
        template("empty", "空白路径", "从调用者 U 和合约 S 开始添加事实。", [], []),
        template("quixotic_erc20_demo", "Quixotic 双向交易",
                 "卖方签名绑定 NFT 和售价。源码将款项分给版税、平台和卖方，模板用一条 payment 边表示结算。",
                 ["seller", "buyer"], [
                     {"kind": "signature", "signer": "seller", "signed_assets": ["NFT(C, id)"],
                      "signed_price_asset": "ERC20", "signed_price_amount": "price",
                      "signed_payee": "seller", "source_ref": f"{quixotic}:1649-1650"},
                     {"kind": "allowance_spend", "owner": "buyer", "spender": "S",
                      "asset": "ERC20", "amount": "price", "source_ref": f"{quixotic}:1973-1976"},
                     {"kind": "nft_transfer_from", "edge_id": "delivery", "src": "seller",
                      "dst": "buyer", "collection": "C", "token_id": "id", "source_ref": f"{quixotic}:2134"},
                     {"kind": "transfer_from", "edge_id": "payment", "src": "buyer",
                      "dst": "seller", "asset": "ERC20", "amount": "price", "source_ref": f"{quixotic}:1943-1958"},
                 ], [{"op": "neq", "lhs": "seller", "rhs": "U"}],
                 [f"{quixotic}:{span}" for span in ("1610-1659", "1962-1970", "2125-2129", "2125-2134")]),
        template("anyswap_permit_demo", "Anyswap 外部 permit",
                 "外部代币的 permit 指定路由合约为 spender，下一行向 path[0] 转账。模板将合约角色简化为 S。",
                 ["from"], [
                     {"kind": "external_permit", "owner": "from", "spender": "S",
                      "asset": "ERC20", "amount": "amt", "source_ref": f"{router}:496"},
                     {"kind": "transfer_from", "edge_id": "debit", "src": "from", "dst": "S",
                      "asset": "ERC20", "amount": "amt", "source_ref": f"{router}:497"},
                 ], source_refs=[f"{router}:483-510"]),
        template("erc20_transfer_from_demo", "ERC20 条件额度",
                 "from 与 U 不同时消耗 allowance[from][U]，两条分支均可检查。",
                 ["from", "to"], [
                     {"kind": "allowance_spend", "owner": "from", "spender": "U",
                      "asset": "ERC20", "amount": "amt",
                      "guard": [{"op": "neq", "lhs": "from", "rhs": "U"}], "source_ref": f"{token}:513-521"},
                     {"kind": "transfer_from", "edge_id": "debit", "src": "from", "dst": "to",
                      "asset": "ERC20", "amount": "amt", "source_ref": f"{token}:524-529"},
                 ], source_refs=[f"{token}:511-529"]),
    ]}


class _Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, suite_path: Path, report_catalog=None, **kwargs):
        self.suite_path = suite_path
        self.report_catalog = report_catalog
        super().__init__(*args, **kwargs)

    def _send(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, data):
        self._send(status, "application/json; charset=utf-8", json.dumps(data).encode("utf-8"))

    def _error(self, status, message):
        self._json(status, {"ok": False, "error": str(message)})

    def do_GET(self):
        path = self.path.partition("?")[0]
        if path in ("/", "/index.html"):
            try:
                html = INDEX_HTML.read_bytes()
            except FileNotFoundError:
                self._error(HTTPStatus.SERVICE_UNAVAILABLE, "前端文件 static/index.html 尚未就绪")
            else:
                self._send(HTTPStatus.OK, "text/html; charset=utf-8", html)
        elif path == "/api/suite":
            query = self.path.partition("?")[2]
            try:
                if "scope=all" in query.split("&") and self.suite_path == DEFAULT_SUITE and GT_SUITE.exists():
                    gt_data = build_suite_payload(GT_SUITE)
                    reg_data = build_suite_payload(self.suite_path)
                    data = {
                        **reg_data,
                        "suite_path": f"{gt_data['suite_path']} + {reg_data['suite_path']}",
                        "cases": [*gt_data["cases"], *reg_data["cases"]],
                    }
                else:
                    data = build_suite_payload(self.suite_path)
                if self.report_catalog and "views=1" in query.split("&"):
                    catalog = self.report_catalog(data)
                    data["report_views"] = assemble_views(catalog["runs"], catalog["excluded"],
                                                          {row["case_id"] for row in data["cases"]})
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                self._error(HTTPStatus.INTERNAL_SERVER_ERROR, exc)
            else:
                self._json(HTTPStatus.OK, data)
        elif path == "/api/templates":
            self._json(HTTPStatus.OK, get_templates_payload())
        else:
            self._error(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    def do_POST(self):
        if self.path.partition("?")[0] != "/api/analyze":
            self._error(HTTPStatus.NOT_FOUND, "Unknown endpoint")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0:
                raise ValueError("Content-Length must be nonnegative")
            if length > MAX_BODY_BYTES:
                self._error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "请求体超过 1 MiB")
                return
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("Incomplete request body")
            payload = json.loads(raw.decode("utf-8"), parse_constant=_invalid_constant)
            data = analyze_payload(payload, report_view="views=1" in self.path.partition("?")[2].split("&"))
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
            self._error(HTTPStatus.BAD_REQUEST, exc)
        else:
            self._json(HTTPStatus.OK, data)


def _invalid_constant(token):
    raise ValueError(f"Invalid JSON constant: {token}")


def create_server(host: str = "127.0.0.1", port: int = 8765, *,
                  suite_path: str | Path | None = None) -> ThreadingHTTPServer:
    path = DEFAULT_SUITE if suite_path is None else Path(suite_path).resolve()
    return ThreadingHTTPServer((host, port), partial(_Handler, suite_path=path))


def serve(host: str = "127.0.0.1", port: int = 8765, *, suite_path: str | Path | None = None,
          open_browser: bool = False) -> None:
    with create_server(host, port, suite_path=suite_path) as server:
        url = f"http://{host or '127.0.0.1'}:{server.server_port}"
        print(f"Q1 授权图 · {url}（按 Ctrl-C 退出）", flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

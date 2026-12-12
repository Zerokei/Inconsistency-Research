import json
import re
import subprocess
from collections import Counter
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from xml.etree import ElementTree

import pytest

from q1_graph import cli, create_server, webapp
from q1_graph.webapp import DEFAULT_SUITE, analyze_payload, build_suite_payload, get_templates_payload


@pytest.fixture
def templates():
    data = get_templates_payload()
    assert data["ok"] is True
    return {item["id"]: item["case"] for item in data["templates"]}


def test_analyze_returns_all_views_and_leaves_original_unchanged():
    case = {"facts": []}
    data = analyze_payload(case)
    assert case == {"facts": []}
    assert data["ok"] is True
    assert (data["case_id"], data["title"]) == ("custom_case", "自定义路径")
    assert data["report"] == {"verdict": "SAFE", "checked_edges": [], "non_q1_edges": []}
    assert data["expectations"] == {"passed": True, "mismatches": []}
    assert {node["node_id"] for node in data["graph"]["nodes"]} == {"U", "S"}
    assert ElementTree.fromstring(data["svg"]).tag == "{http://www.w3.org/2000/svg}svg"
    assert data["mermaid"].startswith("flowchart")
    assert "自定义路径" in data["text"] and "SAFE" in data["text"]


def test_expected_verdict_cannot_override_actual_analysis():
    data = analyze_payload({"facts": [], "expected_verdict": "SUSPICIOUS"})
    assert data["report"]["verdict"] == "SAFE"
    assert data["expectations"]["passed"] is False
    assert "expected SUSPICIOUS, got SAFE" in data["expectations"]["mismatches"][0]


@pytest.mark.parametrize(("payload", "error"), [
    ([], "JSON object"), ({"facts": {}}, "JSON array"),
    ({"facts": [{"kind": "imaginary"}]}, "unknown fact kind"),
    ({"facts": [], "expected_edge_statuses": []}, "JSON object"),
])
def test_analyze_rejects_invalid_input(payload, error):
    with pytest.raises(ValueError, match=error):
        analyze_payload(payload)


def test_default_suite_contains_raw_cases_and_verified_results():
    expected = json.loads(DEFAULT_SUITE.read_text(encoding="utf-8"))
    data = build_suite_payload(DEFAULT_SUITE)
    assert data["ok"] is True
    assert data["suite_path"] == "cases/q1_suite.json"
    assert data["schema_version"] == "q1-case-suite/v1"
    rows = data["cases"]
    assert len(rows) == 23
    assert [row["case"] for row in rows] == expected["cases"]
    assert all(row["passed_expectations"] and row["expected_verdict"] == row["verdict"]
               for row in rows)
    for row in rows:
        checked = analyze_payload(row["case"])["report"]["checked_edges"]
        assert row["edge_count"] == len(checked)
        assert row["suspicious_count"] == sum(edge["status"] == "SUSPICIOUS" for edge in checked)


def test_configured_suite_supplies_its_own_version_and_path(tmp_path):
    path = tmp_path / "suite.json"
    path.write_text(json.dumps({"schema_version": "test/v2", "cases": [{"case_id": "x", "facts": []}]}))
    data = build_suite_payload(path)
    assert data["suite_path"] == str(path)
    assert data["schema_version"] == "test/v2"
    assert data["cases"][0]["expected_verdict"] is None
    assert data["cases"][0]["extraction_status"] == "completed"
    assert "summary" not in data


def test_blind_suite_metadata_verdicts_and_original_script():
    experiment = webapp.EXPERIMENT_DIR.parent / "373-q1-blind-astra-eval"
    path = experiment / "results" / "blind_suite.json"
    expected = json.loads(path.read_text(encoding="utf-8"))
    data = build_suite_payload(path)
    for key in ("suite_id", "title", "summary", "by_group"):
        assert data[key] == expected[key]
    rows = data["cases"]
    assert len(rows) == 48
    assert Counter(row["category"] for row in rows) == {
        "q1_gt_buggy": 28, "q1_gt_fixed": 8, "standard_protocol": 12,
    }
    assert {row["case_id"] for row in rows if not row["passed_expectations"]} == {
        "C16", "C21", "C29", "C48",
    }
    case = next(row for row in rows if row["case_id"] == "C15")
    for key in ("project", "ref_id", "extraction_status", "extracted_script"):
        assert case[key] == case["case"][key]
    script = (experiment / "extracted" / "C15.py").read_text(encoding="utf-8")
    assert script and analyze_payload(case["case"])["extracted_python"] == script
    invalid = {**case["case"], "extracted_script": "../../etc/passwd"}
    assert analyze_payload(invalid)["extracted_python"] is None


def test_extracted_script_stays_within_repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(webapp, "REPO_ROOT", root)
    outside = tmp_path / "outside.py"
    outside.write_text("outside", encoding="utf-8")
    (root / "link.py").symlink_to(outside)
    (root / "inside.py").write_text("inside", encoding="utf-8")
    (root / "data.txt").write_text("data", encoding="utf-8")
    for value in ("../outside.py", "link.py", str(root / "inside.py"), "data.txt", "missing.py", None):
        assert analyze_payload({"facts": [], "extracted_script": value})["extracted_python"] is None


def test_incomplete_extraction_does_not_require_valid_facts(tmp_path):
    case = {"case_id": "unfinished", "extraction_status": "incomplete", "facts": None}
    path = tmp_path / "suite.json"
    path.write_text(json.dumps({"cases": [case]}), encoding="utf-8")
    row, = build_suite_payload(path)["cases"]
    assert row["case"] == case
    assert row["verdict"] == "INCOMPLETE"
    assert row["passed_expectations"] is False
    assert row["edge_count"] == row["suspicious_count"] == 0


def test_frontend_inline_javascript_is_valid_and_local():
    html = webapp.INDEX_HTML.read_text(encoding="utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.DOTALL)
    assert len(scripts) == html.count("<script") == 1
    subprocess.run(["node", "--check"], input=scripts[0], text=True, check=True)
    assert "default-src 'none'" in html and "connect-src 'self'" in html
    assert not re.search(r"""(?:https?:)?//[\w.-]+\.[A-Za-z]{2,}""",
                         html.replace("http://www.w3.org/2000/svg", ""))


def test_frontend_source_modes_and_stable_constraint_payload():
    html = webapp.INDEX_HTML.read_text(encoding="utf-8")
    tabs = re.search(r'<div id="contextTabs"[^>]*>(.*?)</div>', html, re.DOTALL)[1]
    assert re.findall(r'<button data-mode="([^"]+)"[^>]*>([^<]+)</button>', tabs) == [
        ("formal", "形式化依据"), ("functions", "完整函数")]
    assert 'data-view="sourceView" aria-pressed="true">源码</button>' in html
    assert 'view.views_v2' in html
    assert all(field in html for field in (
        'formal.groups', 'formal.unlocated_evidence_ids', 'in_block_comment_start',
        'line.constraint_indices', 'line.call_targets', 'fn.parent_calls',
        'functions.external_boundaries', 'functions.unresolved_calls'))
    payload = re.search(r"function effectiveCase\(\) \{(.*?)\n\}", html, re.DOTALL)[1]
    assert '...state.draft' in payload
    assert 'disabled_constraint_indices:[...state.disabled.path_constraints]' in payload
    assert '.filter(' not in payload


def test_all_templates_can_be_analyzed(templates):
    assert set(templates) == {"empty", "quixotic_erc20_demo", "anyswap_permit_demo",
                              "erc20_transfer_from_demo"}
    assert all(analyze_payload(case)["ok"] for case in templates.values())
    assert templates["empty"]["facts"] == []


def test_quixotic_shield_and_counterexample(templates):
    case = templates["quixotic_erc20_demo"]
    report = analyze_payload(case)["report"]
    edges = {e["edge_id"]: e for e in report["checked_edges"]}
    assert report["verdict"] == "SUSPICIOUS"
    assert edges["delivery"]["status"] == "COVERED_SHIELD"
    assert edges["delivery"]["coverage_proof"][0]["counter_edge_path"] == ["payment"]
    assert edges["payment"]["status"] == "SUSPICIOUS"
    assert "buyer" not in edges["payment"]["counterexample"]["reach"]
    case["path_constraints"].append({"op": "eq", "lhs": "buyer", "rhs": "U"})
    assert analyze_payload(case)["report"]["verdict"] == "SAFE"


def test_external_permit_is_reported_per_edge(templates):
    report = analyze_payload(templates["anyswap_permit_demo"])["report"]
    edge, = report["checked_edges"]
    assert report["verdict"] == edge["status"] == "SUSPICIOUS"
    assert "HARD_RED_LINE_EXTERNAL_PERMIT" in {item["code"] for item in edge["diagnostic_breaks"]}


def test_conditional_allowance_covers_both_branches(templates):
    report = analyze_payload(templates["erc20_transfer_from_demo"])["report"]
    assert report["verdict"] == "SAFE"
    edge, = report["checked_edges"]
    assert {proof["rule"] for proof in edge["coverage_proof"]} == {"R0", "R1"}


def test_cli_serve_passes_options(tmp_path, monkeypatch):
    path = tmp_path / "cases.json"
    calls = []
    monkeypatch.setattr(cli, "serve", lambda *args, **kwargs: calls.append((args, kwargs)))
    assert cli.main(["serve", "--host", "localhost", "--port", "0", "--suite", str(path), "--open"]) == 0
    assert calls == [(("localhost", 0), {"suite_path": path, "open_browser": True})]


def test_http_endpoints_and_shutdown():
    opener = build_opener(ProxyHandler({}))
    with create_server("127.0.0.1", 0) as server:
        address = server.server_address
        base = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        try:
            for path in ("/", "/index.html"):
                if webapp.INDEX_HTML.is_file():
                    with opener.open(base + path, timeout=5) as response:
                        assert response.status == 200
                        assert response.headers["Content-Type"] == "text/html; charset=utf-8"
                        assert b"<html" in response.read().lower()
                else:
                    with pytest.raises(HTTPError) as error:
                        opener.open(base + path, timeout=5)
                    with error.value as response:
                        assert response.code == 503
                        assert "index.html" in json.load(response)["error"]
            for path, expected in (("/api/suite", build_suite_payload(DEFAULT_SUITE)),
                                   ("/api/templates", get_templates_payload())):
                with opener.open(base + path, timeout=5) as response:
                    assert response.status == 200
                    assert response.headers["Content-Type"] == "application/json; charset=utf-8"
                    assert json.load(response) == expected
            url = base + "/api/analyze"
            case = get_templates_payload()["templates"][1]["case"]
            request = Request(url, json.dumps(case).encode(), {"Content-Type": "application/json"})
            with opener.open(request, timeout=5) as response:
                assert response.status == 200
                assert json.load(response) == analyze_payload(case)
            for raw in (b"{", b"\xff", b"[]", b'{"facts":[{"kind":"unknown"}]}', b'{"facts":{}}'):
                with pytest.raises(HTTPError) as error:
                    opener.open(url, data=raw, timeout=5)
                with error.value as response:
                    assert response.code == 400
                    problem = json.load(response)
                    assert problem["ok"] is False and problem["error"]
        finally:
            server.shutdown()
            thread.join(timeout=5)
        assert not thread.is_alive()
    # Rebinding the same port after server_close verifies that the listener was released.
    with create_server(*address) as replacement:
        assert replacement.server_address == address


def test_constraint_switch_changes_solver_and_preserves_evidence_indices():
    ref = "datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol:1862"
    constraints = [{"op": "flag", "name": "q", "source_ref": ref},
                   {"op": "flag", "name": "q", "expected": False, "source_ref": ref}]
    payload = {"facts": [], "path_constraints": constraints}
    assert analyze_payload(payload)["report"]["verdict"] == "PATH_INFEASIBLE"
    switched = analyze_payload({**payload, "disabled_constraint_indices": [0]})
    assert switched["report"]["verdict"] == "SAFE"
    view = switched["source_view"]["views_v2"]
    assert [(e["index"], e["status"], e["enabled"]) for e in view["evidence"]] == [
        (0, "DISABLED", False), (1, "ENABLED", True)]
    rows = view["formal"]["groups"][0]["windows"][0]["lines"]
    assert next(row for row in rows if row["line_no"] == 1862)["constraint_indices"] == [0, 1]
    assert len(payload["path_constraints"]) == 2


@pytest.mark.parametrize("indices", [[-1], [1], [False], ["0"], None, {}])
def test_invalid_constraint_switch_is_http_bad_request(indices):
    from io import BytesIO

    body = json.dumps({"facts": [], "path_constraints": [{"op": "flag", "name": "q"}],
                       "disabled_constraint_indices": indices}).encode()
    handler = object.__new__(webapp._Handler)
    handler.rfile = BytesIO(b"POST /api/analyze HTTP/1.0\r\nContent-Length: " +
                            str(len(body)).encode() + b"\r\n\r\n" + body)
    handler.wfile = BytesIO()
    handler.client_address = ("127.0.0.1", 0)
    handler.handle_one_request()
    head, raw = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
    assert b"400 Bad Request" in head
    assert "disabled_constraint_indices" in json.loads(raw)["error"]

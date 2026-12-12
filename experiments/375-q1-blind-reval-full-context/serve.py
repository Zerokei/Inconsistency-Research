"""Serve experiment 375 with the shared Q1 card and detail views."""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

from q1_graph import webapp
from q1_graph.report_views import default_catalog, read
from q1_graph.sol_context import Scene, Views

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SUITE = HERE / "results/combined_suite.json"


def include_evidence_functions(response):
    """A frame may cite the caller's call site while a fact cites the callee's body."""
    view = response["source_view"]["views_v2"]
    evidence = view["evidence"]
    files = sorted({loc["file"] for item in evidence for loc in item["locations"]})
    scene = Scene({"source_files": files, "facts": []}, ROOT)
    views = Views(scene, evidence)
    full = view["functions"]
    present = {node["fn_id"] for node in full["nodes"]}
    for fn, reasons in views.seeds.items():
        if fn.fn_id in present:
            continue
        full["nodes"].append({
            "fn_id": fn.fn_id, "file": fn.src.file, "rel_path": fn.src.file, "owner": fn.owner,
            "kind": fn.kind, "name": fn.name, "signature": fn.signature, "start_line": fn.start_line,
            "end_line": fn.end_line, "range_label": f"L{fn.start_line}–L{fn.end_line}",
            "modifiers_used": fn.modifiers_used, "dispatch_kind": "证据所在函数", "depth": 0,
            "expanded_by_default": True, "reasons": reasons, "collapsed_reason": None,
            "parent_calls": [], "calls": [], "lines": [
                dict(views.line(fn.src, n, fn), call_targets=[]) for n in range(fn.start_line, fn.end_line + 1)
            ],
        })
        full["stats"]["expanded_count"] += 1
    full["stats"]["total_functions"] = len(full["nodes"])
    view["formal"] = views.formal(full["nodes"], response["source_view"])


class Handler(webapp._Handler):
    def _json(self, status, data):
        if status == 200 and self.path.partition("?")[0] == "/api/analyze" and data.get("case_id", "").startswith("r2_b0"):
            include_evidence_functions(data)
        super()._json(status, data)


def create_server(port, suite_path=SUITE, catalog_path=None):
    def catalog(suite):
        return read(catalog_path) if catalog_path else default_catalog(suite, HERE.parent)

    return ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, suite_path=suite_path, report_catalog=catalog))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--suite", type=Path, default=SUITE, help="聚合的路径模型文件")
    parser.add_argument("--catalog", type=Path, help="展示清单，含按时间排序的 runs 和 excluded")
    args = parser.parse_args()
    with create_server(args.port, args.suite, args.catalog) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()

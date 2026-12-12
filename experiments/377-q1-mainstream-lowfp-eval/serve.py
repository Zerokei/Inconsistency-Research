"""Serve the 59-case catalog with the four frozen snapshots and the new holdout."""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import runpy
import sys

import r2_view
from replay import HERE, RESULTS, read, sha, write

PREVIOUS = HERE.parent / "376-q1-unified-blind-eval"
sys.path.insert(0, str(PREVIOUS))
import report as previous_report

previous_server = runpy.run_path(str(PREVIOUS / "serve.py"))
OLD_CATALOG = PREVIOUS / "results/report_catalog.json"
R1_CATALOG = RESULTS / "report_catalog.json"
CATALOG = r2_view.OUT / "report_catalog.json"


def make_catalog():
    summary = read(RESULTS / "eval_summary.json")
    entries = []
    for r in summary["packages"]:
        key = r["package"]
        paths = []
        for p in r["paths"]:
            pid = p["id"]
            note = "原件标记 " + p["extraction_status"] + "；已编码 Q1 边 " + str(len(p["checked_edges"]))
            if p["verdict"] == "SUSPICIOUS":
                note += "。" + summary["adjudication"][key]["finding"]
            paths.append(dict(id=key + "__" + pid, sample=key, run="377", group="standard_protocol",
                              title=r["title"], branch=pid.removeprefix(key + "_").replace("_", " · "),
                              actual=p["verdict"], expected=None, match=None,
                              note=note))
        entries.append(dict(id=key, sample=key, package=key, model="gpt-6.2-astra", run="377",
                            group="standard_protocol", title=r["title"], paths=paths, actual=r["verdict"],
                            expected="SAFE", match=r["verdict"] == "SAFE", model_sha256=r["model_sha256"]))
    incomplete = summary["extraction_counts"].get("incomplete", 0)
    note = f"377 原件中 {incomplete} 条路径标记为抽取未完成，判定覆盖已编码边。"
    return dict(previous_catalog=str(OLD_CATALOG.relative_to(HERE.parents[1])),
                previous_catalog_sha256=sha(OLD_CATALOG), eval_summary_sha256=sha(RESULTS / "eval_summary.json"),
                snapshot=dict(label="Exp 377 快照 · 12 个入口 / 57 条路径", unit="案例", note=note, cases=entries))


def build_response(catalog):
    if catalog.get("round") == "377-R2":
        return r2_view.extend(build_response(read(R1_CATALOG)), catalog, previous_report.present)
    if sha(OLD_CATALOG) != catalog["previous_catalog_sha256"] or sha(RESULTS / "eval_summary.json") != catalog["eval_summary_sha256"]:
        raise ValueError("Catalog fingerprint mismatch")
    data = previous_report.build_response(read(OLD_CATALOG))
    views = data["report_views"]
    raw = {}
    snapshot = catalog["snapshot"]
    for entry in snapshot["cases"]:
        key = entry["id"]
        file = HERE / "models" / (key + "_paths.json")
        if sha(file) != entry["model_sha256"]:
            raise ValueError(file)
        for case, path in zip(read(file)["cases"], entry["paths"], strict=True):
            web_id = path["id"]
            if web_id != key + "__" + case["case_id"]:
                raise ValueError(web_id)
            raw[web_id] = case
            data["cases"].append(dict(case_id=web_id, title=entry["title"], category=entry["group"],
                                      case=previous_report.present(case, HERE / "inputs" / key, web_id),
                                      extraction_status=case["extraction_status"], partial_graph=case["extraction_status"] != "completed",
                                      verdict=path["actual"], passed_expectations=None))
    data["case_groups"].append({"original_cases": raw})
    views["latest"]["cases"] = views["latest"]["cases"] + snapshot["cases"]
    views["377"] = snapshot
    return data


class Handler(previous_server["Handler"]):
    def do_GET(self):
        prefix = "/api/r2-original/"
        if self.path.startswith(prefix):
            cid = self.path[len(prefix):]
            if cid not in self.server.reviewed_pages:
                return self._error(404, "Unknown R2 path")
            return self._send(200, "application/json; charset=utf-8", self.server.reviewed_pages[cid])
        if self.path.partition("?")[0] in ("/", "/index.html"):
            html = previous_report.webapp.INDEX_HTML.read_bytes()
            script = (PREVIOUS / "report.js").read_bytes()
            menu = b"['latest','376'].includes(state.view)"
            boot = b"\nboot();\n"
            if script.count(menu) != 1 or html.count(boot) != 1:
                raise ValueError("Historical case menu changed")
            script = script.replace(menu, b"['latest','376','377','377r2'].includes(state.view)")
            script += b"""
const priorSelectView377 = selectView;
selectView = function(key) {
  priorSelectView377(key);
  if (key === '377' || key === '377r2' || key === 'latest') {
    $('overview').append(el('span',(key === '377' ? state.views['377'] : (state.views['377r2'] || state.views['377'])).note));
  }
};
"""
            script += (HERE / "report_r2.js").read_bytes()
            self._send(200, "text/html; charset=utf-8", html.replace(boot, b"\n" + script + boot))
        else:
            super().do_GET()


def create_server(port, catalog_path=CATALOG):
    response = build_response(read(catalog_path))
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, suite_path=catalog_path))
    originals = response["case_groups"][-1].get("original_cases", {}) if "377r2" in response["report_views"] else {}
    server.reviewed_pages = {}
    if originals:
        index = read(r2_view.OUT / "verified_uses.json")
        for row in response["cases"]:
            cid = row["case_id"]
            if cid not in originals:
                continue
            page = r2_view.reviewed_payload(cid, originals[cid], row["case"], index)
            if page["report"]["verdict"] != row["verdict"]:
                raise ValueError(f"Archived verdict differs from live solver for {cid}")
            page["reviewed_original"] = True
            server.reviewed_pages[cid] = json.dumps(page, ensure_ascii=False, separators=(",", ":")).encode()
    server.suite_data = json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode()
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--write-catalog", action="store_true")
    args = parser.parse_args()
    if args.write_catalog:
        if args.catalog.resolve() == R1_CATALOG:
            parser.error("R1 catalog is frozen")
        write(args.catalog, r2_view.catalog())
    else:
        with create_server(args.port, args.catalog) as server:
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()

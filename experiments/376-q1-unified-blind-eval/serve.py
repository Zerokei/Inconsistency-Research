"""Serve the 47-case benchmark and four experiment snapshots on loopback."""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
import runpy

from report import HERE, RESULTS, build_response, read, webapp

# Preserve the archived multi-file evidence view for the original Round 2 paths.
ArchiveHandler = runpy.run_path(str(HERE.parent / "375-q1-blind-reval-full-context/serve.py"))["Handler"]


class Handler(ArchiveHandler):
    def do_GET(self):
        path = self.path.partition("?")[0]
        if path == "/api/suite":
            self._send(200, "application/json; charset=utf-8", self.server.suite_data)
        elif path in {"/", "/index.html"}:
            marker = b"\nboot();\n"
            html = webapp.INDEX_HTML.read_bytes()
            if html.count(marker) != 1:
                raise ValueError("Shared report entry changed")
            self._send(200, "text/html; charset=utf-8", html.replace(marker, b"\n" + (HERE / "report.js").read_bytes() + marker))
        else:
            super().do_GET()


def create_server(port=8765, catalog_path=RESULTS / "report_catalog.json"):
    payload = build_response(read(catalog_path))
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, suite_path=catalog_path))
    server.suite_data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    return server


if __name__ == "__main__":
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--catalog", type=Path, default=RESULTS / "report_catalog.json")
    args = parser.parse_args()
    with create_server(args.port, args.catalog) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()

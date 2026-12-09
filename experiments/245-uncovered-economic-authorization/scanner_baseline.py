"""Load the actual Scanner matrix pinned by experiment 245, before the E3 update."""
import gzip
from hashlib import sha256
import json
from pathlib import Path


def published_matrix():
    folder = Path(__file__).resolve().parent
    manifest = json.loads((folder / "manifest.json").read_bytes())
    data = gzip.decompress((folder / "scanner-coverage-data.js.gz").read_bytes())
    assert sha256(data).hexdigest() == manifest["scanner"]["coverage_data_js_sha256"]
    matrix = json.loads(data.removeprefix(b"window.COVERAGE = ").rstrip().removesuffix(b";"))
    assert matrix["registry"] == manifest["registry_version"]
    return matrix

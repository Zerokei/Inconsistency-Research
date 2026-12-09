"""Invoke the original one-turn transport on the hash-bound archived 221 inputs."""
from pathlib import Path
from importlib.util import module_from_spec, spec_from_file_location
import sys

from prepare_batch import HERE, TRANSPORT, bind, digest, read

if __name__ == "__main__":
    manifest = read(HERE / "manifest.json")
    for rel, sha in manifest["inputs_sha256"].items():
        bind(digest((HERE.parents[1] / rel).read_bytes()) == sha, rel)
    sys.path.insert(0, str(TRANSPORT.parent))
    spec = spec_from_file_location("original_taint", TRANSPORT)
    taint = module_from_spec(spec)
    spec.loader.exec_module(taint)
    taint.HERE = HERE
    taint.main()

"""Offline differential check against every frozen Taint request in runs 191 and 194."""
import gzip
import json
import subprocess
import sys

from review import HERE, build_request, routed_packets, transport


def verify():
    config = transport.read(HERE / "manifest.json")
    for name, digest in config["inputs_sha256"].items():
        assert transport.digest(HERE / name) == digest, name
    assert transport.sha(gzip.decompress((HERE / config["registry_snapshot"]).read_bytes())) == config["registry_sha256"]
    old = (HERE.parent / "182-business-config-compiler-facts/prompt.txt").read_text()
    new = (HERE / config["taint_prompt"]).read_text()
    assert old != new
    for directory in ("191-business-config-transfer-corpus", "194-struct-constructor-writes"):
        run = HERE.parent / directory
        expected = transport.read(run / "taint/requests.json")
        routes = transport.read(run / "routes.json")
        assert set(expected) == {k for k,v in routes.items() if v in ("direct_proved", "concern", "insufficient")}
        for key, packet in routed_packets(run):
            body = build_request(packet)
            request = json.loads(body)
            assert request["instructions"] == new
            assert json.loads(request["input"]) == packet
            request["instructions"] = old
            assert transport.sha(transport.encode(request)) == expected[key], key
            assert transport.sha(body) != expected[key], key

        # Exercise the same routed CLI used for a real review, up to the transport boundary.
        entry = next(iter(expected))
        via_cli = subprocess.check_output([sys.executable, HERE / "review.py", "request",
                                           "--routed", run, entry])
        assert via_cli == build_request(dict(routed_packets(run))[entry])
        print(f"{directory}: {len(expected)} requests matched except for instructions")


if __name__ == "__main__":
    verify()

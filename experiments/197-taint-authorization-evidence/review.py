"""Build or submit a ⑥-B Taint request from a routed queue or a neutral JSON packet."""
import argparse
import fcntl
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "181-business-config-e2e"))
from e2e import SCHEMA, classify, transport


def routed_packets(run):
    """Read the neutral packets selected by the 191-style E2E Taint queue."""
    queued = transport.read(run / "taint/requests.json")
    packets = json.loads(gzip.decompress((run / "inputs.json.gz").read_bytes()))
    proofs = transport.read(run / "proofs.json")
    folds = transport.read(run / "folds.json")
    for key in queued:
        packet = {**packets[key], "source_proofs": proofs[key]}
        if folds.get(key):
            packet["initialization_context"] = folds[key]
        yield key, packet


def build_request(packet):
    config = transport.read(HERE / "manifest.json")
    prompt = (HERE / config["taint_prompt"]).read_bytes()
    if transport.sha(prompt) != config["taint_prompt_sha256"]:
        raise ValueError("Taint prompt hash mismatch")
    return transport.encode(transport.payload(packet, prompt.decode("utf-8"), config, SCHEMA))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("request", "taint"))
    parser.add_argument("--routed", nargs=2, metavar=("RUN_DIR", "ENTRY_KEY"),
                        help="use an entry from a completed upstream routing queue instead of stdin")
    args = parser.parse_args()
    if args.routed:
        run, entry = args.routed
        packet = next((p for k, p in routed_packets(Path(run)) if k == entry), None)
        if packet is None:
            parser.error("entry is absent from this Taint queue")
    else:
        packet = json.load(sys.stdin)
    body = build_request(packet)
    if args.action == "request":
        sys.stdout.buffer.write(body)
        return

    # Scope receipts to this version and request, even for multiple reviews of one entry.
    transport.HERE = HERE
    (HERE / "receipts").mkdir(exist_ok=True)
    with (HERE / "manifest.json").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        receipt = transport.request(transport.sha(body), "taint", body, offline=False)
    result = classify(receipt, packet)
    print(json.dumps(result, ensure_ascii=False))
    if result["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

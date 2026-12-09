"""Run the two frozen, tool-free archived audit arms with the experiment 82 transport."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
import sys

from cohort import HERE, read, bind, digest

TRANSPORT = HERE.parent / "82-external-identity-taint/run.py"


def module(path, name):
    spec = spec_from_file_location(name, path)
    result = module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def run(arm, workers):
    inventory = HERE / "inventory.json"
    manifest = read(arm / "manifest.json")
    bind(digest(inventory.read_bytes()) == manifest["inventory_sha256"], "changed inventory")
    tasks = read(arm / "inputs.json")
    allowed = {e.get("task" if arm == HERE else "specialist_task") for e in read(inventory)} - {None}
    bind(set(tasks) == allowed and len(tasks) == manifest["max_turns"], "changed frozen batch")
    sys.path.insert(0, str(TRANSPORT.parent))
    transport = module(TRANSPORT, "order_taint_transport")
    credentials = module(TRANSPORT, "archived_taint_credentials")
    transport.HERE = arm
    transport.api_key = credentials.api_key
    saved = sys.argv
    try:
        sys.argv = [str(TRANSPORT), "--workers", str(workers)]
        def remaining():
            return {key for key in tasks if not (arm / "receipts" / (key + ".json")).exists()}
        pending = remaining()
        while pending:
            try:
                transport.main()
            except SystemExit as error:
                # Non-completed model turns keep their receipts. Continue only unstarted entries.
                if error.code != 1:
                    raise
            after = remaining()
            if after == pending:
                raise RuntimeError("No new receipts from transport")
            pending = after
    finally:
        sys.argv = saved


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers", type=int, choices=range(1, 7), default=5)
    args = cli.parse_args()
    for arm in [HERE, HERE / "order-specialist"]:
        run(arm, args.workers)

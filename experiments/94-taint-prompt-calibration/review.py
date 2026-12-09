"""Default external-identity review for the 126 archived registry 204 entries."""
import argparse
import contextlib
import io
import sys

from results import collect
from trial import HERE, archived_jobs, digest, read, run
from v18.review_groups import evaluate as group_results
from v26.verify_inputs import verify as verify_inputs

ACTIVE_VERSION = "v28"


def verify_default():
    directory = HERE / ACTIVE_VERSION
    with contextlib.redirect_stdout(io.StringIO()):
        run(ACTIVE_VERSION, "dev", "verify")
        run(ACTIVE_VERSION, "full", "verify")
    result = collect(ACTIVE_VERSION)
    assert result == read(directory / "comparison.json") and result["gate"]["passed"]
    assert group_results(directory) == read(directory / "paired-review.json")
    acceptance = read(directory / "acceptance.json")
    assert acceptance["adopted_version"] == ACTIVE_VERSION
    assert digest((directory / "comparison.json").read_bytes()) == acceptance["comparison_sha256"]
    assert digest((directory / "paired-review.json").read_bytes()) == acceptance["paired_review_sha256"]
    assert verify_inputs(ACTIVE_VERSION) == acceptance["inputs"]
    print(ACTIVE_VERSION, result["gate"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("show", "run", "verify"))
    parser.add_argument("entry_id", nargs="?")
    args = parser.parse_args()
    if (args.mode == "show") != bool(args.entry_id):
        parser.error("show requires one archived entry ID")
    if args.mode == "show":
        manifest = read(HERE / ACTIVE_VERSION / "manifest.json")
        if args.entry_id not in manifest["requests"]:
            parser.error("entry is outside the frozen registry 204 cohort")
        _, wire = archived_jobs(ACTIVE_VERSION)[args.entry_id]
        assert digest(wire) == manifest["requests"][args.entry_id]
        sys.stdout.buffer.write(wire)
    else:
        if args.mode == "run":
            run(ACTIVE_VERSION, "full", "run")
        verify_default()


if __name__ == "__main__":
    main()

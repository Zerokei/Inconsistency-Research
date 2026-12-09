"""Read a single typed compilation projected by the Scanner frontend."""
import json
import sys

from . import paths


def main():
    request = json.load(sys.stdin)
    rows = paths(request["files"], request.get("scope"), typed_context=request)
    json.dump(rows, sys.stdout)


if __name__ == "__main__":
    main()

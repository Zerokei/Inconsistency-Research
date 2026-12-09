"""Append a declared neutral execution context to an immutable source input."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]


def add_context(input_id, context_file):
    parent = RUN / "inputs" / input_id
    if not parent.resolve().is_relative_to(RUN / "inputs"):
        raise ValueError("Invalid input identity")
    context_file = context_file.resolve()
    if not context_file.is_relative_to(RUN):
        raise ValueError("Context must be recorded in the isolated run")
    context = context_file.read_text()
    source = (parent / "source.txt").read_text()
    value = "BEGIN EVALUATION ENVIRONMENT\n" + context + "END EVALUATION ENVIRONMENT\n\n" + source
    digest = hashlib.sha256(value.encode()).hexdigest()
    identifier = "input-" + digest[:20]
    destination = RUN / "inputs" / identifier
    destination.mkdir(parents=True, exist_ok=True)
    metadata = deepcopy(json.loads((parent / "mapping.json").read_text()))
    metadata.update(input_id=identifier, parent_input_id=input_id, prompt_sha256=digest,
                    prompt_chars=len(value), context_path=str(context_file.relative_to(ROOT)),
                    context_sha256=hashlib.sha256(context.encode()).hexdigest(),
                    within_size_limit=len(value) <= metadata["maximum_prompt_chars"])
    for name, text in (("source.txt", value), ("mapping.json", json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")):
        path = destination / name
        if path.exists():
            if path.read_text() != text:
                raise ValueError("Existing immutable contextual input differs")
        else:
            with path.open("x") as handle:
                handle.write(text)
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_id")
    parser.add_argument("context_file", type=Path)
    args = parser.parse_args()
    result = add_context(args.input_id, args.context_file)
    print(json.dumps({key: result[key] for key in ("input_id", "parent_input_id", "context_sha256", "prompt_chars")}))

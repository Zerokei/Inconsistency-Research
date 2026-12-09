"""Bind neutral execution context to a specific immutable source origin."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def add_context(input_id, context_file, origin_manifest, *, output_root=None):
    parent = RUN / "inputs" / input_id
    if not parent.resolve().is_relative_to(RUN / "inputs"):
        raise ValueError("Invalid parent input identity")
    context_file, origin_manifest = context_file.resolve(), origin_manifest.resolve()
    if any(not path.is_relative_to(RUN) for path in (context_file, origin_manifest)):
        raise ValueError("Context and origin must be recorded inside the isolated run")
    origin_raw = origin_manifest.read_bytes()
    metadata = deepcopy(json.loads(origin_raw))
    if metadata["input_id"] != input_id:
        raise ValueError("Selected origin does not belong to parent input")
    source_raw = (parent / "source.txt").read_bytes()
    if digest(source_raw) != metadata["prompt_sha256"]:
        raise ValueError("Parent source differs from selected origin")
    context_raw = context_file.read_bytes()
    context = context_raw.decode("utf-8")
    value = "BEGIN EVALUATION ENVIRONMENT\n" + context + "END EVALUATION ENVIRONMENT\n\n" + source_raw.decode("utf-8")
    prompt_sha256 = digest(value.encode())
    identifier = "input-" + prompt_sha256[:20]
    identity = {"parent_input_id": input_id,
                "parent_origin_manifest": str(origin_manifest.relative_to(ROOT)),
                "parent_origin_sha256": digest(origin_raw),
                "context_path": str(context_file.relative_to(ROOT)),
                "context_sha256": digest(context_raw),
                "context_builder_version": "v2",
                "context_builder_sha256": digest(Path(__file__).read_bytes())}
    metadata.pop("origin_manifest", None)
    metadata.update(identity)
    metadata.update(input_id=identifier, prompt_sha256=prompt_sha256,
                    prompt_chars=len(value), within_size_limit=len(value) <= metadata["maximum_prompt_chars"])
    destination = (output_root or RUN / "inputs").resolve() / identifier
    if not destination.is_relative_to(RUN):
        raise ValueError("Contextual output must remain inside the isolated run")
    destination.mkdir(parents=True, exist_ok=True)
    origin_name = "origin-context-v2-" + digest(json.dumps(identity, sort_keys=True).encode())[:20] + ".json"
    for name, text in (("source.txt", value), (origin_name, json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")):
        path = destination / name
        if path.exists():
            if path.read_text() != text:
                raise ValueError("Immutable contextual artifact differs")
        else:
            with path.open("x") as handle:
                handle.write(text)
    canonical = destination / "mapping.json"
    if not canonical.exists():
        with canonical.open("x") as handle:
            handle.write(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")
    elif json.loads(canonical.read_text())["prompt_sha256"] != prompt_sha256:
        raise ValueError("Shared contextual identity differs")
    metadata["origin_manifest"] = str((destination / origin_name).relative_to(ROOT))
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_id")
    parser.add_argument("context_file", type=Path)
    parser.add_argument("--origin-manifest", type=Path, required=True)
    args = parser.parse_args()
    result = add_context(args.input_id, args.context_file, args.origin_manifest)
    print(json.dumps({key: result[key] for key in ("input_id", "parent_input_id", "origin_manifest", "context_sha256", "prompt_chars")}))

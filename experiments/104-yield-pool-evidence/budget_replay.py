"""One separate, higher-cap completion of the already truncated source arm."""
import argparse
import json
import os
import sys

from replay import HERE, KEY, build, encode, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "run", "verify"))
    action = parser.parse_args().action
    previous = HERE / "binding-and-source"
    dest = HERE / "binding-and-source-16k"
    raw = (previous / "receipts" / (KEY + ".json")).read_bytes()
    receipt = json.loads(raw)
    assert receipt["status"] == "incomplete"
    assert receipt["response"]["incomplete_details"]["reason"] == "max_output_tokens"
    files = build()
    manifest = json.loads(files["binding-and-source/manifest.json"])
    manifest.update(max_output_tokens=16000, max_turns=1, parent_receipt_sha256=sha(raw))
    for name in ("inputs.json", "prompt.txt", "manifest.json"):
        data = encode(manifest) if name == "manifest.json" else files["binding-and-source/"+name]
        path = dest / name
        if action == "prepare" and not path.exists():
            dest.mkdir(exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
        if path.read_bytes() != data:
            raise ValueError(f"Frozen artifact differs: {name}")
    if action == "run":
        sys.path.insert(0, str(HERE.parent / "82-external-identity-taint"))
        import run
        os.environ["OPENAI_API_KEY"] = run.api_key()
        run.HERE = dest
        sys.argv[1:] = []
        run.main()


if __name__ == "__main__":
    main()

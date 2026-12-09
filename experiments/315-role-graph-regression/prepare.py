"""Package the exact reusable IR. Missing or damaged local IR is rebuilt from the registered sources."""
import argparse
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile
import zlib

from inputs import CACHE, HERE, broad_pair, build_graph, fingerprint, profiles, save, sha


def load_ir(folder, digest):
    try:
        raw = gzip.decompress((folder/"ir"/(digest+".json.gz")).read_bytes())
    except (OSError, EOFError, zlib.error):
        return None
    return raw if sha(raw) == digest else None


def prepare(output):
    output.mkdir(parents=True,exist_ok=True)
    seen, tagged, quick = set(), set(), []
    with TemporaryDirectory(dir=output) as tmp:
        path = Path(tmp)/"ir.zip"
        with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED) as archive:
            for job,profile,graph in profiles():
                rebuilt = False
                with TemporaryDirectory() as work:
                    for gi,group in enumerate(graph["groups"]):
                        for ei,entry in enumerate(group["entries"]):
                            digest = entry.get("ir")
                            if not digest:
                                continue
                            if digest not in seen:
                                raw = load_ir(CACHE,digest)
                                if raw is None:
                                    if not rebuilt:
                                        build_graph(job,profile,Path(work))
                                        rebuilt = True
                                    raw = load_ir(Path(work),digest)
                                if raw is None:
                                    raise ValueError(f"Cannot reconstruct {digest}")
                                if broad_pair(json.loads(raw)):
                                    tagged.add(digest)
                                archive.writestr(zipfile.ZipInfo(digest),raw,compress_type=zipfile.ZIP_DEFLATED)
                                seen.add(digest)
                            if digest in tagged:
                                quick.append([job,profile["number"],gi,ei])
        digest = fingerprint(path)
        path.replace(output/"ir.zip")
    save(output/"cache.json",dict(ir_zip_sha256=digest,unique_ir=len(seen),shape_entries=quick))
    print(f"{len(seen)} IR objects, {len(quick)} entries with two or more address keys and a debit/credit on the same slot")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    prepare(parser.parse_args().output)

"""Replay the selected 0.3.7 routes using the archived release and local receipts."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def verify(record):
    plan=read(HERE/"manifest.json")
    archive=HERE.parent/"302-downstream-context-retest/scanner-0.3.7.zip"
    with TemporaryDirectory() as tmp:
        assert sha256(archive.read_bytes()).hexdigest()==plan["fingerprints"][str(archive.relative_to(ROOT))]
        for p,sha in plan["fingerprints"].items():
            assert sha256((ROOT/p).read_bytes()).hexdigest()==sha,p
        with ZipFile(archive) as z:
            z.extractall(tmp)
        sys.path.insert(0,tmp)
        import scanner.review as engine
        isolated=Path(tmp).resolve()
        assert Path(engine.__file__).resolve().is_relative_to(isolated)
        import common
        common.PRODUCT=isolated
        common.verify_scanner()
        import score
        import review_run
        assert score.PRODUCT == isolated and review_run.engine is engine
        rounds=(HERE,*(HERE/n for n in score.RETESTS))
        request_origins={}
        raw_new=Counter()
        artifacts={}
        sources=set()
        frozen_index_files=("projects.json","manifest.json","review-budget.json","review-status.json")
        for folder in rounds:
            for name in frozen_index_files:
                path=folder/name
                artifacts[common.rel(path)] = common.file_hash(path)
            review_run.HERE=folder
            review_run.CACHE=folder/"receipts"
            opts=argparse.Namespace(job=None,live=False,verify=True,workers=12)
            assert not review_run.execute(opts)
            for f in (folder/"requests").glob("*/*.json"):
                row=read(f)
                assert row["sha256"] and f.stem==row["wire"]
                if row["origin"]=="live":
                    assert f.stem not in request_origins
                    request_origins[f.stem]=folder.name
                    raw_new[row["stage"]]+=1
            for f in (folder/"sources").glob("*/*.gz"):
                assert sha256(gzip.decompress(f.read_bytes())).hexdigest()==f.stem
                sources.add(f.stem)
        initial=score.score(first_pass=True)
        assert initial == read(HERE/"initial-scores.json")
        final=score.score()
        assert final == read(HERE/"scores.json")
        for name in ("initial-scores.json","scores.json","reference-reports.json","cited-submissions.json","frontend-diagnostics.json"):
            path=HERE/name
            artifacts[common.rel(path)]=common.file_hash(path)
        checked=dict(scanner=plan["scanner"],registry_version=plan["registry_version"],sources=len(sources),
                     projects=sum(s["projects"] for s in final["statistics"].values()),
                     profiles=sum(s["compiler_profiles"] for s in final["statistics"].values()),
                     selected_requests=final["requests"],actual_new_requests=dict(sorted(raw_new.items())),
                     judged_alerts=sum(s["confirmed_claims_before_root_matching"] for s in final["statistics"].values()),
                     raw_confirmed=sum(s["confirmed_entries_and_profiles"] for s in final["statistics"].values()),
                     scored_evidence_sha256=final["evaluation_inputs_sha256"],pinned_files=artifacts)
        target=HERE/"verification.json"
        if record and not target.exists():
            common.save(target,checked)
        else:
            assert read(target)==checked
        print("核验完成",checked["projects"],"个场景，",checked["judged_alerts"],"条报警。",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",action="store_true",help="首次保存本轮只读核验的哈希清单")
    verify(parser.parse_args().record)

"""Record one Detector milestone and preserve concurrent updates to other lines."""
import argparse
from datetime import datetime, timezone, timedelta
import fcntl
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent


def record(args, directory=HERE):
    source = Path(args.source)
    root = HERE.parents[2]
    if source.is_absolute() or not (root/source).resolve().is_relative_to(root/"experiments") or not (root/source).is_file():
        raise ValueError("source 必须指向仓库 experiments 下已有的记录")
    if not args.key.replace("-", "").isalnum():
        raise ValueError("进度线标识只接受字母、数字和连字符")
    if (args.done is None) != (args.total is None):
        raise ValueError("done 和 total 须同时提供")
    if args.done is not None and not 0 <= args.done <= args.total:
        raise ValueError("进度须满足 0 ≤ done ≤ total")
    event = dict(key=args.key, name=args.name, stage=args.stage, experiment=args.experiment,
                 summary=args.summary, next=args.next, source=source.as_posix(),
                 updated=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"))
    if args.done is not None:
        event.update(done=args.done, total=args.total)
    path = directory / "progress.json"
    with (directory / ".checkpoint.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lines = json.loads(path.read_text())
        remaining = [line for line in lines if line["key"] != args.key]
        with NamedTemporaryFile("w", encoding="utf-8", dir=directory, delete=False) as tmp:
            tmp.write(json.dumps([event,*remaining], ensure_ascii=False, indent=2)+"\n")
        Path(tmp.name).replace(path)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("key", "name", "stage", "experiment", "summary", "next", "source"):
        cli.add_argument("--"+field, required=True)
    cli.add_argument("--done", type=int)
    cli.add_argument("--total", type=int)
    record(cli.parse_args())

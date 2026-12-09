"""Inspect or terminate only duplicate autossh parents for two known forwards.

The SSH child's exact argv binds the otherwise-truncated autossh argv to a
forward. Keep one oldest parent per forward and all current listener parents.
Never target an unrelated SSH process, a different user, or an unbound parent.
"""
from __future__ import annotations
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import time

FORWARDS = {"7001:192.168.0.73:7001", "1025:192.168.0.73:80"}


def run(argv):
    return subprocess.run(argv, capture_output=True, text=True, check=False)


def inspect():
    result = run(["/bin/ps", "-axo", "uid=,pid=,ppid=,comm="])
    if result.returncode:
        raise RuntimeError("Cannot inspect process table")
    basic = {}
    for line in result.stdout.splitlines():
        s = line.split(None, 3)
        if len(s) == 4 and int(s[0]) == os.getuid():
            basic[int(s[1])] = {"uid": int(s[0]), "pid": int(s[1]), "ppid": int(s[2]), "comm": s[3]}
    parents = {p: r for p, r in basic.items() if Path(r["comm"]).name == "autossh"}
    selected = set(parents) | {p for p, r in basic.items() if r["ppid"] in parents and Path(r["comm"]).name == "ssh"}
    if not selected:
        return {"user_processes": len(basic), "groups": {}, "keepers": [], "targets": []}
    detail = run(["/bin/ps", "-ww", "-p", ",".join(map(str, sorted(selected))), "-o", "uid=,pid=,ppid=,lstart=,comm=,args="])
    infos = {}
    for line in detail.stdout.splitlines():
        s = line.split(None, 9)
        if len(s) == 10:
            infos[int(s[1])] = {"uid": int(s[0]), "pid": int(s[1]), "ppid": int(s[2]), "started": " ".join(s[3:8]), "comm": s[8], "args": s[9]}
    listeners = run(["/usr/sbin/lsof", "-nP", "-t", "-iTCP:7001", "-iTCP:1025", "-sTCP:LISTEN"])
    if listeners.returncode not in (0, 1):
        raise RuntimeError("Cannot verify active listeners")
    listener_ids = {int(x) for x in listeners.stdout.split() if x.isdigit()}
    groups = {forward: set() for forward in FORWARDS}
    for child in infos.values():
        if child["ppid"] not in parents or Path(child["comm"]).name != "ssh":
            continue
        argv = shlex.split(child["args"])
        if len(argv) == 5 and Path(argv[0]).name == "ssh" and argv[1:3] == ["-N", "-L"] and argv[3] in FORWARDS and argv[4] == "blocksec-pve":
            groups[argv[3]].add(child["ppid"])
    keep = {infos[pid]["ppid"] for pid in listener_ids if pid in infos and infos[pid]["ppid"] in parents}
    for members in groups.values():
        if members:
            keep.add(min(members, key=lambda pid: (datetime.strptime(infos[pid]["started"], "%a %b %d %H:%M:%S %Y"), pid)))
    target_ids = set().union(*groups.values()) - keep
    targets = [{k: infos[pid][k] for k in ("uid", "pid", "ppid", "started", "comm")} for pid in sorted(target_ids)]
    return {"user_processes": len(basic), "autossh_total": len(parents),
            "groups": {key: sorted(value) for key, value in groups.items()},
            "listener_pids": sorted(listener_ids), "keepers": sorted(keep), "targets": targets}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--apply", type=Path, help="Apply a prior inspection manifest after fresh identity/listener checks")
    args = p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    current = inspect()
    report = {"schema_version": 1, "mode": "inspect", "snapshot": current}
    if args.apply:
        planned = json.loads(args.apply.read_text())["snapshot"]
        fresh = {r["pid"]: r for r in current["targets"]}
        sent, skipped = [], []
        for expected in planned["targets"]:
            pid = expected["pid"]
            if fresh.get(pid) != expected:
                skipped.append(pid)
                continue
            try:
                os.kill(pid, signal.SIGTERM)
                sent.append(pid)
            except ProcessLookupError:
                skipped.append(pid)
        time.sleep(3)
        report.update({"mode": "apply", "planned_manifest": str(args.apply), "term_sent": sent, "identity_changed_or_gone": skipped, "after": inspect()})
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"mode": report["mode"], "groups": {k: len(v) for k, v in current["groups"].items()},
                      "keepers": current["keepers"], "targets": len(current["targets"]),
                      "terminated": len(report.get("term_sent", [])),
                      "after_user_processes": report.get("after", {}).get("user_processes")}, ensure_ascii=False))


if __name__ == "__main__":
    main()

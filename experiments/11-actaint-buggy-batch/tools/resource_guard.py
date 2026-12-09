"""Host process-headroom gate for the ACTaint batch harness.

This module is intentionally local and dependency-free. It never starts a
login shell. On macOS and other POSIX hosts it samples ``ps`` directly (no
shell); Linux can enumerate /proc without creating another process.
"""

from __future__ import annotations

import ctypes
import errno
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time
from typing import Any


class ResourceUnavailable(RuntimeError):
    """Resource headroom did not recover before the bounded wait expired."""

    def __init__(
        self,
        stage: str,
        waited_seconds: float,
        last_snapshot: dict[str, Any] | None,
        spawn_errors: int,
        reason: str,
    ) -> None:
        self.stage = stage
        self.waited_seconds = waited_seconds
        self.last_snapshot = last_snapshot
        self.spawn_errors = spawn_errors
        self.reason = reason
        super().__init__(
            f"Host resources unavailable at {stage} after {waited_seconds:.1f}s "
            f"({reason}; consecutive_spawn_errors={spawn_errors})"
        )


def _positive_limit(value: Any) -> int | None:
    if not isinstance(value, int) or value <= 0:
        return None
    infinity = resource.RLIM_INFINITY
    # POSIX implementations may encode RLIM_INFINITY as -1. Comparing a
    # positive limit against that sentinel would incorrectly discard every
    # real limit on macOS.
    if infinity > 0 and value >= infinity:
        return None
    return value


def _darwin_sysctl_int(name: str) -> int | None:
    if sys.platform != "darwin":
        return None
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        function = libc.sysctlbyname
        function.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p, ctypes.c_size_t]
        function.restype = ctypes.c_int
        value = ctypes.c_int()
        size = ctypes.c_size_t(ctypes.sizeof(value))
        result = function(name.encode("ascii"), ctypes.byref(value), ctypes.byref(size), None, 0)
        if result != 0 or size.value != ctypes.sizeof(value):
            return None
        return _positive_limit(value.value)
    except (AttributeError, OSError, ValueError):
        return None


def _process_count_linux(uid: int) -> int | None:
    proc = Path("/proc")
    if not proc.is_dir():
        return None
    count = 0
    try:
        for child in proc.iterdir():
            if not child.name.isdigit():
                continue
            try:
                for line in (child / "status").read_text(errors="replace").splitlines():
                    if line.startswith("Uid:"):
                        if int(line.split()[1]) == uid:
                            count += 1
                        break
            except (FileNotFoundError, PermissionError, ProcessLookupError, ValueError):
                continue
    except OSError:
        return None
    return count


def _process_count_ps(uid: int) -> tuple[int | None, str | None]:
    executable = shutil.which("ps") or ("/bin/ps" if Path("/bin/ps").is_file() else None)
    if not executable:
        return None, "ps_unavailable"
    try:
        result = subprocess.run(
            [executable, "-A", "-o", "uid="],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None, "ps_timeout"
    except OSError as error:
        reason = "ps_spawn_eagain" if error.errno in {errno.EAGAIN, errno.ENOMEM} else f"ps_spawn_errno_{error.errno}"
        return None, reason
    if result.returncode:
        return None, f"ps_exit_{result.returncode}"
    try:
        return sum(1 for line in result.stdout.splitlines() if line.strip() and int(line.strip()) == uid), None
    except ValueError:
        return None, "ps_output_invalid"


class ResourceGuard:
    """Wait for safe process-table headroom before starting host subprocesses."""

    def __init__(
        self,
        reserve_processes: int = 32,
        wait_seconds: float = 120.0,
        poll_seconds: float = 5.0,
        max_consecutive_spawn_errors: int = 3,
    ) -> None:
        if reserve_processes < 1 or wait_seconds < 0 or poll_seconds <= 0 or max_consecutive_spawn_errors < 1:
            raise ValueError("Invalid resource-guard configuration")
        self.reserve_processes = reserve_processes
        self.wait_seconds = float(wait_seconds)
        self.poll_seconds = float(poll_seconds)
        self.max_consecutive_spawn_errors = max_consecutive_spawn_errors
        self.consecutive_spawn_errors = 0
        self.last_snapshot: dict[str, Any] | None = None
        self.total_wait_seconds = 0.0

    def snapshot(self) -> dict[str, Any]:
        uid = os.getuid() if hasattr(os, "getuid") else -1
        if sys.platform.startswith("linux"):
            process_count = _process_count_linux(uid)
            source = "procfs"
            snapshot_error = None if process_count is not None else "procfs_unavailable"
        else:
            process_count, snapshot_error = _process_count_ps(uid)
            source = "ps_no_shell"

        limits: list[tuple[str, int]] = []
        try:
            soft, _hard = resource.getrlimit(resource.RLIMIT_NPROC)
            value = _positive_limit(soft)
            if value:
                limits.append(("rlimit_nproc_soft", value))
        except (AttributeError, OSError, ValueError):
            pass
        for name in ("kern.maxprocperuid",):
            value = _darwin_sysctl_int(name)
            if value:
                limits.append((name, value))
        try:
            child_max = os.sysconf("SC_CHILD_MAX")
            value = _positive_limit(child_max)
            if value:
                limits.append(("SC_CHILD_MAX", value))
        except (AttributeError, OSError, ValueError):
            pass

        effective_limit = min((limit for _, limit in limits), default=None)
        limit_source = next((name for name, limit in limits if limit == effective_limit), None)
        headroom = effective_limit - process_count if effective_limit is not None and process_count is not None else None
        return {
            "uid": uid,
            "process_count": process_count,
            "process_limit": effective_limit,
            "process_limit_source": limit_source,
            "headroom": headroom,
            "reserve_processes": self.reserve_processes,
            "sample_source": source,
            "snapshot_error": snapshot_error,
        }

    def wait_ready(self, context: str = "spawn", spawn_error: OSError | None = None) -> dict[str, Any]:
        """Wait a bounded time; optional EAGAIN informs the consecutive-error fuse.

        A no-error call denotes a new spawn operation and resets errors from a
        previous successful operation. A retry after EAGAIN passes spawn_error.
        """
        if spawn_error is None:
            self.consecutive_spawn_errors = 0
        else:
            if spawn_error.errno not in {errno.EAGAIN, errno.ENOMEM}:
                raise spawn_error
            self.consecutive_spawn_errors += 1
            if self.consecutive_spawn_errors >= self.max_consecutive_spawn_errors:
                snapshot = self.snapshot()
                self.last_snapshot = snapshot
                raise ResourceUnavailable(
                    context, 0.0, snapshot, self.consecutive_spawn_errors,
                    "consecutive_spawn_eagain",
                ) from spawn_error

        started = time.monotonic()
        deadline = started + self.wait_seconds
        last_reason = "headroom_below_reserve"
        while True:
            snapshot = self.snapshot()
            self.last_snapshot = snapshot
            if snapshot["process_count"] is not None:
                if snapshot["process_limit"] is None or snapshot["headroom"] is None or snapshot["headroom"] >= self.reserve_processes:
                    waited = time.monotonic() - started
                    self.total_wait_seconds += waited
                    return snapshot
                last_reason = "headroom_below_reserve"
            else:
                last_reason = snapshot.get("snapshot_error") or "process_count_unavailable"

            now = time.monotonic()
            if now >= deadline:
                waited = now - started
                self.total_wait_seconds += waited
                raise ResourceUnavailable(
                    context, waited, snapshot, self.consecutive_spawn_errors, last_reason,
                )
            time.sleep(min(self.poll_seconds, deadline - now))

    def run_spawn(self, operation: Any, context: str, retries: int = 2) -> Any:
        """Retry only EAGAIN raised before subprocess creation; never rerun work."""
        if retries < 0:
            raise ValueError("retries must be non-negative")
        self.wait_ready(context)
        for attempt in range(retries + 1):
            try:
                result = operation()
            except OSError as error:
                if error.errno not in {errno.EAGAIN, errno.ENOMEM}:
                    raise
                if attempt >= retries:
                    raise ResourceUnavailable(
                        context, 0.0, self.last_snapshot, self.consecutive_spawn_errors + 1,
                        "spawn_eagain_retry_limit",
                    ) from error
                self.wait_ready(context, spawn_error=error)
                continue
            return result
        raise AssertionError("unreachable")

    def summary(self) -> dict[str, Any]:
        return {
            "reserve_processes": self.reserve_processes,
            "wait_budget_seconds_per_gate": self.wait_seconds,
            "poll_interval_seconds": self.poll_seconds,
            "max_consecutive_spawn_errors": self.max_consecutive_spawn_errors,
            "total_wait_seconds": round(self.total_wait_seconds, 3),
            "last_snapshot": self.last_snapshot,
        }

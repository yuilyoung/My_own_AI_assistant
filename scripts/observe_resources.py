"""Observe selected process trees; this is not a voice or visual acceptance test."""

import argparse
import json
import platform
import time
from datetime import UTC, datetime
from pathlib import Path


def sample_trees(roots, psutil):
    """Use PID plus creation time to distinguish processes, including reused PIDs."""
    processes = {}
    unavailable = []
    for root in roots:
        if not root.is_running():
            raise RuntimeError(f"Selected root PID {root.pid} exited or was reused")
        try:
            children = root.children(recursive=True)
        except psutil.Error:
            unavailable.append(root.pid)
            continue
        for process in [root, *children]:
            try:
                with process.oneshot():
                    created = process.create_time()
                    memory = process.memory_info()
                    cpu = process.cpu_times()
                    handles = process.num_handles() if hasattr(process, "num_handles") else None
                if not process.is_running():
                    raise psutil.NoSuchProcess(process.pid)
                processes[(process.pid, created)] = {
                    "pid": process.pid,
                    "created": created,
                    "rss_bytes": memory.rss,
                    "private_bytes": getattr(memory, "private", None),
                    "handles": handles,
                    "cpu_seconds": cpu.user + cpu.system,
                }
            except psutil.Error:
                unavailable.append(process.pid)
        if not root.is_running():
            raise RuntimeError(f"Selected root PID {root.pid} exited or was reused")
    return list(processes.values()), sorted(set(unavailable))


def totals(processes):
    result = {"process_count": len(processes)}
    for key in ("rss_bytes", "private_bytes", "handles"):
        values = [process[key] for process in processes]
        result[key] = sum(values) if values and all(v is not None for v in values) else None
    return result


def cpu_delta(previous, current, elapsed):
    """A lower bound: short-lived children between samples are not counted."""
    if not previous or elapsed <= 0:
        return None
    prior = {(p["pid"], p["created"]): p["cpu_seconds"] for p in previous}
    common = [
        p["cpu_seconds"] - prior[(p["pid"], p["created"])]
        for p in current
        if (p["pid"], p["created"]) in prior
    ]
    return round(100 * sum(max(0, delta) for delta in common) / elapsed, 2) if common else None


def observe(roots, psutil, duration, interval, *, clock=time.monotonic, sleep=time.sleep):
    started = clock()
    report = {
        "schema": 1,
        "scope": "selected_process_trees_only_not_functional_acceptance",
        "platform": platform.system(),
        "started_utc": datetime.now(UTC).isoformat(),
        "requested_seconds": duration,
        "interval_seconds": interval,
        "roots": [{"pid": root.pid, "created": root.create_time()} for root in roots],
        "samples": [],
        "status": "incomplete",
    }
    previous, previous_at = [], started
    try:
        while True:
            processes, unavailable = sample_trees(roots, psutil)
            now = clock()
            report["samples"].append(
                {
                    "elapsed_seconds": round(now - started, 3),
                    "processes": processes,
                    "unavailable_pids": unavailable,
                    "totals": totals(processes),
                    "cpu_percent_lower_bound_one_core": cpu_delta(
                        previous, processes, now - previous_at
                    ),
                }
            )
            if now - started >= duration:
                report["status"] = (
                    "incomplete_metrics"
                    if any(s["unavailable_pids"] for s in report["samples"])
                    else "observation_complete"
                )
                break
            previous, previous_at = processes, now
            sleep(min(interval, duration - (now - started)))
    except KeyboardInterrupt:
        report["error"] = "interrupted"
    except (RuntimeError, psutil.Error) as exc:
        report["error"] = str(exc)
    report["elapsed_seconds"] = round(clock() - started, 3)
    report["observed_30_minutes"] = (
        report["status"] == "observation_complete" and report["elapsed_seconds"] >= 1800
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", type=int, action="append", required=True)
    parser.add_argument("--duration", type=int, default=1800)
    parser.add_argument("--interval", type=int, default=10)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if min(*args.pid, args.duration, args.interval) <= 0:
        parser.error("PID, duration and interval must be positive")
    try:
        import psutil
    except ImportError:
        parser.error('Install optional observer dependency: python -m pip install "psutil>=6,<8"')
    try:
        roots = [psutil.Process(pid) for pid in dict.fromkeys(args.pid)]
        # Fail before monitoring if the report would overwrite prior evidence.
        with args.output.open("x", encoding="utf-8") as output:
            report = observe(roots, psutil, args.duration, args.interval)
            json.dump(report, output, indent=2)
            output.write("\n")
    except (OSError, psutil.Error) as exc:
        parser.exit(1, f"Observer could not run: {exc}\n")
    print(f"{report['status']}: {args.output} (not functional acceptance)")
    return 0 if report["status"] == "observation_complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())

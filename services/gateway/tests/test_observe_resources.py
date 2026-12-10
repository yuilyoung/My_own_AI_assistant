from types import SimpleNamespace
from unittest.mock import patch

from scripts.observe_resources import cpu_delta, observe, totals


def process(pid=1, created=10, cpu=1.0):
    return {
        "pid": pid,
        "created": created,
        "rss_bytes": 100,
        "private_bytes": 75,
        "handles": 3,
        "cpu_seconds": cpu,
    }


def test_totals_distinguish_unavailable_from_zero():
    assert totals([process(), process(2)]) == {
        "process_count": 2,
        "rss_bytes": 200,
        "private_bytes": 150,
        "handles": 6,
    }
    assert totals([process() | {"handles": None}])["handles"] is None
    assert totals([])["rss_bytes"] is None


def test_cpu_delta_ignores_pid_reuse_and_new_children():
    prior = [process(cpu=5), process(2, cpu=4)]
    current = [process(cpu=7), process(2, created=20, cpu=9), process(3, cpu=9)]
    assert cpu_delta(prior, current, 4) == 50
    assert cpu_delta(prior, [process(created=20)], 4) is None


def run_observer(samples, duration=20):
    root = SimpleNamespace(pid=1, create_time=lambda: 10)
    psutil = SimpleNamespace(Error=OSError)
    now = [0]

    def sleep(seconds):
        now[0] += seconds

    with patch("scripts.observe_resources.sample_trees", side_effect=samples):
        return observe([root], psutil, duration, 10, clock=lambda: now[0], sleep=sleep)


def test_short_observation_is_not_30_minute_evidence():
    report = run_observer([([process()], [])] * 3)
    assert report["status"] == "observation_complete"
    assert report["elapsed_seconds"] == 20
    assert not report["observed_30_minutes"]


def test_exit_or_missing_metrics_cannot_claim_completion():
    report = run_observer([([process()], []), RuntimeError("root exited")])
    assert report["status"] == "incomplete"
    assert report["error"] == "root exited"
    assert len(report["samples"]) == 1
    report = run_observer([([process()], [2])] * 3)
    assert report["status"] == "incomplete_metrics"
    assert not report["observed_30_minutes"]

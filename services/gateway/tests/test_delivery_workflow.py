"""Regression tests for the real Actions graph. Parse expressions as strings."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github/workflows"
EXPECTED = {
    "linux-311",
    "linux-313",
    "windows-311",
    "windows-313",
    "quality",
    "frontend",
    "avatar-studio",
    "windows-production-smoke",
}


def load(name):
    return yaml.load((WORKFLOWS / name).read_text(encoding="utf8"), Loader=yaml.BaseLoader)


def test_single_graph_includes_every_branch_and_no_partial_matrix():
    ci = load("web-ci.yml")
    assert set(ci["on"]) == {"pull_request", "push"}
    assert ci["on"]["push"] == {"branches": ["main"]}
    assert not ci["on"]["pull_request"]
    assert set(load("tests.yml")["on"]) == {"workflow_call"}
    jobs = ci["jobs"]
    assert set(jobs) == EXPECTED | {"staging-qa", "release-gate", "production"}
    for platform, runner in [("linux", "ubuntu-latest"), ("windows", "windows-latest")]:
        for version in ("3.11", "3.13"):
            key = f"{platform}-{version.replace('.', '')}"
            assert jobs[key]["uses"] == "./.github/workflows/tests.yml"
            assert jobs[key]["with"] == {"runner": runner, "python": version, "key": key}
    assert set(jobs["staging-qa"]["needs"]) == EXPECTED
    assert set(jobs["release-gate"]["needs"]) == EXPECTED | {"staging-qa"}
    assert jobs["release-gate"]["if"] == "always()"


def test_no_ambient_credentials_mutable_actions_or_silent_uploads():
    for name in ("tests.yml", "web-ci.yml"):
        workflow = load(name)
        text = (WORKFLOWS / name).read_text(encoding="utf8")
        for term in (
            "secrets.",
            "secrets:",
            "pull_request_target",
            "continue-on-error:",
            "docker push",
            "packages: write",
            "id-token: write",
            "workflow_dispatch",
        ):
            assert term not in text
        assert workflow["permissions"] == {"contents": "read"}
        for job in workflow["jobs"].values():
            assert job.get("permissions", {}) == {}
            for step in job.get("steps", []):
                if "uses" not in step:
                    continue
                assert re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", step["uses"])
                if step["uses"].startswith("actions/checkout@"):
                    assert step["with"]["persist-credentials"] == "false"
                if step["uses"].startswith("actions/upload-artifact@"):
                    assert step["with"]["if-no-files-found"] == "error"
                    assert 1 <= int(step["with"]["retention-days"]) <= 14
                    assert step["with"].get("include-hidden-files", "false") == "false"


def test_staging_reuses_an_exact_image_without_publishing():
    jobs = load("web-ci.yml")["jobs"]
    qa = jobs["staging-qa"]
    steps = {s["id"]: s for s in qa["steps"]}
    assert steps["download"]["with"]["artifact-ids"] == "${{ steps.verify.outputs.artifact_id }}"
    assert steps["download"]["with"]["skip-decompress"] == "true"
    assert steps["download"]["with"]["digest-mismatch"] == "error"
    assert "docker build" not in str(qa)
    assert "scripts/delivery.py rehearse" in steps["rehearse"]["run"]
    assert "toJSON(needs)" in str(jobs["release-gate"])
    assert "scripts/delivery.py gate" in str(jobs["release-gate"])


def test_production_disabled_without_external_protection():
    blocked = load("web-ci.yml")["jobs"]["production"]
    for check in (
        "github.event_name == 'push'",
        "github.ref == 'refs/heads/main'",
        "github.repository == 'yuilyoung/My_own_AI_assistant'",
        "needs.release-gate.result == 'success'",
        "needs.release-gate.outputs.production_enabled == 'true'",
    ):
        assert check in blocked["if"]
    assert "||" not in blocked["if"]
    assert blocked["needs"] == ["release-gate"]
    assert blocked["permissions"] == {}
    assert "environment" not in blocked
    assert blocked["steps"] == [{"run": "exit 1"}]


def test_engine_stamp_shell_and_release_dependencies_match():
    steps = load("tests.yml")["jobs"]["test"]["steps"]
    stamp = next(s for s in steps if s.get("id") == "stamp")
    assert stamp["shell"] == "bash" and '"$CHECK_KEY"' in stamp["run"]
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert "COPY pyproject.toml requirements.txt ./" in dockerfile
    assert "pip install --no-cache-dir -r requirements.txt ." in dockerfile


def test_yaml_covers_every_evidence_step_and_archives_qa_verbatim():
    from scripts import delivery

    jobs = load("web-ci.yml")["jobs"]
    engines = load("tests.yml")["jobs"]["test"]
    for job in delivery.STEPS:
        graph = engines if job in delivery.ENGINES else jobs[job]
        records = {s["id"]: s for s in graph["steps"]}
        assert set(records) == set(delivery.STEPS[job].split()) | set(delivery.UPLOADS[job]) | {
            "stamp"
        }
        assert graph["outputs"]["proof"] == "${{ steps.stamp.outputs.proof }}"
        for step_id in delivery.STEPS[job].split():
            assert "if" not in records[step_id]
        for upload in delivery.UPLOADS[job]:
            assert records[upload]["uses"].startswith("actions/upload-artifact@")
    report = next(step for step in jobs["staging-qa"]["steps"] if step["id"] == "qa_report")
    assert report["with"]["archive"] == "false"
    assert report["with"]["path"].endswith("/isolated-qa-${{ github.run_attempt }}.json")

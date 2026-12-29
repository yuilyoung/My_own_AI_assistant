"""Synthetic Actions contexts exercise the same evidence checks as the release gate."""

import hashlib
import json
import zipfile
from subprocess import CalledProcessError

import pytest

from scripts import delivery as d


def context(pr=False):
    ref = "refs/pull/71/merge" if pr else "refs/heads/main"
    return {
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_REPOSITORY": d.REPO,
        "GITHUB_REF": ref,
        "GITHUB_SHA": "a" * 40,
        "GITHUB_EVENT_NAME": "pull_request" if pr else "push",
        "GITHUB_RUN_ID": "123",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_WORKFLOW_REF": f"{d.REPO}/.github/workflows/web-ci.yml@{ref}",
    }


def source(pr=False):
    return d.source(context(pr), "a" * 40)


def steps(job, index, manifest):
    records = {
        name: {"outcome": "success", "conclusion": "success"}
        for name in d.STEPS[job].split() + list(d.UPLOADS[job])
    }
    records["checkout"]["outputs"] = {"commit": "a" * 40}
    for i, name in enumerate(d.UPLOADS[job]):
        records[name]["outputs"] = {
            "artifact-id": str((index + 1) * 10 + i),
            "artifact-digest": "b" * 64,
        }
    if job == "frontend":
        records["package"]["outputs"] = {"manifest_sha256": d.fingerprint(manifest)}
    return records


def fixtures(web, pr=False):
    with zipfile.ZipFile(web, "w") as z:
        z.writestr("index.html", "synthetic")
        z.writestr("assets/a.js", "void 0")
    src = source(pr)
    manifest = {
        "schema": 1,
        "source": src,
        "image_id": "sha256:" + "c" * 64,
        "tag": d.image_tag(src),
        "archive_sha256": hashlib.sha256(b"image").hexdigest(),
        **d.web_info(web),
    }
    needs = {}
    for i, key in enumerate(sorted(d.CI | {"staging-qa"})):
        proof = d.evidence(key, src, steps(key, i, manifest))
        needs[key] = {"result": "success", "outputs": {"proof": d.encode(proof)}}
    proofs = d.validate_jobs(src, {k: needs[k] for k in d.CI})
    report = {
        "scope": "isolated-demo",
        "entrypoint": "my-assistant",
        "passed": True,
        "provider_requests": 0,
        "checks": list(d.QA_CHECKS),
        **d.web_info(web),
    }
    att = {
        "source": src,
        "image_upload": proofs["frontend"]["uploads"]["image_upload"],
        "ci_sha256": d.fingerprint(proofs),
        "manifest": manifest,
        "qa": report,
    }
    staged = needs["staging-qa"]["outputs"]
    staged["attestation"] = d.encode(att)
    proof = json.loads(staged["proof"])
    proof["uploads"]["qa_report"]["digest"] = hashlib.sha256(
        (d.encode(att) + "\n").encode()
    ).hexdigest()
    staged["proof"] = d.encode(proof)
    return src, needs, att


@pytest.mark.parametrize("pr", [False, True])
def test_success_is_never_approval(tmp_path, monkeypatch, pr):
    web = tmp_path / "web.zip"
    src, needs, _ = fixtures(web, pr)
    monkeypatch.setenv("APPROVED", "true")
    monkeypatch.setenv("PRODUCTION_ENABLED", "true")
    decision = d.receipt(src, needs, web)
    assert decision["production_enabled"] is False
    assert decision["review"] == ("pr-only" if pr else "manual-approval-required")


@pytest.mark.parametrize(
    ("key", "invalid"),
    [
        ("GITHUB_REPOSITORY", "other/fork"),
        ("GITHUB_SERVER_URL", "https://other.invalid"),
        ("GITHUB_WORKFLOW_REF", "other.yml"),
        ("GITHUB_REF", "refs/heads/deploy/render-web"),
        ("GITHUB_EVENT_NAME", "pull_request_target"),
        ("GITHUB_EVENT_NAME", "workflow_dispatch"),
        ("GITHUB_EVENT_NAME", "pull_request"),
        ("GITHUB_SHA", "b" * 40),
        ("GITHUB_RUN_ATTEMPT", "0"),
        ("GITHUB_RUN_ID", ""),
    ],
)
def test_wrong_source_is_rejected(key, invalid):
    with pytest.raises(ValueError):
        d.source({**context(), key: invalid}, "a" * 40)


@pytest.mark.parametrize(
    "failure", ["failure", "cancelled", "skipped", "neutral", "missing", "empty"]
)
def test_each_dependency_must_pass(tmp_path, failure):
    web = tmp_path / "web.zip"
    for key in sorted(d.CI | {"staging-qa"}):
        src, needs, _ = fixtures(web)
        if failure == "missing":
            del needs[key]
        elif failure == "empty":
            needs[key]["outputs"]["proof"] = ""
        else:
            needs[key]["result"] = failure
        with pytest.raises(ValueError):
            d.receipt(src, needs, web)


def test_all_steps_require_actual_success_even_if_later_upload_succeeds():
    for key in d.STEPS:
        for name in d.STEPS[key].split() + list(d.UPLOADS[key]):
            s = steps(key, 0, {})
            s[name]["outcome"] = "skipped"
            with pytest.raises(ValueError):
                d.evidence(key, source(), s)
            del s[name]
            with pytest.raises(ValueError):
                d.evidence(key, source(), s)


def test_threshold_alone_cannot_replace_missing_report_cases():
    expected = {"one": ["1"], "two": ["2"]}
    report = {
        "suites_passed": True,
        "score": 75,
        "gates": {"one": {"passed": True, "tests": ["1"]}},
    }
    with pytest.raises(ValueError):
        d.check_acceptance(report, expected)
    report["gates"]["two"] = {"passed": True, "tests": ["2"]}
    d.check_acceptance(report, expected)
    report["gates"]["two"]["tests"] = []
    with pytest.raises(ValueError):
        d.check_acceptance(report, expected)


@pytest.mark.parametrize(
    "field", ["sha", "run_id", "run_attempt", "event_name", "workflow_ref", "job", "uploads"]
)
def test_cross_run_and_missing_proofs(tmp_path, field):
    web = tmp_path / "web.zip"
    src, needs, _ = fixtures(web)
    outputs = needs["frontend"]["outputs"]
    proof = json.loads(outputs["proof"])
    if field == "job":
        proof["job"] = "linux-311"
    elif field == "uploads":
        proof["uploads"].pop("image_upload")
    else:
        proof["source"][field] = "mismatch"
    outputs["proof"] = d.encode(proof)
    with pytest.raises(ValueError):
        d.receipt(src, needs, web)


@pytest.mark.parametrize(
    ("field", "changed"),
    [
        ("image_id", "sha256:" + "d" * 64),
        ("tag", "assistant-ci:latest"),
        ("archive_sha256", "8" * 64),
        ("zip_sha256", "0" * 64),
        ("web_files", 9),
        ("passed", False),
        ("provider_requests", 1),
        ("checks", ["demo_only"]),
        ("scope", "production"),
        ("entrypoint", "python"),
        ("ci_sha256", "1" * 64),
        ("image_upload", {}),
    ],
)
def test_qa_must_match_build_evidence(tmp_path, field, changed):
    web = tmp_path / "web.zip"
    src, needs, att = fixtures(web)
    section = att if field in att else att["manifest"] if field in att["manifest"] else att["qa"]
    section[field] = changed
    needs["staging-qa"]["outputs"]["attestation"] = d.encode(att)
    with pytest.raises(ValueError):
        d.receipt(src, needs, web)


@pytest.mark.parametrize("invalid", ["", "0", "1,2", "-1", "missing"])
def test_exactly_one_numeric_artifact_id_required(invalid):
    inp = steps("frontend", 2, {})
    inp["image_upload"]["outputs"]["artifact-id"] = invalid
    with pytest.raises(ValueError):
        d.evidence("frontend", source(), inp)


@pytest.mark.parametrize(
    "defect", ["ok", "digest", "extra", "missing", "sha", "image", "multiple", "manifest"]
)
@pytest.mark.parametrize("extract", [True, False])
def test_raw_archive_and_payload_hashes_are_independent(tmp_path, defect, extract):
    web = tmp_path / "web.zip"
    src, _, att = fixtures(web)
    folder = tmp_path / "raw"
    dest = tmp_path / "unpacked" if extract else None
    folder.mkdir()
    if dest is not None:
        dest.mkdir()
    bundle = folder / "artifact"
    manifest = att["manifest"]
    if defect == "sha":
        manifest["source"] = source(True)
    if defect == "manifest":
        manifest["unexpected"] = 1
    with zipfile.ZipFile(bundle, "w") as z:
        if defect != "missing":
            z.writestr("image.tar", b"other" if defect == "image" else b"image")
        z.writestr("manifest.json", d.encode(manifest))
        if defect == "extra":
            z.writestr("extra", "data")
    if defect == "multiple":
        (folder / "other").touch()
    ref = {"id": "12", "digest": "e" * 64 if defect == "digest" else d.sha256(bundle)}
    if defect == "ok":
        assert d.unpack(folder, ref, src, web, dest) == manifest
    else:
        with pytest.raises(ValueError):
            d.unpack(folder, ref, src, web, dest)


def test_no_container_run_on_image_mismatch(monkeypatch, tmp_path):
    src, _, att = fixtures(tmp_path / "web.zip")
    calls = []
    monkeypatch.setattr(d.subprocess, "run", lambda *a, **k: None)

    def inspect(cmd, **kwargs):
        calls.append(cmd[:3])
        return json.dumps(
            [
                {
                    "Id": "sha256:" + "d" * 64,
                    "Config": {"Labels": {"org.opencontainers.image.revision": src["sha"]}},
                }
            ]
        )

    monkeypatch.setattr(d.subprocess, "check_output", inspect)
    with pytest.raises(ValueError, match="image"):
        d.run_container(tmp_path, att["manifest"])
    assert calls == [["docker", "image", "inspect"]]


def test_qa_launch_error_is_fatal(monkeypatch, tmp_path):
    src, _, att = fixtures(tmp_path / "web.zip")
    monkeypatch.setattr(
        d.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(CalledProcessError(1, "docker"))
    )
    with pytest.raises(CalledProcessError):
        d.run_container(tmp_path, att["manifest"])


def test_receipt_rejects_different_report_bytes(tmp_path):
    web = tmp_path / "web.zip"
    src, needs, att = fixtures(web)
    staged = needs["staging-qa"]["outputs"]
    proof = json.loads(staged["proof"])
    invalid = {**att, "qa": {**att["qa"], "passed": False}}
    proof["uploads"]["qa_report"]["digest"] = hashlib.sha256(
        (d.encode(invalid) + "\n").encode()
    ).hexdigest()
    staged["proof"] = d.encode(proof)
    with pytest.raises(ValueError, match="QA artifact"):
        d.receipt(src, needs, web)


def test_checkout_output_must_match_source():
    src = source()
    for key in d.STEPS:
        records = steps(key, 0, {})
        records["checkout"]["outputs"] = {"commit": "d" * 40}
        with pytest.raises(ValueError, match="checkout"):
            d.evidence(key, src, records)


@pytest.mark.parametrize(
    "defect", ["none", "pr", "run", "approved", "qa", "image", "digest", "stale"]
)
def test_review_packet_needs_trusted_main_identity_and_actual_bytes(tmp_path, defect, monkeypatch):
    web = tmp_path / "web.zip"
    src, needs, att = fixtures(web, pr=defect == "pr")
    folder = tmp_path / "download"
    folder.mkdir()
    bundle = folder / "download.zip"
    with zipfile.ZipFile(bundle, "w") as z:
        z.writestr("manifest.json", d.encode(att["manifest"]))
        z.writestr("image.tar", b"image")
    expected_digest = d.sha256(bundle)
    att["image_upload"]["digest"] = expected_digest
    uploaded = needs["frontend"]["outputs"]
    proof = json.loads(uploaded["proof"])
    proof["uploads"]["image_upload"] = att["image_upload"]
    uploaded["proof"] = d.encode(proof)
    att["ci_sha256"] = d.fingerprint(d.validate_jobs(src, {k: needs[k] for k in d.CI}))
    qa = tmp_path / "qa.json"
    d.write(qa, att)
    staged = needs["staging-qa"]["outputs"]
    staged["attestation"] = d.encode(att)
    proof = json.loads(staged["proof"])
    proof["uploads"]["qa_report"]["digest"] = d.sha256(qa)
    staged["proof"] = d.encode(proof)
    decision = d.receipt(src, needs, web)
    if defect == "approved":
        decision["production_enabled"] = True
    if defect == "qa":
        qa.write_bytes(b"{}")
    if defect == "image":
        bundle.write_bytes(b"bad bytes")
    if defect == "digest":
        expected_digest = "a" * 64
    if defect == "stale":
        decision["proofs"]["frontend"]["source"]["run_id"] = "90"
    trusted = {**source(), "run_id": "34" if defect == "run" else "123"}
    if defect == "none":

        def forbid_extraction():
            pytest.fail("Review must verify the downloaded image without extracting it.")

        monkeypatch.setattr(d.tempfile, "TemporaryDirectory", forbid_extraction)
        assert (
            d.verify_packet(trusted, decision, qa, folder, expected_digest, web) == att["manifest"]
        )
    else:
        with pytest.raises(ValueError):
            d.verify_packet(trusted, decision, qa, folder, expected_digest, web)


@pytest.mark.parametrize("failure", [False, True])
def test_default_command_runs_offline_and_always_stops_its_container(monkeypatch, failure):
    image = "sha256:" + "e" * 64
    container = "b" * 64
    commands = []

    def start(cmd, env, **kwargs):
        commands.append(cmd)
        assert env["ASSISTANT_TOKEN"] != "do-not-reuse"
        assert env["ASSISTANT_TOKEN"] not in str(cmd)
        assert "--entrypoint" not in cmd and cmd[-1] == image
        assert "--network=none" in cmd
        return container

    def run(cmd, **kwargs):
        commands.append(cmd)
        assert kwargs["check"] and kwargs["timeout"] <= 60
        assert container in cmd
        if cmd[1] == "exec" and failure:
            raise CalledProcessError(1, "health")

    monkeypatch.setenv("ASSISTANT_TOKEN", "do-not-reuse")
    monkeypatch.setattr(d.subprocess, "check_output", start)
    monkeypatch.setattr(d.subprocess, "run", run)
    if failure:
        with pytest.raises(CalledProcessError):
            d.boot_command(["docker", "run", "--network=none"], image)
    else:
        d.boot_command(["docker", "run", "--network=none"], image)
    assert [cmd[1] for cmd in commands] == ["run", "exec", "stop"]


@pytest.mark.parametrize("detached", [True, False])
def test_timeout_cleans_up_only_the_new_qa_container(monkeypatch, detached):
    calls = []

    def slow_run(cmd, **kwargs):
        calls.append(cmd)
        raise d.subprocess.TimeoutExpired(cmd, 1)

    def cleanup(cmd, **kwargs):
        calls.append(cmd)
        assert kwargs["timeout"] and kwargs["stdout"] == d.subprocess.DEVNULL

    monkeypatch.setattr(d.subprocess, "check_output", slow_run)
    monkeypatch.setattr(d.subprocess, "run", cleanup)
    cmd = ["docker", "run", "--rm", "--network=none"]
    with pytest.raises(d.subprocess.TimeoutExpired):
        if detached:
            d.boot_command(cmd, "image")
        else:
            d.qa_run(cmd + ["image"], timeout=1)
    assert len(calls) == 2
    name = calls[0][calls[0].index("--name") + 1]
    assert name.startswith("assistant-qa-") and len(name) >= 40
    assert calls[1] == ["docker", "container", "rm", "--force", name]

"""Verify one Actions run's release candidate. This module has no deploy credentials or API."""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "windows/web-dist.zip"
REPO = "yuilyoung/My_own_AI_assistant"
ENGINES = {"linux-311", "linux-313", "windows-311", "windows-313"}
STEPS = {
    **{key: "checkout python node deps suites validate" for key in ENGINES},
    "quality": "checkout python deps workflow_lint lint format wheel",
    "frontend": "checkout node deps format lint gallery tests build assets python zip browser films smoke package",
    "avatar-studio": "checkout python unpack deps studio",
    "windows-production-smoke": "checkout python launcher unpack assets deps readiness pet browser smoke",
    "staging-qa": "checkout python verify download rehearse",
}
UPLOADS = {
    **{key: ("report",) for key in ENGINES},
    "quality": ("wheel_upload",),
    "frontend": ("static_upload", "web_report", "image_upload"),
    "avatar-studio": (),
    "windows-production-smoke": ("pet_capture", "voice_report"),
    "staging-qa": ("qa_report",),
}
CI = set(STEPS) - {"staging-qa"}
QA_CHECKS = [
    "non_root",
    "web_files",
    "mp4_ranges",
    "host_guard",
    "guest_auth",
    "demo_only",
    "role_isolation",
    "first_turn",
    "restart_restore",
    "subscriber_disabled",
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def write(path, obj):
    path.write_bytes((encode(obj) + "\n").encode("utf8"))


def output(key, value):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as handle:
        print(f"{key}={value}", file=handle)


def positive(value):
    return isinstance(value, str) and re.fullmatch(r"[1-9][0-9]*", value)


def digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def source(env, checkout):
    src = {
        k: env["GITHUB_" + k.upper()]
        for k in ("repository", "event_name", "ref", "sha", "run_id", "run_attempt", "workflow_ref")
    }
    require(
        src["repository"] == REPO and env["GITHUB_SERVER_URL"] == "https://github.com",
        "wrong repository",
    )
    require(src["sha"] == checkout and re.fullmatch("[0-9a-f]{40}", checkout), "wrong checkout")
    require(positive(src["run_id"]) and positive(src["run_attempt"]), "invalid run")
    ref = src["ref"]
    if src["event_name"] == "pull_request":
        require(re.fullmatch("refs/pull/[1-9][0-9]*/merge", ref), "not a PR merge")
    else:
        require(src["event_name"] == "push" and ref == "refs/heads/main", "not a main push")
    require(src["workflow_ref"] == f"{REPO}/.github/workflows/web-ci.yml@{ref}", "wrong workflow")
    return src


def check_acceptance(report, expected):
    require(
        report["suites_passed"] is True and set(report["gates"]) == set(expected),
        "incomplete suite report",
    )
    for label, tests in expected.items():
        gate = report["gates"][label]
        require(
            gate["passed"] is True and gate["tests"] == tests and tests, "missing required cases"
        )


def artifact(reference):
    require(positive(reference["id"]) and digest(reference["digest"]), "artifact identity missing")
    return reference


def evidence(job, src, steps):
    # 'success' from a later always() upload cannot hide a missing/failed test.
    for key in STEPS[job].split() + list(UPLOADS[job]):
        step = steps.get(key, {})
        require(
            step.get("outcome") == "success" and step.get("conclusion") == "success",
            f"{job}/{key} incomplete",
        )
    require(steps["checkout"].get("outputs", {}).get("commit") == src["sha"], "wrong checkout step")
    uploads = {}
    for key in UPLOADS[job]:
        values = steps[key]["outputs"]
        uploads[key] = artifact(
            {
                "id": values["artifact-id"],
                "digest": values["artifact-digest"].removeprefix("sha256:"),
            }
        )
    proof = {"job": job, "source": src, "uploads": uploads}
    if job == "frontend":
        value = steps["package"]["outputs"]["manifest_sha256"]
        require(digest(value), "missing image manifest")
        proof["manifest_sha256"] = value
    return proof


def validate_jobs(src, needs, *, staged=False):
    required = CI | ({"staging-qa"} if staged else set())
    require(set(needs) == required, "incomplete dependency list")
    proofs = {}
    seen = set()
    for key in sorted(required):
        job = needs[key]
        require(job["result"] == "success", f"{key} not successful")
        proof = json.loads(job["outputs"]["proof"])
        require(proof["source"] == src and proof["job"] == key, f"{key} origin mismatch")
        require(set(proof["uploads"]) == set(UPLOADS[key]), f"{key} evidence missing")
        for ref in proof["uploads"].values():
            identity = artifact(ref)["id"]
            require(identity not in seen, "duplicate artifact ID")
            seen.add(identity)
        if key == "frontend":
            require(digest(proof["manifest_sha256"]), "invalid image manifest")
        proofs[key] = proof
    return proofs


def image_tag(src):
    return "assistant-ci:sha-" + src["sha"]


def web_info(package):
    with zipfile.ZipFile(package) as archive:
        names = archive.namelist()
        require(
            len(set(names)) == len(names)
            and "index.html" in names
            and any(s.endswith(".js") for s in names),
            "invalid web ZIP",
        )
    return {"zip_sha256": sha256(package), "web_files": len(names)}


def package_candidate(src, directory):
    tag = image_tag(src)
    subprocess.run(
        [
            "docker",
            "build",
            "--label",
            "org.opencontainers.image.revision=" + src["sha"],
            "--tag",
            tag,
            ".",
        ],
        cwd=ROOT,
        check=True,
    )
    seal_candidate(src, directory)


def seal_candidate(src, directory):
    directory.mkdir()
    archive = directory / "image.tar"
    tag = image_tag(src)
    image = subprocess.check_output(
        ["docker", "image", "inspect", tag, "--format", "{{.Id}}"], text=True
    ).strip()
    require(re.fullmatch("sha256:[0-9a-f]{64}", image), "missing Docker image ID")
    subprocess.run(["docker", "save", "-o", str(archive), tag], check=True)
    manifest = {
        "schema": 1,
        "source": src,
        "image_id": image,
        "tag": tag,
        "archive_sha256": sha256(archive),
        **web_info(ZIP),
    }
    write(directory / "manifest.json", manifest)
    output("manifest_sha256", fingerprint(manifest))


def unpack(folder, reference, src, web, dest=None):
    # The download action must return exactly the original, still compressed artifact.
    files = list(folder.iterdir())
    require(
        len(files) == 1 and files[0].is_file() and not files[0].is_symlink(),
        "expected one raw artifact",
    )
    require(sha256(files[0]) == artifact(reference)["digest"], "artifact digest mismatch")
    with zipfile.ZipFile(files[0]) as bundle:
        require(
            sorted(bundle.namelist()) == ["image.tar", "manifest.json"],
            "unexpected bundle contents",
        )
        for member in bundle.infolist():
            limit = 16384 if member.filename == "manifest.json" else 2 * 1024**3
            require(0 < member.file_size <= limit, "invalid bundle member size")
        manifest_bytes = bundle.read("manifest.json")
        with bundle.open("image.tar") as reader:
            if dest is None:
                # Review only needs the content hash. Rehearsal also needs a Docker load file.
                archive_sha256 = hashlib.file_digest(reader, "sha256").hexdigest()
            else:
                archive = dest / "image.tar"
                with archive.open("xb") as writer:
                    shutil.copyfileobj(reader, writer)
                archive_sha256 = sha256(archive)
                with (dest / "manifest.json").open("xb") as writer:
                    writer.write(manifest_bytes)
    manifest = json.loads(manifest_bytes.decode("utf8"))
    expected = {
        "schema": 1,
        "source": src,
        "image_id": manifest["image_id"],
        "tag": image_tag(src),
        "archive_sha256": archive_sha256,
        **web_info(web),
    }
    require(
        encode(manifest) == encode(expected)
        and re.fullmatch("sha256:[0-9a-f]{64}", manifest["image_id"]),
        "manifest, web ZIP or image archive mismatch",
    )
    return manifest


def checked_qa(report, manifest):
    expected = {
        "scope": "isolated-demo",
        "entrypoint": "my-assistant",
        "passed": True,
        "provider_requests": 0,
        "checks": QA_CHECKS,
        "zip_sha256": manifest["zip_sha256"],
        "web_files": manifest["web_files"],
    }
    require(encode(report) == encode(expected), "incomplete isolated QA")


def qa_run(cmd, *, timeout, env=None):
    # A timed-out docker client can leave a created container behind before it prints an ID.
    name = "assistant-qa-" + secrets.token_hex(16)
    try:
        return subprocess.check_output(
            [*cmd[:2], "--name", name, *cmd[2:]], text=True, timeout=timeout, env=env
        )
    except subprocess.TimeoutExpired:
        subprocess.run(
            ["docker", "container", "rm", "--force", name],
            timeout=45,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        raise


def boot_command(cmd, image):
    """Exercise the image's real CMD before running the instrumented checks."""
    container = qa_run(
        cmd
        + [
            "--detach",
            "--log-driver=none",
            "--env",
            "PORT=10000",
            "--env",
            "ASSISTANT_PUBLIC_ORIGIN=https://assistant.invalid",
            "--env",
            "ASSISTANT_TOKEN",
            image,
        ],
        env={**os.environ, "ASSISTANT_TOKEN": secrets.token_urlsafe(32)},
        timeout=90,
    ).strip()
    require(re.fullmatch("[0-9a-f]{64}", container), "expected container ID")
    probe = """
import httpx, time
with httpx.Client(base_url="http://127.0.0.1:10000", headers={"Host":"assistant.invalid"},
                  trust_env=False, timeout=2) as c:
    deadline = time.monotonic() + 25
    while True:
        try:
            page = c.get("/")
            break
        except httpx.ConnectError:
            if time.monotonic() >= deadline:
                raise SystemExit("service unavailable")
            time.sleep(0.2)
    if page.status_code != 200 or b"<html" not in page.content.lower():
        raise SystemExit("missing app")
    if c.get("/api/status").status_code != 401:
        raise SystemExit("expected authentication")
"""
    try:
        subprocess.run(
            ["docker", "exec", container, "python", "-B", "-c", probe], check=True, timeout=45
        )
    finally:
        subprocess.run(
            ["docker", "stop", "--time=5", container],
            check=True,
            timeout=20,
            stdout=subprocess.DEVNULL,
        )


def run_container(directory, manifest):
    image = manifest["image_id"]
    subprocess.run(["docker", "load", "-i", str(directory / "image.tar")], check=True)
    info = json.loads(
        subprocess.check_output(["docker", "image", "inspect", manifest["tag"]], text=True)
    )[0]
    require(
        info["Id"] == image
        and info["Config"].get("Cmd") == ["my-assistant"]
        and not info["Config"].get("Entrypoint")
        and info["Config"]["Labels"]["org.opencontainers.image.revision"]
        == manifest["source"]["sha"],
        "loaded image or revision mismatch",
    )
    cmd = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=96m,mode=1777",
        "--tmpfs",
        "/app/.local-data:rw,noexec,nosuid,size=96m,mode=1777",
    ]
    boot_command(cmd, image)
    for path, target in [
        (ZIP, "verified-web.zip"),
        (ROOT / "scripts/qa_release_container.py", "qa.py"),
    ]:
        staged = directory / target
        shutil.copyfile(path, staged)
        staged.chmod(0o644)
        cmd += ["--volume", f"{staged}:/{target}:ro"]
    cmd += ["--entrypoint", "python", image, "-B", "/qa.py"]
    log = qa_run(cmd, timeout=240)
    return {**json.loads(log), "entrypoint": "my-assistant"}


def fingerprint(proofs):
    return hashlib.sha256(encode(proofs).encode()).hexdigest()


def rehearse(proofs, src, folder):
    reference = proofs["frontend"]["uploads"]["image_upload"]
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        manifest = unpack(folder, reference, src, ZIP, directory)
        require(
            fingerprint(manifest) == proofs["frontend"]["manifest_sha256"],
            "substituted image manifest",
        )
        report = run_container(directory, manifest)
    checked_qa(report, manifest)
    return {
        "source": src,
        "manifest": manifest,
        "image_upload": reference,
        "ci_sha256": fingerprint(proofs),
        "qa": report,
    }


def receipt(src, needs, web):
    proofs = validate_jobs(src, needs, staged=True)
    att = json.loads(needs["staging-qa"]["outputs"]["attestation"])
    ci = {k: proofs[k] for k in CI}
    require(
        att["source"] == src
        and att["ci_sha256"] == fingerprint(ci)
        and att["image_upload"] == ci["frontend"]["uploads"]["image_upload"],
        "stale staging report",
    )
    manifest = att["manifest"]
    require(
        fingerprint(manifest) == ci["frontend"]["manifest_sha256"]
        and manifest["source"] == src
        and manifest["tag"] == image_tag(src)
        and manifest["schema"] == 1
        and digest(manifest["archive_sha256"])
        and re.fullmatch("sha256:[0-9a-f]{64}", manifest["image_id"])
        and all(manifest[k] == v for k, v in web_info(web).items()),
        "invalid staged manifest",
    )
    checked_qa(att["qa"], manifest)
    require(
        hashlib.sha256((encode(att) + "\n").encode()).hexdigest()
        == proofs["staging-qa"]["uploads"]["qa_report"]["digest"],
        "wrong QA artifact bytes",
    )
    # Only the trusted push may enter manual review. Neither outcome grants deployment.
    return {
        "review": "manual-approval-required" if src["event_name"] == "push" else "pr-only",
        "production_enabled": False,
        "proofs": proofs,
        "attestation": att,
    }


def verify_packet(src, decision, qa, folder, expected_digest, web):
    """Audit files against an independently selected main run, without execution or approval."""
    require(src["event_name"] == "push" and src["ref"] == "refs/heads/main", "not reviewable")
    needs = {
        name: {"result": "success", "outputs": {"proof": encode(proof)}}
        for name, proof in decision["proofs"].items()
    }
    needs["staging-qa"]["outputs"]["attestation"] = encode(decision["attestation"])
    require(encode(receipt(src, needs, web)) == encode(decision), "modified review decision")
    qa_ref = decision["proofs"]["staging-qa"]["uploads"]["qa_report"]
    require(sha256(qa) == qa_ref["digest"], "wrong QA download")
    att = decision["attestation"]
    require(att["image_upload"]["digest"] == expected_digest, "untrusted image digest")
    manifest = unpack(folder, att["image_upload"], src, web)
    require(encode(manifest) == encode(att["manifest"]), "wrong manifest download")
    return manifest


def review_packet(args, checkout):
    # The operator supplies an independent Actions identity, never inferred from the packet.
    require(
        all([args.sha, args.run_id, args.attempt, args.packet, args.image_digest]),
        "incomplete review arguments",
    )
    src = source(
        {
            "GITHUB_REPOSITORY": REPO,
            "GITHUB_SERVER_URL": "https://github.com",
            "GITHUB_EVENT_NAME": "push",
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_RUN_ID": args.run_id,
            "GITHUB_RUN_ATTEMPT": args.attempt,
            "GITHUB_SHA": args.sha,
            "GITHUB_WORKFLOW_REF": f"{REPO}/.github/workflows/web-ci.yml@refs/heads/main",
        },
        checkout,
    )
    decision = json.loads((args.packet / "verification.json").read_text(encoding="utf8"))
    manifest = verify_packet(
        src,
        decision,
        args.packet / f"isolated-qa-{args.attempt}.json",
        args.packet / "raw-artifact",
        args.image_digest.removeprefix("sha256:"),
        ZIP,
    )
    print(
        encode(
            {
                "review": "manual-approval-required",
                "production_enabled": False,
                "manifest": manifest,
            }
        )
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["acceptance", "stamp", "package", "verify", "rehearse", "gate", "review"]
    )
    parser.add_argument("--job", choices=sorted(STEPS))
    parser.add_argument("--packet", type=Path)
    parser.add_argument("--sha")
    parser.add_argument("--run-id")
    parser.add_argument("--attempt")
    parser.add_argument("--image-digest")
    args = parser.parse_args()
    if args.action == "acceptance":
        from check_acceptance import GATES

        check_acceptance(
            json.loads(Path(os.environ["ACCEPTANCE_REPORT_PATH"]).read_text(encoding="utf8")), GATES
        )
        return
    checkout = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if args.action == "review":
        review_packet(args, checkout)
        return
    src = source(os.environ, checkout)
    temp = Path(os.environ["RUNNER_TEMP"])
    if args.action == "stamp":
        proof = evidence(args.job, src, json.loads(os.environ["STEPS_JSON"]))
        output("proof", encode(proof))
    elif args.action == "package":
        package_candidate(src, temp / "bundle")
    else:
        needs = json.loads(os.environ["NEEDS_JSON"])
        if args.action == "gate":
            result = receipt(src, needs, ZIP)
            write(temp / "verification.json", result)
            output("production_enabled", encode(result["production_enabled"]))
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as summary:
                print("## " + result["review"], file=summary)
                print("Production disabled. No deployment was requested.", file=summary)
                print(
                    "~~~json",
                    json.dumps(result["attestation"], indent=2),
                    "~~~",
                    sep="\n",
                    file=summary,
                )
            return
        proofs = validate_jobs(src, needs)
        if args.action == "verify":
            output("artifact_id", proofs["frontend"]["uploads"]["image_upload"]["id"])
        elif args.action == "rehearse":
            att = rehearse(proofs, src, temp / "raw-artifact")
            write(temp / f"isolated-qa-{src['run_attempt']}.json", att)
            output("attestation", encode(att))


if __name__ == "__main__":
    try:
        main()
    except (
        KeyError,
        TypeError,
        ValueError,
        OSError,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
    ) as exc:
        # Never dump environment, submitted manifests or provider details to Actions logs.
        reason = str(exc) if type(exc) is ValueError else type(exc).__name__
        sys.exit("Delivery rejected: " + reason)

import asyncio
import hashlib
import json
import os
from zipfile import ZipFile

import httpx
import pytest

from scripts import qa_release_container as qa


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    web = tmp_path / "dist"
    (web / "assets").mkdir(parents=True)
    archive = tmp_path / "verified-web.zip"
    with ZipFile(archive, "w") as zipfile:
        for name, content in {
            "index.html": b'<script src="/assets/main.js"></script>',
            "assets/main.js": b"void 0",
            "assets/main.css": b"body{}",
            "assets/test.mp4": bytes(range(64)),
        }.items():
            (web / name).write_bytes(content)
            zipfile.writestr(name, content)
    monkeypatch.setattr(os, "geteuid", lambda: 1000, raising=False)
    monkeypatch.setattr(qa, "ARCHIVE", archive)
    monkeypatch.setattr(qa, "WEB", web)
    monkeypatch.setattr(qa, "DATA", tmp_path)
    return archive


def result(capsys, success=False):
    assert qa.main() == (0 if success else 1)
    captured = capsys.readouterr()
    assert len(captured.out.splitlines()) == 1
    assert "private-fixture" not in captured.out + captured.err
    report = json.loads(captured.out)
    assert report["passed"] is success
    assert not list(qa.DATA.glob("qa-*"))
    return report


def test_http_demo_restart_and_exact_manifest(bundle, monkeypatch, capsys):
    monkeypatch.setenv("CLOUD_API_KEY", "private-fixture")
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    monkeypatch.setenv("ASSISTANT_DATA_DIR", str(qa.DATA / "never-open"))
    assert result(capsys, True) == {
        "scope": "isolated-demo",
        "passed": True,
        "web_files": 4,
        "zip_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
        "checks": [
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
        ],
        "provider_requests": 0,
    }
    assert not (qa.DATA / "never-open").exists()


@pytest.mark.parametrize("problem", ["root", "missing", "corrupt", "extra", "changed", "no_video"])
def test_bad_container_cannot_pass(bundle, problem, monkeypatch, capsys):
    if problem == "root":
        monkeypatch.setattr(os, "geteuid", lambda: 0)
    elif problem == "missing":
        bundle.unlink()
    elif problem == "corrupt":
        bundle.write_bytes(b"private-fixture")
    elif problem == "extra":
        (qa.WEB / "unexpected").touch()
    elif problem == "changed":
        (qa.WEB / "assets/main.js").write_bytes(b"stale")
    else:
        (qa.WEB / "assets/test.mp4").unlink()
        with ZipFile(bundle, "w") as archive:
            for path in qa.WEB.rglob("*"):
                if path.is_file():
                    archive.write(path, path.relative_to(qa.WEB))
    assert "mp4_ranges" not in result(capsys)["checks"]


def test_bad_range_is_rejected(bundle, monkeypatch, capsys):
    original = httpx.Client.get

    def bad_range(client, url, **kwargs):
        if "Range" in kwargs.get("headers", {}):
            return httpx.Response(206, content=bytes(32))
        return original(client, url, **kwargs)

    monkeypatch.setattr(httpx.Client, "get", bad_range)
    assert "mp4_ranges" not in result(capsys)["checks"]


def test_server_failure_is_redacted(bundle, monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise RuntimeError("private-fixture")

    monkeypatch.setattr(qa, "create_app", fail)
    assert "first_turn" not in result(capsys)["checks"]


@pytest.mark.parametrize("problem", ["omitted", "outbound"])
def test_an_incomplete_or_outbound_run_cannot_pass(bundle, monkeypatch, capsys, problem):
    def incomplete(settings, report):
        remaining = qa.CHECKS[1:]
        if problem == "omitted":
            report["checks"].extend(remaining[:-1])
            return
        report["checks"].extend(remaining)

        # No socket: exercise the attempt counter even if the provider catches the exception.
        async def blocked():
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(lambda _: httpx.Response(200))
            ) as client:
                with pytest.raises(RuntimeError):
                    await client.get("https://provider.invalid")

        asyncio.run(blocked())

    monkeypatch.setattr(qa, "rehearse", incomplete)
    report = result(capsys)
    assert report["provider_requests"] == (1 if problem == "outbound" else 0)
    assert report["failed_check"] == ("runtime" if problem == "outbound" else "subscriber_disabled")

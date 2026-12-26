"""Run inside the non-root release image with an isolated network and disposable data."""

import hashlib
import json
import os
import secrets
import socket
import time
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4
from zipfile import ZipFile

import httpx
import uvicorn
from fastapi.testclient import TestClient
from gateway.api import create_app
from gateway.config import Settings
from gateway.subscriptions import Subscriptions

ARCHIVE = Path("/verified-web.zip")
WEB = Path("/app/apps/web/dist")
DATA = Path("/app/.local-data")
ORIGIN = "https://assistant.invalid"
CHECKS = (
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
)


def require(condition):
    if not condition:
        raise ValueError("Container check failed")


@contextmanager
def serve(settings):
    """Exercise the installed Gateway over TCP. Only the test socket is bound."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        app = create_app(replace(settings, port=port))
        server = uvicorn.Server(
            uvicorn.Config(
                app, log_config=None, access_log=False, lifespan="on", timeout_graceful_shutdown=2
            )
        )
        worker = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                require(worker.is_alive() and time.monotonic() < deadline)
                time.sleep(0.01)
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}",
                trust_env=False,
                timeout=10,
                headers={"Host": "assistant.invalid", "Origin": ORIGIN},
            ) as client:
                yield client
        finally:
            server.should_exit = True
            worker.join(5)
            require(not worker.is_alive())


def verify_files(client, report):
    with ARCHIVE.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        with ZipFile(stream) as archive:
            names = archive.namelist()
            files = {p.relative_to(WEB).as_posix() for p in WEB.rglob("*") if p.is_file()}
            require(len(names) == len(files) and set(names) == files and "index.html" in files)
            require(any(name.endswith(".js") for name in names))
            videos = []
            for name in names:
                route = "/" if name == "index.html" else "/" + quote(name)
                response = client.get(route)
                require(response.status_code == 200 and response.content == archive.read(name))
                if name.endswith(".mp4"):
                    videos.append((route, response.content[:32]))
    report.update(zip_sha256=digest, web_files=len(names))
    report["checks"].append("web_files")
    require(videos)
    for route, prefix in videos:
        part = client.get(route, headers={"Range": "bytes=0-31"})
        require(len(prefix) == 32 and part.status_code == 206 and part.content == prefix)
    report["checks"].append("mp4_ranges")


def demo_only(client, owner):
    status = client.get("/api/status", headers=owner)
    require(status.status_code == 200)
    info = status.json()
    require(
        info["deployment"] == "cloud"
        and info["default_service"] == info["llm"] == "demo"
        and info["tts"] == info["stt"] == "none"
        and info["cloud_enabled"] is False
        and [s["id"] for s in info["services"] if s["available"]] == ["demo"]
    )
    denied = client.post(
        "/api/sessions", headers=owner, json={"mode": "assistant", "service": "cloud"}
    )
    require(denied.status_code == 503)


def first_turn(client, owner):
    created = client.post("/api/sessions", headers=owner, json={"mode": "assistant"})
    require(created.status_code == 201 and created.json()["service"] == "demo")
    path = f"/api/sessions/{created.json()['id']}"
    message = "synthetic demo check"
    turn = client.post(path + "/turns", headers=owner, json={"text": message})
    require(turn.status_code == 202)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        snapshot = client.get(path + "/turns/" + turn.json()["id"], headers=owner).json()
        if snapshot["status"] == "completed":
            segments = snapshot["segments"]
            require(segments and all(s["text"] and s["audio_id"] is None for s in segments))
            history = client.get(path + "/history", headers=owner).json()
            require(
                len(history) == 2
                and history[0] == {"role": "user", "content": message}
                and history[1]["role"] == "assistant"
                and json.loads(history[1]["content"])["segments"][0]["text"] == segments[0]["text"]
            )
            return path, history
        require(snapshot["status"] in {"thinking", "synthesizing"})
        time.sleep(0.02)
    raise TimeoutError


def rehearse(settings, report):
    checks = report["checks"]
    key, _ = Subscriptions(settings.data_dir).grant("fixture", "synthetic-receipt")
    owner = {"Authorization": "Bearer " + settings.token}
    buyer = {"Authorization": "Bearer " + key}
    member = "/api/subscribers/me"
    with serve(settings) as client:
        verify_files(client, report)
        # A loopback TCP client cannot represent a remote peer for this check.
        with TestClient(
            create_app(settings),
            base_url=f"http://localhost:{settings.port}",
            client=("203.0.113.10", 50000),
        ) as remote:
            require(remote.get("/").status_code == 400)
        checks.append("host_guard")
        require(client.get("/api/status").status_code == 401)
        require(client.get(member).status_code == 401)
        checks.append("guest_auth")
        demo_only(client, owner)
        checks.append("demo_only")
        require(client.get(member, headers=owner).status_code == 401)
        require(client.get("/api/status", headers=buyer).status_code == 401)
        checks.append("role_isolation")
        path, history = first_turn(client, owner)
        checks.append("first_turn")

    # Demo as the default still permits subscriber cloud inference if both fields remain.
    # Inspect availability only. No turn is sent during this configuration.
    with serve(replace(settings, cloud_api_key="fixture", cloud_model="fixture")) as client:
        observed = client.get(member, headers=buyer).json()
        require(observed["service"] == "cloud" and observed["dialogue_available"] is True)

    with serve(settings) as client:
        demo_only(client, owner)
        require(client.get(path + "/history", headers=owner).json() == history)
        checks.append("restart_restore")
        current = client.get(member, headers=buyer).json()
        require(
            current["active"] is True
            and current["service"] == "demo"
            and current["dialogue_available"] is False
            and current["speech_available"] is False
        )
        dialogue = "/api/subscribers/dialogue/assistant/seorin"
        request = {"request_id": str(uuid4()), "text": "fixture", "style": "calm"}
        require(client.post(dialogue, headers=buyer, json=request).status_code == 503)
        require(client.get(dialogue, headers=buyer).json() == [])
        checks.append("subscriber_disabled")


def main():
    report = {"scope": "isolated-demo", "passed": False, "checks": []}
    # All external Gateway providers use async HTTPX. The QA client is synchronous.
    with patch("httpx.AsyncClient.send", side_effect=RuntimeError) as outbound:
        try:
            require(os.geteuid() != 0)
            report["checks"].append("non_root")
            with TemporaryDirectory(prefix="qa-", dir=DATA) as folder:
                settings = Settings(
                    web_dir=WEB,
                    data_dir=Path(folder),
                    token=secrets.token_hex(32),
                    host="0.0.0.0",
                    public_origin=ORIGIN,
                    cloud_base_url="https://provider.invalid/v1",
                )
                rehearse(settings, report)
            require(not outbound.called and tuple(report["checks"]) == CHECKS)
            report["passed"] = True
        except Exception:
            # Never echo exceptions, response bodies, headers or credentials to CI.
            report["failed_check"] = next(
                (name for name in CHECKS if name not in report["checks"]), "runtime"
            )
        report["provider_requests"] = outbound.call_count
    print(json.dumps(report))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

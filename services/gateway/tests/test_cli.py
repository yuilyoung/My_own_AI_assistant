import asyncio
import os
import socket
import subprocess
import sys
from pathlib import Path
from threading import Event

from gateway import cli
from gateway.config import Settings


def test_bind_failure_does_not_advertise_a_pairing_url(tmp_path):
    env = {
        key: os.environ[key]
        for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP")
        if key in os.environ
    }
    env.update(
        PYTHONPATH=str(Path(cli.__file__).resolve().parents[1]),
        ASSISTANT_DATA_DIR=str(tmp_path),
        ASSISTANT_TOKEN="fixture-pairing-token-" + "x" * 24,
    )
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        env["ASSISTANT_PORT"] = str(listener.getsockname()[1])
        result = subprocess.run(
            [sys.executable, "-m", "gateway.cli"],
            env=env,
            capture_output=True,
            check=False,
            text=True,
            timeout=15,
        )
    assert result.returncode != 0
    assert "address" in result.stderr and str(env["ASSISTANT_PORT"]) in result.stderr
    assert "/#token=" not in result.stdout


def test_local_launcher_announces_pairing_and_opens_browser_after_startup(monkeypatch, capsys):
    ready = Event()
    urls = []

    async def startup(server, sockets=None):
        assert not urls
        assert capsys.readouterr().out == ""
        server.started = True

    def run(server):
        assert server.config.port == 8877
        asyncio.run(server.startup())
        assert ready.wait(2)

    def open_browser(url):
        urls.append(url)
        ready.set()

    monkeypatch.setattr(Settings, "from_env", lambda: Settings(token="t" * 40, port=8877))
    monkeypatch.setattr(cli, "create_app", lambda settings: object())
    monkeypatch.setattr(cli.uvicorn.Server, "startup", startup)
    monkeypatch.setattr(cli.uvicorn.Server, "run", run)
    monkeypatch.setattr("webbrowser.open", open_browser)

    cli.main(["--open-browser"])

    assert urls == ["http://127.0.0.1:8877/"]
    assert "http://127.0.0.1:8877/#token=" in capsys.readouterr().out

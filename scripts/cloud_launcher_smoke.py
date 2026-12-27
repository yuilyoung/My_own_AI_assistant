"""Exercise the launcher in Chromium and reach a disposable local Gateway."""

import argparse
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "deploy/assistant-launcher"
GATEWAY = "http://127.0.0.1:8765"


@contextmanager
def vercel_static_mirror():
    config = json.loads((LAUNCHER / "vercel.json").read_text(encoding="utf-8"))
    headers = config["headers"][0]["headers"]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            paths = {"/": ("index.html", "text/html"), "/site.css": ("site.css", "text/css")}
            name, mime = paths.get(path, ("404.html", "text/html"))
            data = (LAUNCHER / config["outputDirectory"] / name).read_bytes()
            self.send_response(200 if path in paths else 404)
            self.send_header("content-type", mime + "; charset=utf-8")
            self.send_header("content-length", str(len(data)))
            for header in headers:
                self.send_header(header["key"], header["value"])
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def gateway(web):
    with socket.socket() as reservation:
        reservation.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        reservation.bind(("127.0.0.1", 8765))
    token = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory(prefix="assistant-cloud-smoke-") as state:
        env = {
            key: os.environ[key]
            for key in ("PATH", "LANG", "SystemRoot", "WINDIR", "TEMP", "TMP")
            if key in os.environ
        }
        env.update(
            PYTHONPATH=str(ROOT / "services"),
            ASSISTANT_HOST="127.0.0.1",
            ASSISTANT_PORT="8765",
            ASSISTANT_DATA_DIR=state,
            ASSISTANT_WEB_DIR=str(web),
            ASSISTANT_TOKEN=token,
            LLM_PROVIDER="demo",
            LOCAL_LLM_ENABLED="true",
            OLLAMA_URL="http://127.0.0.1:1",
            STT_PROVIDER="none",
            TTS_PROVIDER="none",
        )
        proc = subprocess.Popen(
            [sys.executable, "-m", "gateway.cli"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            with httpx.Client(trust_env=False, timeout=2) as client:
                for _ in range(100):
                    if proc.poll() is not None:
                        raise RuntimeError("Temporary Gateway exited")
                    try:
                        if client.get(GATEWAY + "/").status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.1)
                else:
                    raise TimeoutError("Temporary Gateway was not ready")
            yield token, Path(state), env
        finally:
            proc.terminate()
            proc.wait(timeout=15)


def check_browser(launcher, token, state, env, chromium, mode):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=chromium, args=["--disable-background-networking"]
        )
        for profile, viewport in (
            ("desktop", {"width": 1280, "height": 800}),
            ("mobile-viewport", {"width": 390, "height": 844}),
        ):
            con = browser.new_context(viewport=viewport, service_workers="block")
            requests = []
            external = []

            def guard(route):
                u = urlsplit(route.request.url)
                origin = f"{u.scheme}://{u.netloc}"
                if origin not in (launcher, GATEWAY):
                    external.append(u.hostname)
                    route.abort("blockedbyclient")
                    return
                requests.append((origin, u.path, route.request))
                route.continue_()

            con.route("**/*", guard)
            page = con.new_page()
            page_errors = []
            page.on("pageerror", lambda error: page_errors.append(type(error).__name__))
            root = page.goto(launcher + "/#token=unused-synthetic-fragment")
            assert root and root.status == 200
            assert root.headers.get("referrer-policy") == "no-referrer"
            assert "connect-src 'none'" in root.headers.get("content-security-policy", "")
            expect(page.get_by_role("heading", name="내 PC의 AI 비서 열기")).to_be_visible()
            expect(page.locator("input, form, script, iframe")).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            assert page.request.get(launcher + "/api/status").status == 404
            expect(page.get_by_role("link", name="설치 안내")).to_be_visible()
            page.get_by_role("link", name="PC에서 AI 비서 열기").click()
            expect(page).to_have_url(GATEWAY + "/")
            expect(page.get_by_label("연결 토큰", exact=True)).to_have_value("")
            connection = [req for host, path, req in requests if host == GATEWAY and path == "/"]
            assert connection and not connection[0].all_headers().get("referer")
            with httpx.Client(trust_env=False) as http:
                header = {"Authorization": f"Bearer {token}", "Origin": launcher}
                assert http.get(GATEWAY + "/api/status", headers=header).status_code == 403
            page.get_by_label("연결 토큰", exact=True).fill(token)
            page.get_by_role("button", name="연결", exact=True).click()
            expect(page.get_by_text("대화 준비됨", exact=True)).to_be_visible(timeout=12000)
            page.get_by_label("메시지", exact=True).fill("로컬 연결 시험")
            with page.expect_response(
                lambda response: (
                    response.request.method == "POST"
                    and urlsplit(response.url).path.endswith("/turns")
                )
            ) as turn:
                page.get_by_role("button", name="전송", exact=True).click()
            assert turn.value.status == 202
            expect(
                page.get_by_role("log", name="대화 내용").get_by_text(
                    "연결 확인용 고정 응답", exact=False
                )
            ).to_be_visible(timeout=12000)
            demo_memory = "정적 시작 시험의 데모 전용 기억"
            page.get_by_label("기억할 내용", exact=True).fill(demo_memory)
            page.get_by_role("button", name="기억 저장", exact=True).click()
            expect(page.get_by_role("listitem").filter(has_text=demo_memory)).to_be_visible()
            page.get_by_label("LLM 서비스", exact=True).select_option("local")
            expect(page.get_by_text("대화 준비됨", exact=True)).to_be_visible()
            local_memory = f"백업 선택 시험 {profile}"
            page.get_by_label("기억할 내용", exact=True).fill(local_memory)
            page.get_by_role("button", name="기억 저장", exact=True).click()
            expect(page.get_by_role("listitem").filter(has_text=local_memory)).to_be_visible()
            local_listing = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gateway.memory_backup",
                    "list-local",
                    "--data-dir",
                    str(state),
                ],
                cwd=ROOT,
                env=env,
                capture_output=True,
                check=True,
                timeout=12,
                encoding="utf-8",
            ).stdout
            assert local_memory in local_listing and demo_memory not in local_listing
            assert not external and not page_errors
            assert all(
                "authorization" not in req.all_headers()
                for host, _, req in requests
                if host == launcher
            )
            assert all(
                not path.startswith("/api/") for host, path, _ in requests if host == launcher
            )
            print(
                json.dumps(
                    {
                        "mode": mode,
                        "profile": profile,
                        "chromium": browser.version,
                        "launcher": 200,
                        "launcher_api": 404,
                        "foreign_origin": 403,
                        "handoff": "navigation-without-referrer-or-token",
                        "gateway_turn": 202,
                        "backup_cli_selects_only_local_memory": True,
                        "external_requests": len(external),
                        "page_errors": len(page_errors),
                    }
                ),
                flush=True,
            )
            con.close()
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher-url", help="Optional Wrangler URL on 127.0.0.1")
    parser.add_argument("--web-dir", type=Path, default=ROOT / "apps/web/dist")
    parser.add_argument("--chromium", default=os.getenv("SMOKE_BROWSER_EXECUTABLE"))
    args = parser.parse_args()
    web = args.web_dir.resolve()
    if not (web / "index.html").is_file():
        parser.error("Build the existing web app first, or pass its verified dist directory")
    launcher = args.launcher_url
    if launcher:
        u = urlsplit(launcher)
        if (
            u.scheme != "http"
            or u.hostname != "127.0.0.1"
            or u.username
            or u.password
            or u.path
            or u.query
            or u.fragment
            or not u.port
            or u.port == 8765
        ):
            parser.error("Use a different 127.0.0.1 HTTP origin without a path")
    with gateway(web) as (token, state, env):
        if launcher:
            check_browser(launcher, token, state, env, args.chromium, "worker-local")
        else:
            with vercel_static_mirror() as mirror:
                check_browser(mirror, token, state, env, args.chromium, "vercel-static-mirror")


if __name__ == "__main__":
    main()

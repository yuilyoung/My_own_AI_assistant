"""Cloud launcher stays a standalone static handoff to the user's PC."""

import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

LAUNCHER = Path(__file__).resolve().parents[3] / "deploy/assistant-launcher"
PUBLIC = LAUNCHER / "public"
WINDOWS_APP = "http://127.0.0.1:8765/"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = []
        self.feed((PUBLIC / "index.html").read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


def test_static_launcher_only_navigates_on_user_action():
    page = Page()
    for tag, attrs in page.elements:
        assert tag not in {"script", "form", "input", "iframe", "video", "audio", "img", "object"}
        assert not any(key.startswith("on") for key in attrs)
        assert "src" not in attrs
        assert attrs.get("http-equiv", "").lower() != "refresh"
    links = [attrs for tag, attrs in page.elements if tag == "a"]
    assert len(links) == 2
    assert links[0]["href"] == WINDOWS_APP
    assert links[1]["href"].startswith("https://github.com/yuilyoung/My_own_AI_assistant#")
    assert all("noreferrer" in a["rel"].split() and "ping" not in a for a in links)
    styles = [attrs.get("href") for tag, attrs in page.elements if tag == "link"]
    assert styles == ["/site.css"]
    css = (PUBLIC / "site.css").read_text(encoding="utf-8").lower()
    assert "@import" not in css and "url(" not in css
    assert all(not urlsplit(link["href"]).query for link in links)
    assert not (PUBLIC / "api").exists()


def test_host_configuration_has_identical_security_headers_and_no_api_runtime():
    vercel = json.loads((LAUNCHER / "vercel.json").read_text(encoding="utf-8"))
    worker = json.loads((LAUNCHER / "wrangler.json").read_text(encoding="utf-8"))
    assert set(vercel) == {
        "$schema",
        "framework",
        "outputDirectory",
        "headers",
        "buildCommand",
        "installCommand",
        "git",
    }
    assert vercel["framework"] is None
    assert vercel["buildCommand"] == vercel["installCommand"] == ""
    assert vercel["git"] == {"deploymentEnabled": False}
    assert vercel["outputDirectory"] == "public"
    assert len(vercel["headers"]) == 1
    assert vercel["headers"][0]["source"] == "/(.*)"
    common = {header["key"]: header["value"] for header in vercel["headers"][0]["headers"]}
    pattern, *lines = (PUBLIC / "_headers").read_text(encoding="utf-8").splitlines()
    assert pattern == "/*"
    assert dict(line.strip().split(": ", 1) for line in lines) == common
    assert set(common["Content-Security-Policy"].split("; ")) >= {
        "default-src 'none'",
        "connect-src 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    }
    assert common["Referrer-Policy"] == "no-referrer"
    assert "microphone=()" in common["Permissions-Policy"]
    assert set(worker) == {"$schema", "name", "compatibility_date", "assets", "observability"}
    assert worker["assets"] == {"directory": "./public", "not_found_handling": "none"}
    assert sorted(path.name for path in PUBLIC.iterdir()) == [
        "404.html",
        "_headers",
        "index.html",
        "site.css",
    ]

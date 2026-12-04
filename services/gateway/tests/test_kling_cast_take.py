import base64
import hashlib
import hmac
import json

import httpx
import pytest

from scripts import kling_cast_take as kling


def test_jwt_uses_the_kling_auth_contract():
    head, claims, signature = kling.token("test-key", "test-secret", 100).split(".")
    assert json.loads(base64.urlsafe_b64decode(claims + "==")) == {
        "iss": "test-key",
        "nbf": 95,
        "exp": 1900,
    }
    digest = hmac.digest(b"test-secret", f"{head}.{claims}".encode(), hashlib.sha256)
    assert base64.urlsafe_b64decode(signature + "==") == digest


def test_timed_out_submission_is_never_automatically_repeated(tmp_path):
    sent = []

    def timeout(request):
        sent.append(request)
        raise httpx.ReadTimeout("response lost")

    with httpx.Client(transport=httpx.MockTransport(timeout), base_url=kling.BASE) as api:
        job = tmp_path / "frame.json"
        with pytest.raises(httpx.ReadTimeout):
            kling.submit(api, job, "frame", {"prompt": "frame"})
        with pytest.raises(ValueError, match="receipt"):
            kling.submit(api, job, "frame", {"prompt": "frame"})
        assert len(sent) == 1
        assert json.loads(job.read_text())["task_id"] is None


def test_motion_and_speech_resolve_the_same_recording_and_video(tmp_path):
    source = tmp_path / "motion.json"
    source.write_text(
        json.dumps({"stage": "motion", "actor": "isol", "take": "intro", "video_id": "clip-1"})
    )
    data = kling.speech_payload("isol", "intro", source, None)
    assert data["input"]["mode"] == "audio2video"
    assert data["input"]["video_id"] == "clip-1"
    assert (
        base64.b64decode(data["input"]["audio_file"])
        == (kling.WEB / "audio/isol-intro.mp3").read_bytes()
    )
    with pytest.raises(ValueError):
        kling.speech_payload("hana", "intro", source, None)
    assert all(kling.audio_path(a, t).is_file() for a in kling.CAST for t in kling.LINES)


def test_recovery_uses_get_and_confirms_task_identity(tmp_path):
    job = tmp_path / "motion.json"
    job.write_text(json.dumps({"stage": "motion", "task_id": None}))

    def wrong(request):
        assert request.method == "GET"
        assert request.url.path == "/v1/videos/image2video/task-2"
        return httpx.Response(
            200, json={"code": 0, "data": {"task_id": "different", "task_status": "processing"}}
        )

    with httpx.Client(transport=httpx.MockTransport(wrong), base_url=kling.BASE) as api:
        with pytest.raises(ValueError, match="task ID"):
            kling.fetch(api, job, None, "task-2")
    assert json.loads(job.read_text())["task_id"] is None


def test_native_job_is_fetched_without_resubmitting_and_downloads_separately(tmp_path, monkeypatch):
    job = tmp_path / "actor" / "motion-intro.json"
    out = tmp_path / "intro.mp4"
    calls = []

    def endpoint(request):
        calls.append((request.method, request.url.path))
        data = {"task_id": "task-1"}
        if request.method == "GET":
            data.update(
                task_status="succeed",
                task_result={
                    "videos": [
                        {"id": "video-1", "url": "https://cdn.example/take.mp4?signature=private"}
                    ]
                },
            )
        return httpx.Response(200, json={"code": 0, "data": data})

    def cdn(method, url, **kwargs):
        assert method == "GET" and httpx.URL(url).host == "cdn.example"
        assert "headers" not in kwargs and "auth" not in kwargs
        from contextlib import nullcontext

        return nullcontext(httpx.Response(200, content=b"\x00\x00\x00\x18ftypmp42"))

    monkeypatch.setattr(httpx, "stream", cdn)
    with httpx.Client(transport=httpx.MockTransport(endpoint), base_url=kling.BASE) as api:
        assert kling.submit(api, job, "motion", {}, "isol", "intro") == "task-1"
        assert kling.fetch(api, job, out) == "succeed"
    assert out.read_bytes()[4:8] == b"ftyp"
    assert calls == [("POST", "/v1/videos/image2video"), ("GET", "/v1/videos/image2video/task-1")]
    assert json.loads(job.read_text())["video_id"] == "video-1"
    assert "signature" not in job.read_text()


def test_cli_defaults_to_offline_and_motion_workflow_uses_reference(monkeypatch, tmp_path, capsys):
    def forbid_network(*args, **kwargs):
        raise AssertionError("Offline authoring must not call Kling")

    monkeypatch.setattr(httpx, "Client", forbid_network)
    monkeypatch.delenv("KLING_ACCESS_KEY", raising=False)
    monkeypatch.delenv("KLING_SECRET_KEY", raising=False)
    kling.main(["speech", "hana", "intro", "--video-url", "https://cdn.example/intro?key=private"])
    preview = capsys.readouterr().out
    assert "hana-intro.mp3" in preview and "private" not in preview
    kling.main(["motion-guide", "doyun", "wave", "body.png", "guide.mp4"])
    graph = json.loads(capsys.readouterr().out)
    node = graph["3"]
    assert node["class_type"] == "KlingMotionControl"
    assert node["inputs"]["reference_video"] == ["2", 0]
    assert node["inputs"]["reference_image"] == ["1", 0]
    assert node["inputs"]["keep_original_sound"] is False

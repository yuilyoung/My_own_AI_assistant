"""Author an individual cast take with Kling's native API. Run with --help for examples.

Native API and authentication:
https://github.com/KlingAIResearch/ComfyUI-KLingAI-API/tree/af14fd116f83c1d505edd77ca6c7412306412004/py
Motion transfer via the ComfyUI partner node:
https://github.com/Comfy-Org/ComfyUI/blob/9e7bef501473f86a55fa6a2a6b8eb651e0f1ceac/comfy_api_nodes/nodes_kling.py#L2033-L2128
"""

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

import httpx

BASE = "https://api.klingai.com"
WEB = Path(__file__).resolve().parents[1] / "apps/web/src"
ENDPOINTS = {
    "frame": "/v1/images/generations",
    "motion": "/v1/videos/image2video",
    "speech": "/v1/videos/lip-sync",
}
CAST = {
    "hana": "a Korean high school student with long dark hair and a small star barrette, in a "
    "shell-pink blouse, open pearl-trimmed ivory boucle jacket, raspberry pleated skirt, "
    "ivory socks and burgundy Mary Janes, styled for a contemporary idol editorial",
    "isol": "a Korean university student in an open pale blue shirt, white top, dark blue jeans "
    "and white sneakers",
    "seorin": "a Korean office worker in her thirties with a neat side-parted bob and small pearl "
    "studs, wearing a tailored blue news anchor jacket over an ivory blouse, a straight navy midi "
    "skirt and black low-heel pumps, styled for a contemporary Korean broadcast portrait",
    "doyun": "a Korean high school student in a navy piped blazer, white shirt and blue striped "
    "tie, gray trousers and black loafers",
    "jihu": "a Korean university student in a cream cable-knit sweater, blue jeans and white sneakers",
    "hyeonu": "a Korean office worker in his thirties in a charcoal zip cardigan, dark gray crewneck "
    "T-shirt, charcoal trousers and black lace-up shoes",
}
LINES = ("greeting", "intro", "dialogue")
SHOTS = {
    "idle": "Stand at ease, blink once, breathe quietly. Shift weight a little through the hips.",
    "greeting": "Meet the lens and smile. Gaze lowers, the chin dips slightly, hips hinge and the "
    "upper body follows a beat later. Keep the lips visible. Pause, straighten, regain eye contact.",
    "intro": "Hold eye contact and briefly bring one relaxed hand toward the chest, then lower it.",
    "dialogue": "Listen, incline the head slightly, open one palm, settle and look to the listener.",
    "bow": "Blink, lower the gaze and start a small nod. A beat later hinge at the hips and let the "
    "rib cage follow. Feet planted, knees soft. Pause, rise from the hips, then lift the gaze.",
    "wave": "Shift weight slightly, lift one upper arm, bend the elbow. The forearm rises, then the "
    "wrist and relaxed fingers trace two small arcs. Lower the elbow and let fingers settle.",
    "point": "Glance to one side, rotate the shoulder, extend the elbow, align the wrist, extend "
    "one index finger last. Relax the hand and return the gaze to camera.",
    "tilt": "Look toward the listener, incline the head slightly. Counterbalance subtly through the "
    "upper spine while keeping the shoulders loose; return to neutral.",
    "nod": "Dip the chin once around the base of the skull, let the upper spine follow, settle.",
}
FRAMING = (
    "Locked eye-level camera, one continuous photographic head-to-toe shot with both shoes "
    "and a little floor visible throughout. Preserve the exact face, hair, outfit, fingers, "
    "body proportions, and background. Quiet natural light. Start and finish at ease."
)


def encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def token(key, secret, now):
    header = encode(b'{"alg":"HS256","typ":"JWT"}')
    claims = encode(json.dumps({"iss": key, "nbf": now - 5, "exp": now + 1800}).encode())
    message = header + b"." + claims
    return (message + b"." + encode(hmac.digest(secret.encode(), message, "sha256"))).decode()


def image_input(path):
    if path.stat().st_size > 10_000_000:
        raise ValueError("Use a PNG or JPEG smaller than 10 MB")
    data = path.read_bytes()
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        data = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                "pipe:0",
                "-frames:v",
                "1",
                "-f",
                "image2pipe",
                "-c:v",
                "png",
                "pipe:1",
            ],
            input=data,
            capture_output=True,
            check=True,
        ).stdout
    if len(data) > 10_000_000 or not data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        raise ValueError("Use a PNG, JPEG or WebP convertible to a PNG under 10 MB")
    return base64.b64encode(data).decode()


def audio_path(actor, take):
    folder = "audio" if actor in ("hana", "isol", "seorin") and take != "dialogue" else "audio3d"
    return WEB / folder / f"{actor}-{take}.mp3"


def https_url(value):
    if not isinstance(value, str):
        raise ValueError("Expected an HTTPS media URL")
    url = httpx.URL(value)
    if url.scheme != "https" or not url.host or url.userinfo:
        raise ValueError("Expected an HTTPS media URL without embedded account credentials")
    return str(url)


def speech_payload(actor, take, source, video_url):
    inputs = {
        "mode": "audio2video",
        "audio_type": "file",
        "audio_file": base64.b64encode(audio_path(actor, take).read_bytes()).decode(),
    }
    if video_url:
        inputs["video_url"] = https_url(video_url)
    else:
        motion = json.loads(source.read_text())
        if (motion.get("stage"), motion.get("actor"), motion.get("take")) != (
            "motion",
            actor,
            take,
        ):
            raise ValueError("Select the matching character and motion take")
        if not motion.get("video_id"):
            raise ValueError(
                "Fetch the completed motion take. If it has no video ID, use --video-url."
            )
        inputs["video_id"] = motion["video_id"]
    return {"input": inputs}


def build_payload(args):
    if args.stage == "speech":
        return speech_payload(args.actor, args.take, args.motion_receipt, args.video_url)
    if args.stage == "frame":
        return {
            "model_name": "kling-v1-5",
            "image": image_input(args.image),
            "image_reference": "face",
            "human_fidelity": 0.8,
            "n": 1,
            "aspect_ratio": "9:16",
            "prompt": f"Full-body photographic casting still of the person in the reference, "
            f"{CAST[args.actor]}. Preserve their face, hairstyle and apparent age. "
            "Stand comfortably on a floor, arms down, facing camera. "
            "Head, hands, both feet and a margin at the frame edges clearly visible.",
        }
    # All shipped recordings are under 10 s. Give the mouth and body that full time before sync.
    return {
        "model_name": "kling-v2-1",
        "image": image_input(args.image),
        "mode": "pro",
        "duration": "10" if args.take in LINES else "5",
        "prompt": motion_prompt(args.take),
    }


def motion_prompt(take):
    return f"{FRAMING} {SHOTS[take]} Neck length stays constant, the jaw overlaps the collar naturally."


def checked_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", value):
        raise ValueError("Expected a Kling task ID")
    return value


def response_data(response):
    if response.status_code != 200:
        raise ValueError(f"Kling returned HTTP {response.status_code}")
    body = response.json()
    if not isinstance(body, dict):
        raise ValueError("Expected a Kling response object")
    if body.get("code", 0) != 0 or not isinstance(body.get("data"), dict):
        raise ValueError(f"Kling returned an invalid task response (code {body.get('code')})")
    return body["data"]


def write_receipt(job, receipt, *, create=False):
    with tempfile.NamedTemporaryFile(dir=job.parent, mode="w", delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(receipt, stream)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        if create:
            # Publish the complete receipt atomically. Only one concurrent submitter can win.
            os.link(temp, job)
        else:
            os.replace(temp, job)
    finally:
        temp.unlink(missing_ok=True)


def submit(api, job, stage, payload, actor=None, take=None):
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    receipt = {"stage": stage, "actor": actor, "take": take, "sha256": digest, "task_id": None}
    job.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        write_receipt(job, receipt, create=True)
    except FileExistsError as exc:
        raise ValueError(f"Job already has a receipt at {job}. Use fetch to resume.") from exc
    # Never retry POST. A dropped response can represent an accepted, billable request.
    data = response_data(api.post(ENDPOINTS[stage], json=payload))
    receipt["task_id"] = checked_id(data.get("task_id"))
    write_receipt(job, receipt)
    return receipt["task_id"]


def download(url, destination, stage):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        # Signed CDN requests must never carry the API client's Authorization header.
        with httpx.stream("GET", https_url(url), timeout=90) as response, temp.open("wb") as out:
            if response.status_code != 200:
                raise ValueError(f"Media download returned HTTP {response.status_code}")
            for chunk in response.iter_bytes():
                out.write(chunk)
                if out.tell() > 150_000_000:
                    raise ValueError("Unexpectedly large Kling result")
        with temp.open("rb") as media:
            signature = media.read(16)
        if stage == "frame":
            if not signature.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
                raise ValueError("Expected a JPEG or PNG frame")
        elif signature[4:8] != b"ftyp":
            raise ValueError("Expected MP4 video")
        os.replace(temp, destination)
    finally:
        temp.unlink(missing_ok=True)


def fetch(api, job, output, recover_id=None):
    receipt = json.loads(job.read_text())
    stage = receipt["stage"]
    known_id = receipt.get("task_id")
    if known_id and recover_id and known_id != recover_id:
        raise ValueError("Recovery task ID differs from the recorded ID")
    if not known_id and not recover_id:
        raise ValueError(
            "Submission outcome is unknown. Find its task ID in Kling, then fetch "
            "using --recover-id to resume without submitting again."
        )
    task_id = checked_id(known_id or recover_id)
    data = response_data(api.get(f"{ENDPOINTS[stage]}/{task_id}"))
    if data.get("task_id") != task_id:
        raise ValueError("Kling returned a different task ID")
    status = data.get("task_status")
    if status not in ("submitted", "processing", "succeed", "failed"):
        raise ValueError("Unrecognized Kling job status")
    receipt.update(task_id=task_id, status=status)
    if status == "succeed":
        key = "images" if stage == "frame" else "videos"
        result = data.get("task_result")
        results = result.get(key) if isinstance(result, dict) else None
        if not isinstance(results, list) or len(results) != 1 or not isinstance(results[0], dict):
            raise ValueError("Expected one Kling result")
        media_url = https_url(results[0].get("url", ""))
        if stage != "frame" and results[0].get("id"):
            receipt["video_id"] = checked_id(results[0]["id"])
        if output:
            download(media_url, output, stage)
    write_receipt(job, receipt)
    return status


def guide_workflow(args):
    inputs = {
        "reference_image": ["1", 0],
        "reference_video": ["2", 0],
        "prompt": motion_prompt(args.take),
        "keep_original_sound": False,
        "character_orientation": "image",
        "mode": "pro",
        "model": "kling-v2-6",
    }
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": args.image_name}},
        "2": {"class_type": "LoadVideo", "inputs": {"file": args.guide_name}},
        "3": {"class_type": "KlingMotionControl", "inputs": inputs},
        "4": {
            "class_type": "SaveVideo",
            "inputs": {
                "video": ["3", 0],
                "format": "auto",
                "format.codec": "auto",
                "filename_prefix": f"cast/{args.actor}-{args.take}",
            },
        },
    }


def parser():
    cli = argparse.ArgumentParser(
        description="Produce individual photographic character takes.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples (commands default to offline previews)
  frame isol portrait.webp
  motion isol greeting reviewed-full-body.png
  speech isol greeting --motion-receipt private/isol/motion-greeting.json
  motion-guide isol wave full-body.png hand-wave.mp4 > workflow_api.json
  fetch private/isol/motion-greeting.json --output full-body-greeting.mp4

To submit a single paid native job, set KLING_ACCESS_KEY and KLING_SECRET_KEY in the authoring
shell and add --submit --work-dir private. Reuse the same directory across retries. Fetch checks
the saved task once; repeat while pending. Review the frame against the original card before motion.
A motion-guide exports a ComfyUI API-format workflow. Put the named files in ComfyUI/input and
load the workflow in ComfyUI; running its official Kling partner node uses your Comfy credits.
Use a 3–10 s, fixed-camera, full-body performance at 30+ fps that you have rights to use.
For output from another workflow, speech accepts a provider-accessible HTTPS --video-url.
Review the returned frame cadence, hands, feet, face, and lip sync before importing an app pack.""",
    )
    sub = cli.add_subparsers(dest="stage", required=True)
    for stage in ("frame", "motion", "speech", "motion-guide"):
        p = sub.add_parser(stage)
        p.add_argument("actor", choices=CAST)
        if stage != "frame":
            p.add_argument("take", choices=LINES if stage == "speech" else SHOTS)
        if stage == "motion-guide":
            p.add_argument("image_name", help="Reviewed full-body first frame in ComfyUI/input")
            p.add_argument("guide_name", help="Motion reference in ComfyUI/input")
            continue
        if stage == "speech":
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument("--motion-receipt", type=Path)
            group.add_argument("--video-url")
        else:
            p.add_argument("image", type=Path)
        p.add_argument("--submit", action="store_true", help="Submit one paid provider task")
        p.add_argument(
            "--work-dir", type=Path, help="Private directory for resumable task receipts"
        )
    p = sub.add_parser("fetch")
    p.add_argument("receipt", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--recover-id", help="Attach an existing task after an interrupted submission")
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    if args.stage == "motion-guide":
        print(json.dumps(guide_workflow(args), indent=2))
        return
    if args.stage != "fetch":
        payload = build_payload(args)
        if not args.submit:
            print(f"Offline preview for {args.actor}. POST {ENDPOINTS[args.stage]}")
            print(
                payload.get("prompt")
                or f"Sync the {args.take} take to {audio_path(args.actor, args.take).name}"
            )
            return
        if not args.work_dir:
            raise ValueError("--work-dir is required to resume a paid submission")
    key, secret = os.getenv("KLING_ACCESS_KEY"), os.getenv("KLING_SECRET_KEY")
    if not key or not secret:
        raise ValueError("Set KLING_ACCESS_KEY and KLING_SECRET_KEY in your authoring shell")
    headers = {"Authorization": f"Bearer {token(key, secret, int(time.time()))}"}
    with httpx.Client(base_url=BASE, headers=headers, timeout=90) as api:
        if args.stage == "fetch":
            status = fetch(api, args.receipt, args.output, args.recover_id)
            print(status)
            if status == "failed":
                raise ValueError(
                    "Kling marked this task failed. Check its details in your account."
                )
        else:
            take = getattr(args, "take", None)
            name = f"{args.stage}-{take}" if take else args.stage
            job = args.work_dir / args.actor / f"{name}.json"
            print(f"{job}: {submit(api, job, args.stage, payload, args.actor, take)}")


if __name__ == "__main__":
    try:
        main()
    except httpx.HTTPError as exc:
        raise SystemExit(
            f"Network request failed ({type(exc).__name__}). Use fetch with the receipt to resume."
        ) from None
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from None

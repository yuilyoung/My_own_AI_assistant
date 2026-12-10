"""Measure the actual poses across a same-actor gesture to spoken-sample cut."""

import argparse
import base64
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

repo = Path(os.getenv("APP", Path.cwd()))
sys.path[:0] = [str(repo / "scripts"), str(repo / "services")]
from avatar_studio_smoke import verify_native_video
from cast_voice_smoke import loopback_server
from gateway.api import create_app
from gateway.config import Settings

p = argparse.ArgumentParser()
p.add_argument("dist", type=Path)
p.add_argument("mode")
p.add_argument(
    "--direct",
    action="store_true",
    help="exercise the same build's immediate cut when the outgoing coda is not buffered",
)
arg = p.parse_args()
out = Path(__file__).resolve().parent / arg.mode
out.mkdir(exist_ok=True)
with (
    tempfile.TemporaryDirectory() as tmp,
    loopback_server(
        lambda port: create_app(
            Settings(
                port=port, token=secrets.token_urlsafe(32), data_dir=Path(tmp), web_dir=arg.dist
            )
        )
    ) as base,
    sync_playwright() as pw,
):
    browser = pw.chromium.launch(
        executable_path=os.getenv("SMOKE_BROWSER_EXECUTABLE", "/usr/bin/chromium"),
        args=["--autoplay-policy=user-gesture-required"],
    )
    result = []
    for device, profile in [
        ("desktop", {"viewport": {"width": 1240, "height": 850}}),
        ("mobile", {**pw.devices["Pixel 7"], "device_scale_factor": 1}),
    ]:
        cx = browser.new_context(**profile)
        page = cx.new_page()
        page.on("pageerror", lambda e: print("pageerror", e, flush=True))
        page.goto(base)
        stage = page.locator("#studio-preview .cast-video-stage")
        verify_native_video(page, stage).dispose()
        page.get_by_role("button", name="인사하기", exact=True).click()
        old = verify_native_video(page, stage, loop=False)
        if arg.direct:
            old.evaluate("v => Object.defineProperty(v,'buffered',{get(){return {length:0}}})")
        old.evaluate(
            """v=>new Promise(r=>{v.pause();v.addEventListener('seeked',r,{once:true});v.currentTime=1.1;})"""
        )
        stage.evaluate("""async node=>{
          const poster=new Image();poster.src=node.querySelector('video').poster;await poster.decode();
          const c=document.createElement('canvas');c.width=72;c.height=120;const ctx=c.getContext('2d',{willReadFrequently:true});
          const frames=[];const shots=[];window.returnShots=shots;
          const targets=[0,90,200,340,550];
          const photo=document.createElement("canvas");photo.width=192;photo.height=320;
          const image=photo.getContext("2d");let pixels=null;let start=0;let initial=null;
          const diff=(a,b)=>{let d=0,n=0;for(let y=14;y<109;y++)for(let x=18;x<55;x++){const i=(72*y+x)*4;d+=Math.abs(a[i]-b[i])+Math.abs(a[i+1]-b[i+1])+Math.abs(a[i+2]-b[i+2]);n+=3;}return d/n;};
          const record=()=>{const held=node.querySelector('.cast-held-frame:not([hidden])'),video=node.querySelector(':scope > video');
            const src=held?.querySelector('canvas')??held?.querySelector('video')??(video?.readyState>=2?video:poster);
            ctx.drawImage(src,0,0,72,120);const now=ctx.getImageData(0,0,72,120).data;
            const mode=src.tagName==='CANVAS'?'hold':src.dataset?.gestureReturn?'return':src===poster?'poster':video.loop?'idle':video.muted?'motion':'speech';
            if(!initial)initial=now;
            frames.push({ms:Math.round(performance.now()-start),mode,time:+(src.currentTime??0).toFixed(4),d:pixels?+diff(pixels,now).toFixed(3):0,fromStart:+diff(initial,now).toFixed(3),speechTime:video&&!video.muted?video.currentTime:0});
            if(shots.length<targets.length && frames.at(-1).ms>=targets[shots.length]){
              image.drawImage(src,0,0,192,320);
              shots.push({ms:frames.at(-1).ms,png:photo.toDataURL("image/png")});
            }
            pixels=now;
            if(shots.length === targets.length && mode==='speech' && video.currentTime>=0.12)
              node.dataset.cutObserved='true';
            else requestAnimationFrame(record);};
          document.querySelector('#studio-preview .studio-samples button:nth-child(2)').addEventListener('click',()=>{start=performance.now();record();},{capture:true,once:true});window.cutFrames=frames;
        }""")
        page.get_by_role("button", name="자기소개 듣기", exact=True).click()
        page.locator('#studio-preview .cast-video-stage[data-cut-observed="true"]').wait_for(
            state="attached", timeout=5000
        )
        frames = page.evaluate("window.cutFrames")
        screenshots = page.evaluate("window.returnShots")
        timings = []
        for i, shot in enumerate(screenshots):
            (out / f"{device}-cut-{i}.png").write_bytes(
                base64.b64decode(shot["png"].split(",", 1)[1])
            )
            timings.append(shot["ms"])
        assert len(timings) == 5, timings
        (out / f"{device}-cut-ms.json").write_text(json.dumps(timings) + "\n")
        speech = [f for f in frames if f["mode"] == "speech" and f["time"] > 0]
        assert speech, (device, frames)
        m = {
            "device": device,
            "msUntilSpeech": speech[0]["ms"],
            "maxStepMAD": max(f["d"] for f in frames),
            "readyStepMAD": speech[0]["d"],
            "returnFrames": len([f for f in frames if f["mode"] == "return"]),
            "audioAdvancedBehindReturn": max(
                (f["speechTime"] for f in frames if f["mode"] == "return"), default=0
            ),
        }
        result.append(m)
        (out / (device + "-returns.json")).write_text(json.dumps(frames, indent=1))
        print(m, flush=True)
        cx.close()
    (out / "returns.json").write_text(json.dumps(result, indent=2))
    browser.close()

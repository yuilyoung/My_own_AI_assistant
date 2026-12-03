"""Measure new, closed video streams as the producer finishes them."""

import hashlib
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from paths import HERE as here
from paths import WORK as work

targets = [
    (a, s)
    for a in ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
    for s in ("greeting", "intro", "dialogue")
]
seen = {}
active = {}
sizes = {}
last = {}
with ThreadPoolExecutor(max_workers=2) as workers:
    while True:
        for target, f in list(active.items()):
            if f.done():
                candidate = f.result()
                active.pop(target)
                if candidate == 0:
                    report = json.loads((here / "measured" / ("%s-%s.json" % target)).read_text())
                    seen[target] = report["encoded_sha256"]
                    print(
                        "%s %s r=%s lag_ms=%s silence_pulse=%s lateral_p95_px=%s"
                        % (
                            target[0],
                            target[1],
                            report["lip_energy_correlation_0"],
                            report["visual_lag_ms"],
                            report["sustained_rest_open_s"],
                            report["adjacent_lateral_p95_px"],
                        ),
                        flush=True,
                    )
        for a, s in targets:
            target = (a, s)
            p = work / "video" / a / (s + ".mp4")
            if target in active or not p.exists() or p.stat().st_size < 4096:
                continue
            signature = (p.stat().st_size, p.stat().st_mtime_ns)
            if sizes.get(target) != signature:
                sizes[target] = signature
                continue
            if last.get(target) == signature:
                continue
            last[target] = signature
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            if seen.get(target) == digest:
                continue
            if (
                subprocess.run(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-select_streams",
                        "a:0",
                        "-show_entries",
                        "stream=codec_name",
                        "-of",
                        "csv=p=0",
                        str(p),
                    ],
                    capture_output=True,
                ).stdout.strip()
                != b"aac"
            ):
                last.pop(target, None)
                continue
            log = (here / f"{a}-{s}.log").open("w")
            active[target] = workers.submit(
                lambda path=p, file=log: (
                    subprocess.run(
                        [sys.executable, str(here / "analyze.py"), str(path)],
                        env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
                        stdout=file,
                        stderr=subprocess.STDOUT,
                    ).returncode
                )
            )
        if len(seen) == len(targets) and not active:
            break
        time.sleep(4)

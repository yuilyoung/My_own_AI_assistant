"""Summarise independently measured final MP4 speech pictures (audio and H.264 decode)."""

import hashlib
import json

import numpy as np
from paths import HERE, WORK, repository
from PIL import Image, ImageDraw
from scipy.signal import find_peaks

OUT = HERE / "measured"
if not OUT.is_dir():
    raise SystemExit("No final clips measured yet")
ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
LABEL = dict(hana="하나", isol="이솔", seorin="서린", doyun="도윤", jihu="지후", hyeonu="현우")
SAMPLE = {"greeting": "인사", "intro": "자기소개", "dialogue": "대화"}
source = json.loads((repository() / "apps/web/src/audio3d/korean-syllables.json").read_text())


def fmt(x, d=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:.{d}f}"


def rank(m, mouth, threshold):
    inds = np.flatnonzero(m)
    return int(np.sum(mouth[inds] > threshold)) if len(inds) else 0


def periods(trace, threshold, fps):
    peaks, _ = find_peaks(
        trace,
        height=threshold,
        distance=max(1, int(0.11 * fps)),
        prominence=max(1e-4, np.nanpercentile(trace, 90) - np.nanpercentile(trace, 30)) * 0.22,
    )
    return peaks


records = []
table = []
for a in ACTORS:
    rows = []
    contact = Image.new("RGB", (800, 686), "#f5f5f5")
    draw = ImageDraw.Draw(contact)
    for j, action in enumerate(SAMPLE):
        key = a + "-" + action
        path = OUT / (key + ".json")
        if not path.exists():
            continue
        m = json.loads(path.read_text())
        z = np.load(OUT / (key + ".npz"))
        db = z["db"]
        lip = z["landmark_gap"]
        fps = m["fps"]
        t = (np.arange(m["frames"]) + 0.5) / fps
        aligned = source[key]
        started = np.asarray(aligned["start"]) / 1000
        ended = np.asarray(aligned["end"]) / 1000
        in_syll = np.any((t[:, None] >= started) & (t[:, None] <= ended), axis=1)
        # Also require separately decoded low-volume AAC and at least 60ms from syllable boundaries.
        midpause = (
            np.all((t[:, None] < started - 0.06) | (t[:, None] > ended + 0.06), axis=1)
            & (db < max(-50, np.nanpercentile(db, 88) - 27))
            & np.isfinite(lip)
        )
        core = (
            np.any((t[:, None] > started + 0.025) & (t[:, None] < ended - 0.025), axis=1)
            & (db > max(-44, np.nanpercentile(db, 88) - 15))
            & np.isfinite(lip)
        )
        # Expose available pause coverage. A track with little verifiable interior silence cannot certify pause handling alone.
        bas = np.nanpercentile(lip[np.isfinite(lip)], 10) if np.isfinite(lip).any() else 0.0
        hi = np.nanpercentile(lip[np.isfinite(lip)], 90) if np.isfinite(lip).any() else 0.0
        peaked = periods(np.nan_to_num(lip, nan=bas), bas + 0.45 * (hi - bas), fps)
        q = np.flatnonzero(midpause)
        v = np.flatnonzero(core)
        m["korean_syllable_count"] = len(aligned["text"])
        m["audio_and_alignment_pause_frames"] = int(len(q))
        m["speaking_peak_count"] = int(sum(in_syll[peaked]))
        m["pause_peak_count"] = int(sum(midpause[peaked]))
        m["bilabial_initials_count"] = int(
            sum(
                ((ord(c) - 0xAC00) // 588) in (6, 7, 8, 17)
                for c in aligned["text"]
                if "가" <= c <= "힣"
            )
        )
        m["aligned_pause_gap"] = round(float(np.nanmedian(lip[q])), 4) if len(q) else None
        m["aligned_vowel_region_gap"] = round(float(np.nanmedian(lip[v])), 4) if len(v) else None
        outside = (
            np.all((t[:, None] < started - 0.035) | (t[:, None] > ended + 0.035), axis=1)
            & (db > max(-44, np.nanpercentile(db, 88) - 15))
            & np.isfinite(lip)
        )
        m["loud_unaligned_frames"] = int(outside.sum())
        m["loud_unaligned_gap"] = (
            round(float(np.nanmedian(lip[outside])), 4) if outside.any() else None
        )
        m["loud_unaligned_vs_pause_delta"] = (
            round(m["loud_unaligned_gap"] - m["aligned_pause_gap"], 4)
            if m["loud_unaligned_gap"] is not None and m["aligned_pause_gap"] is not None
            else None
        )
        m["recording_excerpt"] = aligned["text"][:22]
        m["evidence"] = f"measured/{key}.jpg"
        m["release_sha_matches"] = (
            hashlib.sha256((WORK / "video" / a / (action + ".mp4")).read_bytes()).hexdigest()
            == m["encoded_sha256"]
        )
        if not m["release_sha_matches"]:
            raise ValueError("Final film refreshed: " + key)
        rows.append(m)
        records.append(m)
        img = Image.open(OUT / (key + ".jpg"))
        contact.paste(img, (0, j * 228 + 23))
        draw.text(
            (6, j * 228 + 4),
            a + " / " + action + "  |  Actual H.264 frames around the face",
            fill="#26384d",
        )
        table.append(
            "| "
            + " | ".join(
                [
                    LABEL[a],
                    SAMPLE[action],
                    fmt(m["coverage"] * 100, 0) + "%",
                    fmt(m["gap_voiced"], 3) + " / " + fmt(m["gap_pause"], 3),
                    fmt(m["lip_energy_correlation_0"]),
                    fmt(m["visual_lag_ms"], 0) if m["rough_lag_available"] else "—",
                    str(m["pause_peak_count"]) + " / " + str(len(q)),
                    fmt(m["adjacent_lateral_p95_px"]),
                    f"[{action}](measured/{key}.jpg)",
                ]
            )
            + " |"
        )
    if rows:
        contact.save(HERE / (a + "-speech-contact.jpg"), quality=89)
(HERE / "results.json").write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n")
text = [
    "# 한국어 음성과 입 모양 검수",
    "",
    f"완성한 MP4 {len(records)}개를 검사했다. FFmpeg로 AAC를 추출해 원본 한국어 녹음과 상호 상관을 측정하고, H.264에서 복원한 프레임마다 MediaPipe로 눈·코·입 특징점을 다시 검출했다. 얼굴이 움직이는 동안 입술 안쪽 간격을 양눈 바깥꼬리 사이 길이로 나눴다. 좌우 미끄러짐은 두 눈과 콧등·코끝을 같은 평면에 정렬한 뒤, 입꼬리 중심이 프레임 사이에서 움직인 거리를 썼다.",
    "",
    "시차는 30fps에서 ±5프레임을 탐색한 음량–입 벌림의 상호 상관 추정치다. 양수는 화면 입 모양이 음성 뒤에 나타났다는 뜻이다. 말소리와 입 벌림의 관계가 약하거나 최대값이 불분명한 항목은 대시로 남겼다. 발화·쉼은 실제 녹음 세기로 골랐다. 쉼 속 봉우리 집계는 기존 한글 음절 타임코드와 소리가 동시에 쉬고 음절 경계에서 60ms 이상 떨어진 프레임만 센다. 실제 영상은 작은 전신 구도이므로 입술 경계 위치에는 픽셀 단위 오차가 있다. 표의 시차가 음소 하나하나의 정확성을 보증하지는 않는다.",
    "",
    "| 인물 | 샘플 | 얼굴 검출 | 입 간격 발화 / 쉼 | 영상–음성 상관 | 시차 ms | 쉼 속 입 봉우리 / 쉼 프레임 | 좌우 이동 P95 px | 대표 프레임 |",
    "|---|---|---:|---:|---:|---:|---:|---:|---|",
    *table,
    "",
]
(HERE / "report.md").write_text("\n".join(text))
print(len(records), "reports")

asr_path = HERE / "korean-asr.json"
if asr_path.exists():
    asr = json.loads(asr_path.read_text())
    lines = [
        "",
        "## 녹음 대사 확인",
        "",
        "저장소의 한국어 Zipformer로 완성 MP4의 AAC 음성을 다시 받아썼다. 표의 오류율은 공백과 문장 부호를 지운 한글 음절의 편집거리다. 음성 인식이 잘못 받은 고유 이름·조사·어미가 있을 수 있어, 동일한 대사인지 평가할 때는 원본 녹음의 실제 파형과 함께 확인했다.",
        "",
        "| 인물 | 샘플 | 앱 대사 | MP4 한국어 자동 받아쓰기 | 글자 오류율 | 원본 파형 상관 |",
        "|---|---|---|---|---:|---:|",
    ]
    for r in records:
        key = r["actor"] + "-" + r["take"]
        if key not in asr:
            continue
        transcript = asr[key]
        if transcript["encoded_sha256"] != r["encoded_sha256"]:
            continue
        lines.append(
            "| "
            + " | ".join(
                [
                    LABEL[r["actor"]],
                    SAMPLE[r["take"]],
                    transcript["reference"],
                    transcript["asr_text"],
                    fmt(transcript["hangul_error_rate"] * 100, 1) + "%",
                    fmt(r["waveform_correlation"], 4),
                ]
            )
            + " |"
        )
    with (HERE / "report.md").open("a") as f:
        f.write("\n".join(lines) + "\n")
pixel_path = HERE / "pixel-tracking.json"
if pixel_path.exists():
    px = json.loads(pixel_path.read_text())
    for r in records:
        obs = px.get(r["actor"] + "-" + r["take"])
        if obs and obs["encoded_sha256"] == r["encoded_sha256"]:
            r["optical_flow_x_p95_px"] = obs["p95_abs_x_px"]
            r["optical_flow_x_max_px"] = obs["maximum_abs_x_px"]
            r["bidirectional_tracking_valid_pairs"] = obs["valid_pairs"]
            r["bidirectional_tracking_total_pairs"] = obs["available_pairs"]
    (HERE / "results.json").write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n")
    good = [r for r in records if "optical_flow_x_p95_px" in r]
    if good:
        v = sum(r["bidirectional_tracking_valid_pairs"] for r in good)
        n = sum(r["bidirectional_tracking_total_pairs"] for r in good)
        row = max(good, key=lambda q: q["optical_flow_x_p95_px"])
        qsum = sum(r["audio_and_alignment_pause_frames"] for r in records)
        false = sum(r["pause_peak_count"] for r in records)
        ss = [r["visual_lag_ms"] for r in records if r["rough_lag_available"]]
        summary = [
            "",
            "## 화면 입술의 좌우 이동과 음성 타이밍",
            "",
            f"눈·코 특징점의 위치 추정 오차를 분리하기 위해 실제 화면의 입꼬리와 눈·코 무늬를 양방향 피라미드 광류로도 추적했다. 왕복 오차가 0.9픽셀 미만이고 눈·코 기준점 다섯 개 이상과 양 입꼬리가 모두 확인된 연속 프레임 쌍은 {v:,}/{n:,}개다. 머리 이동을 뺀 입 중심의 좌우 이동은 샘플별 95백분위의 최댓값이 {row['optical_flow_x_p95_px']:.2f}픽셀({LABEL[row['actor']]} {SAMPLE[row['take']]})이었다.",
            "",
            f"화면 포락선과 음성의 추정 시차는 0ms {sum(i == 0 for i in ss)}개, 한 프레임(33ms) 이내 {sum(abs(i) <= 33.4 for i in ss)}/{len(ss)}개였다. 음량과 한글 음절 시간표가 모두 확인한 쉼 {qsum}프레임에서 검출한 반복적인 입 벌림 봉우리는 {false}개였다.",
        ]
        with (HERE / "report.md").open("a") as f:
            f.write("\n".join(summary) + "\n")

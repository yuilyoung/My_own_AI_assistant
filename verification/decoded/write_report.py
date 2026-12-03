"""Write release metrics only after both source banks and all hand coverage checks agree."""

import hashlib
import json
import sys
from pathlib import Path

qa = Path(__file__).resolve().parent
out = Path(sys.argv[1])
source = Path(sys.argv[2])
out.mkdir(exist_ok=True, parents=True)
cast = {
    "hana": "하나",
    "isol": "이솔",
    "seorin": "서린",
    "doyun": "도윤",
    "jihu": "지후",
    "hyeonu": "현우",
}


def read(path):
    return json.loads(path.read_text())


def digits(x):
    return str(round(x, 1))


before = read(qa / "before/summary.json")
after = read(qa / "after/summary.json")
metrics = {
    "baseline_commit": "1417669f923353b16de886cf1c7d673bf7226e77",
    "image_size_wh": [384, 640],
    "fps": 30,
    "actors": {},
}
total = sampled = arms = 0
table = []
for actor, name in cast.items():
    row = {}
    metrics["actors"][actor] = row
    row["clips"] = {}
    for action in [
        "idle",
        "greeting",
        "intro",
        "dialogue",
        "bow",
        "wave",
        "point",
        "nod",
        "tilt",
    ]:
        record = read(qa / "after/metrics" / f"{actor}-{action}.json")
        assert (
            record["sha256"]
            == hashlib.sha256((source / actor / (action + ".mp4")).read_bytes()).hexdigest()
        )
        assert record["fps"] == 30
        row["clips"][action] = {
            "sha256": record["sha256"],
            "frames": record["frames"],
            "sampled": len(record["samples"]),
        }
        total += record["frames"]
        sampled += len(record["samples"])
    data = after[actor]
    ob = before[actor]
    row["bow_minimum_head_detail_ratio_before_after"] = [
        ob["bow"]["head_detail"][3],
        data["bow"]["head_detail"][3],
    ]
    row["bow_shoulder_drop_px_before_after"] = [
        ob["bow"]["shoulder_drop_px"],
        data["bow"]["shoulder_drop_px"],
    ]
    row["dialogue_eye_width_px_p05_p95"] = data["dialogue"]["eye_span_quantile"]
    row["dialogue_apparent_chin_to_shoulder_px_p05_p95"] = data["dialogue"][
        "visible_chin_to_shoulder_px"
    ]
    row["dialogue_mouth_gap_px_p05_p95"] = data["dialogue"]["mouth_open_quantile"]
    row["gesture_metrics"] = {}
    margins = []
    for a in ["wave", "point"]:
        ed = read(qa / "after" / f"{actor}-{a}-edges.json")
        rs = read(qa / "after" / f"{actor}-{a}-rest-site.json")
        assert ed["sha256"] == rs["sha256"] == row["clips"][a]["sha256"]
        arm_data = ed["rows"]
        arms += len(arm_data)
        border = sum(v[3] >= 2 for v in arm_data)
        min_l = min(z[1] for z in arm_data)
        rest_max = max(v[-1] for v in rs["rows"])
        row["gesture_metrics"][a] = {
            "min_screen_left_margin_px": min_l,
            "frames_touching_border": border,
            "max_neutral_hand_overlap_at_apex": rest_max,
        }
        margins.append(min_l)
        assert not border and rest_max < 0.24, actor
    gaze = read(qa / "after" / f"{actor}-point-gaze.json")["rows"]
    by_f = {v[0]: v for v in gaze}
    row["point_iris_shift_f0_to_f18_px"] = (
        round(by_f[18][3] - by_f[0][3], 2) if 0 in by_f and 18 in by_f else None
    )
    foot = []
    for a in ["idle", "dialogue", "bow", "wave", "point"]:
        fd = read(qa / "after" / f"{actor}-{a}-shoes.json")
        assert fd["sha256"] == row["clips"][a]["sha256"]
        foot.extend(k[2] for k in fd["rows"])
    row["max_median_shoe_displacement_px"] = round(max(foot), 2)
    row["lower_body_floating_skin_flags"] = {}
    for action in ("bow", "greeting"):
        fdata = read(qa / "after" / f"{actor}-{action}-floating.json")
        assert fdata["sha256"] == row["clips"][action]["sha256"]
        count = sum(bool(r["components"]) for r in fdata["rows"])
        row["lower_body_floating_skin_flags"][action] = count
        assert count == 0, (actor, action, count)
    if actor in ("hana", "seorin"):
        hems = read(qa / "after" / f"{actor}-bow-hem.json")
        assert hems["sha256"] == row["clips"]["bow"]["sha256"]
        vals = [r[1] for r in hems["rows"]]
        row["bow_projected_skirt_hem_y_px_min_max"] = [min(vals), max(vals)]
    ratio = row["bow_minimum_head_detail_ratio_before_after"]
    dh = row["bow_shoulder_drop_px_before_after"]
    table.append(
        f"| {name} | {round(100 * ratio[0])}% → {round(100 * ratio[1])}% | {digits(dh[0])} → {digits(dh[1])} | {margins[0]} / {margins[1]} | {row['point_iris_shift_f0_to_f18_px']} |"
    )
metrics["total_frames"] = total
metrics["anatomy_samples"] = sampled
metrics["gesture_frames_examined_at_borders"] = arms
fn = out / "natural-motion-metrics.json"
fn.write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n")
md = (
    f"""# 전신 영상의 동작과 윤곽 비교

기준은 1417669에 실린 여섯 인물의 영상이다. 각 인물의 대기·인사 음성·자기소개·대화·목례·손인사·가리키기·끄덕이기·갸웃하기를 동일한 384×640 화면에서 비교했다. 새 영상 54개의 전체 길이는 {total:,}프레임이고 모두 초당 30프레임이다. 해부학적 특징과 선명도는 {sampled:,}개 시점에서 조사했다. 손인사·가리키기의 화면 경계는 {arms:,}프레임 전체에서 확인했다.

[같은 시점의 전신 비교 영상](natural-motion-comparison.mp4) · [손·턱·옷깃·입을 확대한 비교 화면](natural-motion-detail.webp) · [영상별 체크섬과 측정값](natural-motion-metrics.json)

| 인물 | 숙이는 도중 머리 디테일의 최저 비율, 이전 → 수정 | 양 어깨 중심의 최대 하강량, 이전 → 수정 (px) | 손끝과 왼쪽 경계의 최소 간격, 손인사 / 가리키기 (px) | 가리키기 시작 후 0.60초까지 홍채의 가로 변위 (px) |
| --- | ---: | ---: | ---: | ---: |
"""
    + "\n".join(table)
    + """

머리 디테일은 숙이기 시작한 10~24프레임 중 가장 낮은 고주파 대비를 같은 영상의 첫 프레임과 비교한 값이다. 머리 꼭대기에서 아래로 75픽셀, 중심 좌우 42픽셀 안쪽 인물 영역의 회색조 라플라시안 절댓값 90백분위를 사용했다. 머리카락·의상·촬영 각도에 따라 달라지므로 사람 간 비교에는 사용하지 않았다. 어깨 하강량은 양쪽 어깨를 추정해 중심점이 이동한 화면상의 세로 거리다. 머리를 숙이면 턱·쇄골·귀의 투영 거리도 달라지므로 실제 목뼈의 길이를 이 값에서 역산할 수 없다.

손끝의 화면 경계 접촉은 양쪽 화면 끝의 피부색을 검사한 뒤 해당 프레임을 확대해 판독했다. 손을 들어 원래 위치가 비어야 하는 38~50프레임에서는 기존 손과 같은 위치에 피부색이 남는지도 확인했다. 표의 홍채 변위는 좌우 눈 모서리의 중심에 대한 두 홍채의 평균 이동량이다. 음수는 화면 왼쪽을 향한다. 입과 눈은 수십 픽셀 크기라 소수점 이하 값에는 검출기 오차가 포함된다.
"""
)
md += """
확대 화면에서 하나·도윤의 기존 소매 밑 자국과 수정 후 연결된 손목, 빠르게 숙이는 중의 여섯 얼굴, 대화 중 턱과 입술을 비교할 수 있다. 손가락은 높은 속도로 방향을 바꿀 때 가장자리가 잠시 부드러워진다. 서린의 가리키기를 크게 확대하면 손목의 질감이 바뀌는 짧은 경계가 보인다. 여섯 인물 모두 손끝이 화면 안에 남고, 팔을 들어 비워진 자리에서 원래 손이 다시 보이는 현상은 최종 손인사·가리키기 영상에서 관찰되지 않았다.

하나는 펄 장식 아이보리 재킷과 라즈베리색 플리츠 치마를, 서린은 블루 재킷과 네이비 미디스커트를 입었다. 숙였을 때 머리·칼라·어깨가 함께 이동하고 신발이 바닥에 남는다. 팔이 치마 옆을 잠시 가리는 프레임은 실제 산출 영상의 손 위치를 보면서 판독했다. [의상 전신 비교](natural-wardrobe.webp)
"""
(out / "natural-motion-audit.md").write_text(md)
print(total, sampled, arms, fn, flush=True)

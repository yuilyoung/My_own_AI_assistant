# 재생 파일 판독 재현

384×640 전신 영상의 얼굴·손·신발을 실제 H.264 파일에서 디코딩해 비교한다. 기본 경로는 이 디렉터리의 before/encoded에 둔 이전 릴리스와 상위 video 디렉터리에 둔 새 릴리스다. 기준 버전은 yuilyoung/My_own_AI_assistant의 1417669f923353b16de886cf1c7d673bf7226e77 커밋이다. 당시의 apps/web/src/cast-video 아래 여섯 인물 폴더를 사용한다. before/baseline-source.json에 54개 영상의 체크섬과 측정 시각이 있다.

Python 환경에는 OpenCV, MediaPipe 0.10.21, NumPy와 Pillow가 필요하다. 30fps 비교 영상에는 ffmpeg와 Linux용 Noto Sans CJK 글꼴을 사용한다. 아래 명령을 이 문서가 있는 qa 디렉터리에서 실행한다.

```bash
for period in before after; do
  if [ "$period" = before ]; then films=before/encoded; else films=../video; fi
  python analyze.py "$films" "$period/metrics"
  python summary.py "$period/metrics"
  python inspect_edges.py "$films" "$period"
  python inspect_arm.py "$films" "$period"
  python inspect_cuff.py "$films" "$period"
  python inspect_rest_site.py "$films" "$period"
  python neutral_joins.py "$films" "$period"
  python inspect_lower.py "$films" "$period"
  python gaze.py "$films" "$period"
  python transition.py "$films" "$period"
done
python pair_sheet.py hana wave
python make_reel.py before/encoded ../video natural-motion-comparison.mp4
python make_still.py before/encoded ../video natural-motion-detail.webp
python isolated_skin.py ../video after
python skirt.py ../video after
python write_report.py ./report ../video
```

- analyze.py에는 소스 영상 SHA-256, 프레임 수, fps와 선택 프레임의 얼굴·포즈·윤곽 측정값이 남는다. 선택 집합은 전 구간의 매 여섯 번째 프레임과 마지막 프레임에 발화·팔 들기·목례의 중간 시점을 더한 것이다.
- inspect_edges.py는 팔이 이동하는 높이에서 양쪽 화면 경계의 피부색을 모든 프레임에 대해 확인한다. 경계의 피부색은 실제 손이 잘렸는지 영상에서 직접 확인하기 위한 신호다. inspect_arm.py는 손목 아래에서 촬영 배경보다 어두운 중립색 독립 성분을 찾는다. 옷의 무늬나 자연스러운 그림자도 검출될 수 있어, 검출 숫자는 곧 결함의 수를 뜻하지 않는다.
- inspect_cuff.py는 손가락·손목 주변의 피부색이 배경과 대비되는 몸통의 같은 연결 성분에 있는지 배경과의 색 차 임계값 세 종류에서 측정한다. 소매와 배경이 비슷할 수 있어 방사선 사진처럼 물리적 접합을 확정하지 않는다.
- inspect_rest_site.py는 대기 손이 있던 부위의 실제 픽셀을 손인사·가리키기 38~50프레임과 비교하고 여섯 인물의 손을 한 화면에 나란히 놓는다. 소매나 옷의 색이 피부와 비슷하면 육안으로 확인한다.
- neutral_joins.py는 동일 인물의 대기 첫 프레임과 각 동작의 시작·끝을 맞대어 77×85 손 주변과 85×107 얼굴 주변의 색 변화를 기록한다. inspect_lower.py는 신발의 추적점이 제자리에 남는지 왕복 광학 흐름으로 확인한다. gaze.py는 검지 방향으로 시선을 옮기는 구간에서 홍채·눈 바깥·코의 화면 좌표를 측정한다.
- pair_sheet.py와 make_still.py는 각 짝의 프레임 번호와 크롭 배율을 맞추고 신체 부위를 따라간다. 손의 선명도는 개별 확대 이미지와 재생 영상 양쪽에서 확인한다. make_reel.py는 시작 시점과 속도를 맞추며 재생 길이가 짧은 쪽은 마지막 프레임을 유지한다.

# 전신 사진 영상 제작 원본

각 인물의 얼굴·전신 사진과 포즈별 촬영 원본은 `photo-video-cast-sources-v3.zip`에 들어 있다. `refs/<id>`에 있는 정면 얼굴은 카드 원본이다. `body-front`, `mid-bow`, `bow`, `mid-wave`, `wave`, `mid-point`, `point`는 같은 인물·의상의 전신 포즈다. 하나·도윤·현우는 팔을 드는 중간에 `quarter-wave`, `upper-wave` 사진도 사용한다. `study`에는 발화와 눈 깜빡임을 촬영한 같은 인물의 얼굴 사진과 랜드마크가 들어 있다. 영상은 사전에 생성하며, 웹 앱은 완성된 H.264를 재생한다.

## 입력과 실행 환경

Python 3.12 가상 환경에 이 폴더의 `requirements.txt`를 설치한다. PATH에서 `ffmpeg`와 `ffprobe`를 실행할 수 있어야 한다. 실사 포즈 사이의 영상 추론에는 공식 `rife-ncnn-vulkan` 20221029 Linux 릴리스와 함께 배포된 `rife-v4.6` 가중치를 사용한다. CPU 실행에는 `-g -1`을 사용한다. [RIFE NCNN 배포본](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029)

아래 명령의 `WORK`는 ZIP을 푼 폴더다. `APP`은 이 제작물과 함께 릴리스한 앱 소스 체크아웃이다. `PROD`는 이 문서의 폴더, `RIFE`와 `MODEL`은 각각 실행 파일과 모델 디렉터리의 절대 경로다. `$APP/apps/web/src/audio*`와 `audio3d/korean-syllables.json`에 들어 있는 한국어 녹음을 사용한다. 원본 사진에서 추출한 `portrait.webp`는 ZIP의 `apps/web/src/cast-video`에서 앱의 같은 경로로 복사한다.

```sh
python "$PROD/detect.py" "$WORK" hana isol seorin doyun jihu hyeonu
python "$PROD/register_arm_intermediates.py" "$WORK"
python "$PROD/register_wave_hands.py" "$WORK" doyun hyeonu hana
for actor in hana isol seorin doyun jihu hyeonu; do
  python "$PROD/anchors.py" "$WORK" "$actor" bow --rife "$RIFE" --model "$MODEL"
  python "$PROD/arm_guides.py" "$WORK" "$actor" point --output "$WORK/arm-candidates" --rife "$RIFE" --model "$MODEL"
  case "$actor" in
    hana|doyun|hyeonu)
      python "$PROD/short_wave_guides.py" "$WORK" "$actor" --output "$WORK/arm-candidates" --rife "$RIFE" --model "$MODEL" ;;
    *)
      python "$PROD/arm_guides.py" "$WORK" "$actor" wave --output "$WORK/arm-candidates" --rife "$RIFE" --model "$MODEL" ;;
  esac
  for action in wave point; do
    dir="$WORK/arm-candidates/$actor/$action"
    python "$PROD/check_arm_guides.py" "$WORK" "$actor" "$action" "$dir"
    # Inspect the 17 full-resolution pose frames and their cuff/fingertip contours.
    python "$PROD/publish_arm_guides.py" "$WORK" "$WORK/arm-candidates" "$actor/$action"
  done
  python "$PROD/author.py" --work "$WORK" --study "$WORK/study" --repo "$APP" "$actor" greeting intro dialogue idle bow wave point nod tilt
  for action in greeting intro dialogue idle bow wave point nod tilt; do
    python "$APP/scripts/interpolate_cast_guides.py" "$WORK/keys/$actor/$action" "$WORK/video/$actor/$action.mp4" "$WORK/inference/$actor/$action.json" --binary "$RIFE" --model "$MODEL"
  done
done
python "$PROD/publish.py" --require-complete "$WORK" "$APP"
python "$PROD/export_live_portraits.py" "$WORK" "$WORK/study" "$APP/apps/web/src/cast-live" "$WORK/live-mouth-proof.webp"
python "$PROD/export_live_tracks.py" "$WORK" "$WORK/study" "$APP"
python "$APP/scripts/prepare_live_cast_tracks.py" "$WORK"
python "$APP/scripts/verify_cast_films.py"
```

`anchors.py`는 신발과 골반을 같은 카메라 위치에 등록한다. 허리를 숙이는 인사는 같은 인물의 직립·중간·최저점 사진에서 RIFE가 사이 자세를 추론한다. 팔을 들어 올리는 구간은 어깨·팔꿈치·손목과 손의 위치를 먼저 등록한다. `gesture_take.py`는 숙일 때 머리가 먼저 내려가고 돌아올 때 몸통이 먼저 펴지도록 시점을 배치한다. `author.py`는 호흡·체중 이동·고개 기울기·발화 시점을 15 Hz 가이드에 기록한다. 한국어 음절 시각과 음량에 맞춰 같은 인물의 실제 입술·치아·눈꺼풀 픽셀을 사용한다. `scripts/interpolate_cast_guides.py`는 가이드 사이 프레임을 RIFE로 추론한 뒤 30 fps로 인코딩하고, 가이드와 추론 결과의 해시·프레임 수를 기록한다. 마지막 단계에서 같은 인물·샘플의 AAC 음성과 영상 트랙을 합친다.

실사 포즈와 기록된 한국어 샘플은 미리 만든 영상이다. 개인화된 대화는 기존 무음 영상 위에 현재 재생 중인 음성으로 입 모양을 움직이는 별도 재생 경로를 사용한다. 카드 선택, 재생 중단, 실제 오디오와 무료 데모 및 Windows 번들의 검증 명령은 앱 소스의 스크립트를 사용한다.

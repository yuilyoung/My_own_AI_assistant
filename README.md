# 여섯 인물의 전신 모션 제작 원본

이 브랜치는 하나·이솔·서린·도윤·지후·현우의 대기, 목례, 끄덕임, 갸웃하기, 손인사, 가리키기와 한국어 인사·자기소개·대화 영상의 입력 자료와 렌더러를 담는다. 스튜디오 사진의 피부·머리·옷을 관절과 얼굴 표면에 올려 384 × 640, 초당 60프레임으로 렌더링한다. 각 프레임의 시각에 관절과 표정, 팔·손 위치를 새로 계산한다. 한국어 녹음, 음절별 시각, 눈을 감거나 입을 벌린 사진이 각 인물의 표정과 발화 시점을 결정한다. 앱은 이렇게 미리 제작한 정면 카메라의 영상을 재생한다. 하나와 서린의 자료에는 변경한 의상이 반영되어 있다.

## 파일 구성

- `packages/*.zip`에 인물별 원본 사진, 얼굴과 전신 표면 좌표, 피부·소매·손가락 마스크, 실제 한국어 녹음이 들어 있다. `source-manifest.json`은 ZIP과 복원 파일의 크기·SHA-256을 기록한다. 같은 사진의 별칭은 하나의 원본에서 복원한다.
- `production/`에는 인물, 표정, 손과 팔을 렌더링하는 Python·C++ 코드와, 동작 사진에서 분리한 인물별 소매 마스크와 손목을 기준으로 측정한 손가락 깊이가 있다. 컴파일된 공유 라이브러리는 첫 실행에서 작업 폴더에 생긴다.
- `verification/`에는 완성 영상을 다시 디코딩해 동작과 음성을 확인하는 측정 도구와 결과가 있다. `provenance/`에는 의상 사진의 제작 이력이 있다.

## 처음부터 한 인물 재현하기

아래 명령은 이 브랜치의 루트에서 실행한다. 작업 폴더에는 중간 결과와 다시 렌더링한 영상이 저장된다. Linux x86-64에서 Python 3.12, C++17 컴파일러, FFmpeg와 ffprobe가 필요하다. FFmpeg에는 libx264와 AAC 인코더가 포함되어야 한다.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r production/requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORK="$PWD/work"
python restore_inputs.py "$WORK" --actor isol
python production/render_cast.py "$WORK" "$WORK/app" isol bow --frame 20 --out-frame "$WORK/isol-bow-20.png"
python production/render_cast.py "$WORK" "$WORK/app" isol bow
python production/arm_motion.py "$WORK" isol wave
```

`work/video/isol/bow.mp4`와 `wave.mp4`를 재생한다. 주 렌더러의 2차원 좌표 원점은 왼쪽 위다. 깊이는 카메라 쪽이 양수이며, 기준 카메라의 중심은 (192, 310), 초점거리는 1750픽셀이다. 장면의 전신·눈꺼풀·입술 변형은 연속된 관절 자세를 프레임마다 평가한다. 손인사와 가리키기는 인물 고유의 어깨·팔꿈치·손목 위치와 손가락 관절 및 마스크를 사용한다.

목례와 음성 인사에는 같은 인물의 정면·중간·숙인 전신 사진을 쓴다. 얼굴 윤곽과 관절, 옷깃·단추·머리끝의 특징점을 각 사진에서 서로 맞춘다. 지후는 숙이는 도중 머리 이동이 커서 원본 중간 자세 두 장을 더 쓴다. 다섯 사진의 귀 높이로 동작 시점을 잡고 골반의 가로 위치를 맞춘 뒤, 머리카락 가장자리에 전경 윤곽을 하나만 그린다. 고개를 숙일 때 턱이 목을 가리고 옷의 주름이 겹치는 부분은 그때의 자세와 가까운 두 장의 원본에서 읽는다. 발바닥은 정면 사진의 바닥 위치에 맞춘다. 옷감·머리의 미세한 점무늬가 흔들리는지 확인할 때는 같은 위치를 여러 프레임에서 따라간다. [전신과 얼굴의 렌더링 방법](production/README-native.md) · [팔·손·소매 제작 방법](production/ARM_RENDERING.md)

## 전체 영상과 앱 자산

```sh
python restore_inputs.py "$WORK"
for actor in hana isol seorin doyun jihu hyeonu; do
  python production/render_cast.py "$WORK" "$WORK/app" "$actor" idle nod tilt bow greeting intro dialogue
  python production/arm_motion.py "$WORK" "$actor" wave point
done
```

무음 영상은 오디오 트랙 없이 인코딩한다. 발화 영상은 원래 인물의 MP3를 AAC로 인코딩해 한 MP4에 담는다. `work/measurements/`에는 턱과 양쪽 관자놀이, 목·머리·상체 회전 기록이 있다. `work/arm-evidence/`에는 팔과 손가락 궤적과 인코딩된 파일의 SHA-256이 있다. `work/live-tracks/`의 프레임별 변환은 대기·끄덕임·갸웃하기 중 웹에서 재생하는 실제 답변의 입술 위치를 정하는 데 쓴다.

## 사진과 마스크의 출처

여섯 인물의 출발점은 프로젝트에서 제작한 가상 인물 사진이다. 하나·서린의 새 옷은 기존 인물의 얼굴·전신 사진을 참조해 ImageGen으로 만들었다. 완성한 새 정면 사진을 재참조해 동작마다 같은 옷깃·소매·치맛단·신발을 유지했다. 서린은 뉴스 앵커를 연상시키는 블루 재킷, 아이보리 블라우스, 잉크 네이비 펜슬스커트와 검정 로우힐을 착용한다. 하나는 아이보리 부클레 재킷, 연분홍 블라우스와 라즈베리색 스커트를 착용한다. 두 인물의 카드에는 같은 최종 의상으로 제작한 5:4 초상을 사용한다. 생성 사진 자체와 최종 등록 자료를 보관하므로 재현할 때 이미지 생성 서비스에 접속할 필요가 없다. [이전 인물 사진 자료](https://github.com/yuilyoung/My_own_AI_assistant/tree/332806557ac867d384e35489c6adc8d050a810dc)

실제 제작 사양은 Python 3.12.14, MediaPipe 0.10.21, NumPy 1.26.4, SciPy 1.17.1, OpenCV contrib 4.11.0.86, Pillow 13.0.0, Debian FFmpeg 7.1.5, x264 0.164.3108+git31e19f9, GCC 14.2.0이다. 영상 재생에 Python·C++ 도구는 필요 없다. 다른 인코더 빌드는 같은 입력에서 다른 MP4 바이트를 만들 수 있다. [MediaPipe](https://github.com/google-ai-edge/mediapipe/tree/v0.10.21) · [OpenCV](https://github.com/opencv/opencv/tree/4.11.0) · [NumPy](https://numpy.org/) · [SciPy](https://scipy.org/) · [Pillow](https://python-pillow.org/) · [FFmpeg](https://ffmpeg.org/) · [x264](https://www.videolan.org/developers/x264.html)

## 원본 사진에서 등록 자료를 다시 계산하기

복원된 표면, 깊이, 손 마스크를 사용하면 위 렌더링을 바로 실행할 수 있다. 사진을 교체한 경우에만 다음 전처리를 수행한다. 표면 등록에는 MediaPipe Pose와 Face Mesh를 사용한다. 피사체 손·소매 마스크를 다시 만들 때는 별도의 CPU 환경에 MobileSAM을 설치한다. 제작 당시 가중치는 TinyViT `mobile_sam.pt`, SHA-256 `6dbb90523a35330fedd7f1d3dfc66f995213d81b29a5ca8108dbcdd4e37d6c2f`였다. [MobileSAM 공식 소스 및 가중치](https://github.com/ChaoningZhang/MobileSAM/tree/f706ad9c4eb7f219c00d9050e46328518ffb65d2) · [PyTorch CPU 배포](https://pytorch.org/get-started/previous-versions/)

```sh
python production/detect.py --force "$WORK" hana isol seorin doyun jihu hyeonu
python production/measure_hands.py "$WORK" hana isol seorin doyun jihu hyeonu
python production/measure_hands.py --depth-only "$WORK" hana isol seorin doyun jihu hyeonu
python production/donor_landmarks.py "$WORK/study/people/seorin/data"
```

이솔의 표정 폴더는 `study/data`이고 다른 인물은 `study/people/인물ID/data`이다. 다음 명령은 CPU 마스크 추론 환경을 만들고 등록한 사진에서 마스크를 출력한다. 실제 사용 버전은 torch 2.8.0+cpu, torchvision 0.23.0+cpu, timm 0.9.16, NumPy 2.5.4와 opencv-python-headless 4.11.0.86이다.

```sh
git clone https://github.com/ChaoningZhang/MobileSAM.git "$WORK/MobileSAM"
git -C "$WORK/MobileSAM" checkout f706ad9c4eb7f219c00d9050e46328518ffb65d2
python3.12 -m venv "$WORK/sam-env"
SAM_PYTHON="$WORK/sam-env/bin/python"
"$SAM_PYTHON" -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
"$SAM_PYTHON" -m pip install timm==0.9.16 numpy==2.5.4 opencv-python-headless==4.11.0.86 pillow==13.0.0
"$SAM_PYTHON" -m pip install --no-deps "$WORK/MobileSAM"
WEIGHTS="$WORK/MobileSAM/weights/mobile_sam.pt"
"$SAM_PYTHON" production/prepare_arm_mattes.py "$WORK" "$WEIGHTS" hana isol seorin doyun jihu hyeonu
"$SAM_PYTHON" production/prepare_hand_mattes.py "$WORK" "$WEIGHTS" hana isol seorin doyun jihu hyeonu
"$SAM_PYTHON" production/measure_sleeve_plates.py "$WORK" "$WEIGHTS" hana isol seorin doyun jihu hyeonu
```

## 사진과 영상을 앱에 설치하기

전체 인물의 입력을 복원한 상태에서 다음 명령을 실행한다. `work/app`에는 이 과정에 필요한 한국어 녹음, 음절 시각과 검증 도구가 있다. 만들어진 파일은 실제 앱의 같은 상대 경로에 넣을 수 있다.

```sh
WEB="$WORK/app/apps/web/src"
mkdir -p "$WORK/qa"
for actor in hana isol seorin doyun jihu hyeonu; do
  mkdir -p "$WEB/cast-video/$actor"
  cp "$WORK/gallery/$actor/portrait.webp" "$WEB/cast-video/$actor/portrait.webp"
done
python production/install_cast.py "$WORK" "$WORK/app"
python production/export_live_portraits.py "$WORK" "$WORK/study" "$WEB/cast-live" "$WORK/qa/live-mouths.webp"
python "$WORK/app/scripts/prepare_live_cast_tracks.py" "$WORK"
python "$WORK/app/scripts/prepare_cast_returns.py"
python "$WORK/app/scripts/verify_cast_films.py"
python verification/compare_release.py "$WORK/video" --decode
```

`cast-video`의 포스터는 전신 정면, `portrait.webp`는 선택 카드용 초상이다. `cast-live`에는 새 사진의 입 모양 모음과 18개 무음 영상의 얼굴 추적값을 담는다. 첫 방문 샘플의 음성과 입 모양은 각각의 MP4에 들어 있다.

이번 수정의 질감·윤곽 검사는 `verification/motion-repair/`에 있다. 표정·자세의 시간은 MP4의 프레임 표시 시각을 따른다. `verification/motion60/`의 측정 JSON과 비교 사진은 직전 60fps 배포판을 검수한 기록이다. 그때의 원본 코드와 영상별 해시도 별도로 확인할 수 있다. [직전 60fps 제작 기록](https://github.com/yuilyoung/My_own_AI_assistant/tree/483eb57450645cde1158aae6e3424bf53f629a0b/verification)

## 이전 30fps 배포의 검사 기록

이 절의 두 배포판과 `verification/decoded/release/natural-motion-*` 파일은 30fps 시절의 기록이다. 직전 60fps 배포에서 확인한 손인사와 가리키기의 관절 측정치와 같은 시점의 비교도 별도 파일에 있다. [직전 60fps 손동작 측정](https://github.com/yuilyoung/My_own_AI_assistant/blob/483eb57450645cde1158aae6e3424bf53f629a0b/verification/decoded/release/native-60-arm-checks.json) · [당시 팔 동작 시점 비교](https://github.com/yuilyoung/My_own_AI_assistant/blob/483eb57450645cde1158aae6e3424bf53f629a0b/verification/decoded/release/arm-time-comparison.webp)

당시 54개 영상의 바이트는 Git으로 지정 커밋에서 가져올 수 있다. 아래 명령은 두 커밋을 포함한 같은 저장소에서 실행한다. 이전 영상을 둘 전용 폴더를 사용하므로 새 60fps 영상과 프레임 번호가 섞이지 않는다.

```sh
HISTORY="$WORK/history30"
mkdir -p "$HISTORY/qa/before/encoded" "$HISTORY/video"
cp -R verification/decoded/. "$HISTORY/qa/"
git archive 1417669f923353b16de886cf1c7d673bf7226e77:apps/web/src/cast-video | tar -x -C "$HISTORY/qa/before/encoded"
git archive 3c81a18bd0ebd4734d2f465aee915373b4b9bf42:apps/web/src/cast-video | tar -x -C "$HISTORY/video"
```

`history30/qa/README.md`의 명령으로 두 30fps 배포판의 목·손·표정과 구두·카메라 경계를 같은 프레임에서 비교할 수 있다.

실제 브라우저 비교에는 앱 전체 체크아웃과 해당 버전에서 빌드한 웹 화면이 필요하다. `verification/browser`의 Playwright 도구는 Chromium과 Pixel 7 에뮬레이션에서 같은 영상을 재생하고 캡처한다. `APP`에는 실제 저장소 루트를, 두 빌드 경로에는 각각 이전 버전과 새 버전의 Vite 출력을 지정한다.

```sh
python verification/browser/capture.py before "$OLD_WEB_DIST" --app "$APP"
python verification/browser/capture.py after "$NEW_WEB_DIST" --app "$APP"
python verification/browser/handoff.py "$NEW_WEB_DIST" after
python verification/browser/return.py "$NEW_WEB_DIST" after
```

여섯 사람의 원본 사진과 표면·손 등록값의 출처는 다음 명령으로 별도로 확인한다.

```sh
python verification/check_registration.py "$WORK" hana isol seorin doyun jihu hyeonu
```

## 독립 재생 검증과 재현 결과

384 × 640 영상 54개의 13,416개 프레임은 각각 정확히 1/60초 동안 표시된다. 첫 프레임의 표시 시각은 0초이고 이후 간격도 모두 1/60초다. 압축 MP4와 표시 순서대로 디코딩한 전체 RGB24 화면의 SHA-256을 파일별로 기록했다. 직전 60fps 배포와 비교하면 54편 모두 디코딩한 화면의 해시가 달라졌다. 소스에서 계산한 프레임별 몸 동작 42개, 팔·손 동작 12개, 얼굴 추적 18개도 함께 보존한다. 다음 명령은 설치된 파일을 각각 다시 디코딩해 대조한다. [전체 영상 체크섬](verification/release-sha256.json) · [소스 측정값](verification/reference-performance)

```sh
python verification/compare_release.py "$WORK/app/apps/web/src/cast-video" --decode
```

빈 폴더에 인물 여섯 명의 원본 ZIP을 풀고 C++ 표면 렌더러를 새로 빌드했다. 하나의 끄덕임(138프레임), 이솔의 손인사(205프레임), 서린의 목례(168프레임)와 한국어 인사(477프레임), 지후의 목례(168프레임)와 한국어 인사(252프레임)를 독립 렌더링했다. 여섯 편 1,408프레임의 압축 MP4, 전체 RGB24 픽셀, 프레임별 원본 측정이 일치했다. 하나의 끄덕임은 얼굴 추적 행렬 138개도 대조했다. [독립 재현 기록](verification/reproduction.json)

여섯 명의 사진·마스크를 포함한 원본 274개를 별도 폴더에 복원했다. 선택 카드 6개가 패키지 원본과 일치했고, 기준 전신·입 모양 WebP 12개와 입 위치 JSON도 재제작해 앱 파일과 바이트 단위로 대조했다. 여섯 입 모음의 144개 표정 칸을 디코딩하면 모든 테두리가 중립 얼굴과 정확히 맞으며, 입을 닫은 18개 칸은 내부 픽셀도 중립 얼굴과 일치한다. 이솔의 실제 동작 사진에서 소매 마스크 4개를 다시 추출하고, 대기 상태를 포함한 5개 자세의 손목 기준 손가락 깊이를 다시 계산해 원본 표와 대조했다. [원본 자산 복원 결과](verification/reproduction.json)

이전 30fps 배포에서 수행한 18개 발화의 받아쓰기·입술 궤적과 12개 정적 이미지의 바이트 비교도 당시 자료에서 확인할 수 있다. [한국어 발화 검사 원본](https://github.com/yuilyoung/My_own_AI_assistant/tree/b2b8030d78a1f1a09184398e5763aa5b6679015e/verification/speech) · [당시 정적 이미지 비교](https://github.com/yuilyoung/My_own_AI_assistant/blob/b2b8030d78a1f1a09184398e5763aa5b6679015e/verification/reproduction.json)

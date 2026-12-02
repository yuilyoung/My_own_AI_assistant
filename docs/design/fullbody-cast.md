# 전신 대화 모델

첫 화면의 3D 카드를 선택하면 머리부터 신발까지 보이는 전신으로 시작한다. 모델을 드래그하거나 좌우 방향키를 눌러 돌릴 수 있다. 얼굴 가까이 보기를 누르면 같은 모델의 표정과 입 모양을 확대한다. 다시 전신 보기를 누르면 발밑까지 돌아온다. 카드를 바꾸면 이전 음성과 동작이 멈춘다.

서버에 연결한 뒤 가상 소개팅을 열면 앞서 선택한 성인 3D 캐릭터가 나타난다. 다른 선택으로 시작한 경우 서린이 먼저 나타난다. 이솔·서린·지후·현우 중에서 상대를 바꾸거나 2D를 선택할 수 있다. 하나와 도윤은 일반 대화에 참여한다. 로그인 없이 들을 수 있는 인사·자기소개·대화 샘플은 첫 화면에 있다.

이솔의 기준 사진과 실제 전신 모델을 정면·사선·옆면에서 나란히 볼 수 있다. [전신 비교 화면](fullbody-isol-comparison.webp)

## 모델과 동작

각 인물의 원본은 이 프로젝트에서 생성한 가상 인물의 얼굴 여러 각도와 같은 차림을 입은 전신의 정면·옆면·뒷면이다. Blender에서 USC ICT FaceKit Light의 얼굴 형상을 이 사진들에 맞추고, MakeHuman 체형 위에 머리카락·옷·신발을 모델링했다. 사진에서 추출한 색과 결을 피부와 원단에 입혔다. 텍스처, 얼굴 변형, 전신 골격과 동작이 인물별 GLB 하나에 들어 있다. [ICT FaceKit](https://github.com/USC-ICT/ICT-FaceKit/tree/da5f95a607f5e6b37755b38d3385d7f2853732e5) · [ICT 라이선스](../../apps/web/public/licenses/ict-facekit.txt) · [MakeHuman 출처](../../assets/cast3d/makehuman/README.md)

대기·끄덕임·손인사·고개 숙임·가리키기·갸웃하기·말하기는 1초당 30번의 자세를 기록한다. 고개와 몸통, 손목·손가락에 서로 다른 회전 궤적을 주고 다리 관절로 신발의 접지점을 유지한다. 브라우저는 두 자세 사이를 보간한다. 눈·눈썹·입은 몸짓과 동시에 움직인다. 무료 샘플의 입술 여닫기와 모으기는 실제 한국어 음원 재생 시각을 따른다. 실시간 대화는 음성의 세기와 주파수에 반응한다. [재생 코드](../../apps/web/src/FullBodyRig.ts) · [한국어 음절 타이밍](../../apps/web/src/korean-lips.ts)

실제 표시 속도는 장치에 따라 달라진다. WebGL 소프트웨어 렌더링에서는 원본 사진과 관절을 유지하면서 메시를 단순화한다. 아주 작게 보이는 투명 눈물막은 생략하고, 프레임이 반복해서 늦어지면 내부 해상도를 줄인다. 일반 GPU에서는 피부·섬유의 법선맵과 광택을 사용하는 원본 모델로 시작한다.

허리 숙여 인사의 시선, 몸통, 손과 발은 같은 캐릭터의 같은 시점에서 비교했다. [서서 인사하는 2D·3D 전후 영상](standing-greeting-comparison.mp4) · [이전 버전의 목과 옷깃 비교](fullbody-release-2d-greeting.webp)

## 내보내기와 검사

편집하려면 인물별 Blender 파일을 연다. 모델을 처음부터 재생성할 때는 공통·ICT·인물 입력 ZIP을 한 폴더에 푼다. 새 인사 동작 ZIP에는 여섯 인물의 골격과 Blender 동작이 들어 있다. [새 인사 동작 원본](https://github.com/yuilyoung/My_own_AI_assistant/blob/assets/standing-greeting-v2/creator/standing-greeting-actions.zip) · [인물별 모델 원본](https://github.com/yuilyoung/My_own_AI_assistant/releases/tag/cast-fullbody-v1)

Blender에서 수정한 인물의 GLB와 동작 GLB를 준비한다. 기본 패키징 명령은 실제 `cast_id` 골격에서 Blender로 인사 클립을 다시 계산한다. 편집 원본의 이전 동작 라이브러리도 같은 명령으로 가져올 수 있다. `blender`를 PATH에 추가하거나 `BLENDER_BIN`에 실행 경로를 지정한다. 독립적으로 수정할 때에는 아래 제작 스크립트의 `--library` 옵션으로 동작 GLB에 같은 키를 기록할 수 있다. [전신 인사 제작 스크립트](../../scripts/author_standing_bow.py)

아래 높이는 예시이며 실제 인물의 정수리에서 신발 밑창까지 측정한 미터 값을 쓴다. Windows 설치본과 Render는 같은 웹 빌드를 사용한다.

```sh
python scripts/pack_fullbody_actor.py body.glb body-actions.glb apps/web/src/models3d/isol.glb --height 1.68
blender -b --python-exit-code 1 -P scripts/render_cast_cards.py -- isol
npm --prefix apps/web ci
npm --prefix apps/web run build
python scripts/package_windows_web.py
python scripts/package_windows_web.py --check
python scripts/avatar_studio_smoke.py
python scripts/avatar_frame_pacing.py --formats 3D --output frame-pacing.json
```

이전 상반신 모델은 `python scripts/create_cast_models.py`로 `build/waist-up-cast/`에 재생성할 수 있다. [이전 모델과 비교 자료](original-3d-cast.md)

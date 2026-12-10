# 오리지널 3D 캐릭터 6명

이 문서는 처음 배포한 상반신 모델의 제작 기록이다. 머리부터 신발까지 제작한 후속 모델의 조작법과 제작 자료는 [전신 대화 모델](fullbody-cast.md)에서 확인할 수 있다.

하나와 도윤은 책과 퍼즐을 좋아하는 고등학생, 이솔과 지후는 산책과 음악을 좋아하는 대학생, 서린과 현우는 일상 이야기를 나누는 직장인으로 구성했다. 카드의 한국어 이름·역할·샘플 대사는 제공된 시안을 따른다. 무료 음성 데모는 브라우저에서 재생한다. 서버의 일반 대화에는 여섯 명, 가상 소개팅에는 네 성인이 참여한다.

## 모델과 표정

카드의 5:4 초상은 앱에서 로드하는 모델을 Blender에서 촬영한 것이다. 교실·캠퍼스·사무실·도서관·음악 연습실·카페 배경을 인물별로 적용했다. 드래그하거나 좌우 방향키를 누르면 모델의 다른 각도를 볼 수 있다. [앱의 프로필 카드](original-3d-cards.webp) · [여섯 모델 정면](original-3d-lineup.webp) · [앱에서 회전한 모습](original-3d-lineup-angled.webp) · [같은 각도의 Blender 보정 전후](original-3d-before-after.webp)

각 인물의 얼굴은 이번 작업에서 생성한 정면 초상의 특징점 468개를 추정하고 삼각형 메시로 연결해 만들었다. 각 초상에서 추정한 깊이와 머리 뒷부분의 형상을 함께 사용한다. 입술과 눈꺼풀, 눈썹을 움직일 수 있는 얼굴 변형을 GLB에 저장했다. [기준 초상](../../assets/cast3d/portraits) · [얼굴 추정·삼각분할](../../scripts/fit_cast_portraits.py)

glTF 2.0은 노드의 계층 변환을 지원한다. 이 프로젝트의 GLB는 각 캐릭터의 얼굴·머리·옷·손을 생성한 메시를 부모 관절에 연결한다. 머리와 목의 회전 중심, 팔꿈치와 손목을 분리해 한 부분의 회전이 자식에게 전달되게 했다. 원본 형상과 재생 중 자세를 독립적으로 점검할 수 있다. 모델은 Blender 4.3.2에서 제작했다. 저장소 루트에서 NumPy와 Pillow가 있는 Python으로 `python scripts/create_cast_models.py`를 실행하면 Blender가 메시와 일곱 가지 얼굴 변형을 가공해 GLB를 내보낸다. `blender -b -P scripts/render_cast_cards.py`는 같은 모델로 카드 초상을 만든다. [glTF 사양](https://github.com/KhronosGroup/glTF/tree/main/specification/2.0) · [모델 생성 코드](../../scripts/create_cast_models.py)

인체에는 MakeHuman hm08과 MPFB의 CC0 체형·관절 데이터를 사용했다. Blender에서 인물의 치수에 맞게 목·쇄골·손을 조정하고 옷깃, 소매, 손가락을 실제 모델에서 맞췄다. 셔츠에 V넥과 둥근 목둘레를 직접 내고, 옷으로 가린 피부만 안쪽으로 맞췄다. 열린 옷깃 너머의 셔츠 뒷면이 목을 눌렀던 하나·이솔·서린은 같은 높이의 정면 단면과 좌우 22° 화면에서 다시 확인했다. 의상마다 교복 양모, 블루 옥스퍼드, 아이보리 블라우스, 네이비 트윌, 오트밀 니트, 차콜 골지의 원단 질감을 입혔다. [MakeHuman 원본과 라이선스](../../assets/cast3d/makehuman/README.md) · [Blender 모델링](../../scripts/model_cast_blender.py) · [의상 원단](../../assets/cast3d/textiles)

VRM 1.0은 시선, 눈꺼풀, 감정, 입 모양을 별도 표정 채널로 다룬다. 웃으면서 발화할 때 입이 과도하게 열리는 문제도 설명한다. 이 앱에서는 눈·눈썹·입과 몸짓 관절에 각각 동작을 적용한다. 무료 음원은 한국어 Zipformer 인식기의 토큰 시각이 있는 545개 음절(전체 대본 571개)에서 한글 음절의 모음과 입술 자음을 반영한다. ㅁ·ㅂ·ㅍ에서는 입을 닫고, ㅗ·ㅜ에서는 입술을 둥글게 하며, 실제 오디오 재생 시계를 따른다. 여러 음절을 묶은 토큰의 내부 시각은 보간한다. 실시간 대화 및 대본이 일치하지 않는 구간에는 재생 에너지와 주파수 분포를 사용한다. [발화 시각 추출](../../scripts/align_cast_speech.py) · [한국어 Zipformer](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) · [VRM 표정 명세](https://github.com/vrm-c/vrm-specification/blob/master/specification/VRMC_vrm-1.0/expressions.md) · [3D 관절 구동](../../apps/web/src/CastModel3DRig.ts)

## 동작 비교

2D 관절 동작과 3D 골격 애니메이션의 제작 시계는 60Hz다. 2D는 대기 자세부터 고개 숙이기 127개, 손인사 119개, 가리키기 111개, 갸웃하기 95개, 끄덕이기 53개의 자세를 사용한다. 각 3D 모델의 목례는 2.2초 동안 133개의 자세에서 골반과 척추를 회전시키고 양발을 같은 위치에 고정한다. 머리·몸통·어깨·팔꿈치·손목·검지의 타이밍을 따로 지정한다. 브라우저는 두 자세 사이를 보간하며, 발음은 실제 한국어 음원 재생 시각을 따른다. [동작별 프레임](../../apps/web/src/authored-gestures.ts) · [중간 자세·시계 검증](../../apps/web/src/authored-gestures.test.ts)

하나·이솔·서린의 2D 인사를 데스크톱 Chromium에서 같은 크기와 시각으로 확인했다. 1/60초마다 머리 회전각의 변화를 재면 최대값은 하나 1.77° → 1.37°, 이솔 1.52° → 1.14°, 서린 1.63° → 1.25°였다. 상체가 절반 깊이에 도달하는 시점은 머리보다 67~83ms 늦다. 정면의 쇄골 연결점 오차는 세 인물 모두 0.001 SVG 좌표 단위 이하였다. [2D 인사 동일 시점 비교](cast-60fps-2d.webp)

실제 화면의 프레임 간격은 장치와 장면에 따라 달라진다. 소프트웨어 WebGL 또는 지속적인 프레임 지연을 감지하면 3D 화면의 렌더 해상도와 삼각형 수를 낮추고, 실시간 그림자와 광택 계산을 확산 조명으로 단순화한다. 원본 피부·의상 텍스처와 표정·손의 관절 데이터는 그대로 쓴다. `python scripts/avatar_frame_pacing.py --output timing.json`으로 실제 제시 프레임과 렌더 횟수를 측정할 수 있다. `--headed`는 장치의 브라우저 창을 사용하고, `--swiftshader`는 소프트웨어 렌더링을 강제한다. [기기별 측정 스크립트](../../scripts/avatar_frame_pacing.py)

| 참고 동작 | 원본에서 확인한 점 | 구현에 사용한 점 |
| --- | --- | --- |
| Cubism Haru `m26` | 4.97초, 30fps, 곡선 63개. 몸통 Y가 3.433초에 −7, 머리 Y가 3.500초에 −22에 닿는다. 복귀 키는 각각 3.900초와 3.967초다. | 머리와 몸통의 타이밍을 나눴다. 앱의 고개 숙임은 사용자 시안에 맞춰 머리가 먼저 움직인다. |
| three.js `RobotExpressive/Wave` | GLB의 손인사 클립에는 18개 애니메이션 채널이 있다. 머리, 오른쪽 위팔·아래팔의 회전 트랙에는 각각 0~1.833초 구간의 키 45개가 있다. | 손인사를 위팔·팔꿈치·손목으로 나눠 같은 재생 시계에서 순차적으로 움직인다. |
| CMU `141_16 Wave Hello` | 기존 관절 분석에서 초기 팔꿈치 굽힘은 0초 45°, 0.13초 82°, 0.20초 91°였다. | 손이 얼굴 가까이 올라오는 동안 아래팔이 먼저 굽고 손목 흔들림이 뒤따르도록 했다. |

원본 곡선의 시간과 키 개수는 공개 모델 파일에서 읽었다. 참고 모델의 메시나 애니메이션 클립은 앱에 배포하지 않는다. [Haru 원본](https://github.com/Live2D/CubismWebSamples/blob/b1de66b0b1f1cb881d95fb6158622aeb6a2827bd/Samples/Resources/Haru/motions/haru_g_m26.motion3.json) · [RobotExpressive 원본](https://github.com/mrdoob/three.js/tree/940edbc5bd982d1cd73721d4c156f70a1806bd10/examples/models/gltf/RobotExpressive) · [CMU·Haru 비교 기록](isol-greeting-benchmark.md)

## 한국어 발화와 전환

여섯 캐릭터는 Supertonic 2의 서로 다른 스타일로 합성한 인사·자기소개·대화 음원을 제공한다. 학생의 짧은 질문, 대학생의 제안, 직장인의 존댓말을 대사와 음성 설정에 반영했다. 기존 2D 여성 캐릭터의 인사·자기소개 여섯 편을 공유하고 여섯 명의 대화 샘플과 남성 인사·자기소개를 추가했다. 대화 응답을 실시간으로 낭독하려면 설정한 서버의 음성 워커가 필요하다. [대사와 음원](../../apps/web/src/cast3d-audio.ts) · [한국어 음성 워커와 사용 조건](../../workers/tts-supertonic/README.md)

18개 샘플을 디코딩해 음성과 한국어 인식 결과를 검사했다. 길이는 3.64~8.14초이며 공백과 문장 부호를 제외한 대본과 인식 결과가 16개에서 일치했다. 나머지 두 개는 음성 인식기의 ‘이에요/이예요’, ‘예요/에요’ 표기 차이였다. [음원별 결과와 SHA-256](cast-voice-verification.json)

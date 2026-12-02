# 전신 캐릭터 Blender 제작 자료

각 캐릭터의 `*-ict-study.blend`에는 얼굴, 안구, 치아, 눈꺼풀, 헤어, 의상과 신발, 51개 본의 전신 리그 및 재질에 사용한 이미지가 들어 있다. Blender 4.3에서 편집할 수 있다. 같은 이름의 GLB에는 웹에서 읽을 수 있는 메시, 본, 표정과 텍스처가 들어 있다. `cast-rig-manifest.json`은 실제 GLB에서 본 이름, 표정 채널, 용량 및 SHA-256을 읽어 기록한다.

## 제작한 사람과 자료

여섯 인물의 정면·사선·옆모습과 전신 정면·측면·뒷모습은 이 작업을 위해 생성한 가상 인물 이미지다. 서로 관련된 이미지 사이에도 얼굴 깊이, 의복 주름, 손 위치가 다르다. 이 파일은 해당 이미지에 맞추어 만든 해부학 기반 추정 모델이다. 머리 정면과 볼의 피부색은 원본 사진에 맞추었고, 뒷머리와 가려진 귀·옷감은 드러나는 시점을 바탕으로 구성했다.

얼굴은 USC Institute for Creative Technologies의 ICT-FaceKit Light 중립 메시, 40개 인물 성분과 18개 표정 타깃을 사용한다. MIT 라이선스 전문과 제작자 표기는 이 자료의 `source/LICENSE`와 `source/CREDITS.md`에 들어 있다. [USC ICT-FaceKit 제작자·원본](https://github.com/USC-ICT/ICT-FaceKit/tree/da5f95a607f5e6b37755b38d3385d7f2853732e5)

전신은 MakeHuman hm08 원본, MPFB 체형 타깃, 리그 관절 가중치를 사용한다. CC0 전문은 `source/makehuman/CC0.txt`에 있으며, 모든 자산의 원본 위치와 기여자 목록은 같은 디렉터리의 README에 있다. [MakeHuman 원본](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data/3dobjs/base.obj) · [MPFB 자산](https://github.com/makehumancommunity/mpfb2/tree/d9648f3257a0b9712281d466245f30d656250154/src/mpfb/data)

시드에는 이 프로젝트에서 앞서 제작한 각 캐릭터의 원본 두상과 초상 등록 좌표를 사용했다. 새 모델에는 각각 별도로 피팅한 ICT 얼굴, 피부·홍채 재질, 치아·입안, 캐릭터별 헤어, 실제 전신과 양손 및 착화 상태의 발이 들어 있다. [시드 캐릭터 제작 기록](https://github.com/yuilyoung/My_own_AI_assistant/tree/76387c55adc4a31d0a3e1593c671b8c1e06fa856)

## 다시 만들기

공통 creator ZIP과 원하는 캐릭터의 creator ZIP을 같은 빈 폴더에 푼다. 공식 ICT 원본을 담은 ZIP도 같은 위치에 풀면 오프라인에서 재현할 수 있다. 아래 예시는 그 폴더에서 실행한다. Blender의 Python이 NumPy, Pillow, SciPy를 불러올 수 있어야 한다. Debian 제공 Blender 4.3.2에서 검사했다. 원본 ZIP을 생략했을 때만 고정된 버전에서 `python scripts/get_sources.py`로 파일을 내려받는다.

```sh
export CAST_STUDY_ACTOR=isol
mkdir -p output
blender -b -t 2 --factory-startup --python-exit-code 1 \
    -P scripts/author_ict_study.py -- --full-body --groom
blender -b output/isol-ict-study.blend --python-exit-code 1 \
    -P scripts/check_packed_scene.py
blender -b output/isol-ict-study.blend --python-exit-code 1 \
    -P scripts/render_study_proof.py
```

제공한 파일에는 얼굴 피팅 결과와 텍스처가 들어 있다. 얼굴을 직접 다시 피팅하려면 Python 환경에 `numpy scipy pillow mediapipe==0.10.21 opencv-python`을 설치하고 `python scripts/prepare_actor.py isol`을 실행한다. 이어서 위의 Blender 명령을 실행하면 된다. 다른 캐릭터는 `CAST_STUDY_ACTOR`를 `hana`, `seorin`, `doyun`, `jihu`, `hyeonu` 중 하나로 바꿔 사용한다.

Blender에서는 Z가 위쪽이고 인물이 −Y를 향한다. GLB에서는 Y가 위쪽이고 인물이 +Z를 향하며 한 단위는 1미터다. `Hips`가 전신 움직임의 기준이고, 얼굴·속눈썹·안구·치아에는 같은 이름의 표정 타깃이 있다. 말할 때 각 관련 메시의 `jawOpen`, `mouthPucker`, `mouthFunnel`, `mouthClose` 등 해당 채널을 함께 움직인다. 발가락, 양손의 손가락과 고개를 독립적으로 포즈할 수 있다. 제작 장면의 시간 기준은 초당 30프레임이며, 실시간 재생 속도는 GPU와 뷰포트 크기에 영향을 받는다.

## 편집 가능한 몸동작

각 `*-editable-character.zip` 안에는 텍스처가 들어 있는 Blender 전신 캐릭터와 같은 비율을 쓰는 Blender 동작 리그가 있다. 캐릭터 파일을 열고 File → Append → Action에서 동작 리그의 Action을 가져오면 51개 본의 키를 편집할 수 있다. 각 동작의 시간 기준은 30fps다. `cast-editable-motion.zip`에는 여섯 리그와 원래의 편집 스크립트, 녹음과 동기화하는 프레임별 얼굴 변형값과 검증 결과가 들어 있다. [동작 제작 설명](motion/README.md)

## 비교 화면

전신 카메라는 동일한 자세에서 발바닥과 정수리 사이 높이를 맞춘다. 얼굴 비교에는 생성 원본, 이전 웹 캐릭터의 실제 렌더, 새 모델의 실제 렌더를 넣었다. 정면·사선에서 피부와 머리의 경계, 채색 주름과 실제 의상 외곽, 눈을 감았을 때 눈꺼풀과 입을 열었을 때 실제 치아를 확인할 수 있다. 새 의상은 관절의 가중치를 따라 움직이며, 원본처럼 변하는 모든 잔주름을 천 시뮬레이션으로 재현하지는 않는다.

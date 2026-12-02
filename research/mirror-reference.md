# 사진처럼 보이는 소개팅 상대를 만들기 위한 조사

## Mirror에서 확인할 수 있었던 범위

2026년 12월 2일, Playwright Chromium에서 `https://mirror-apps.com/`의 홈페이지를 데스크톱 1440×900과 Pixel 7 에뮬레이션으로 각각 열었다. 두 환경 모두 `net::ERR_TUNNEL_CONNECTION_FAILED`가 발생했고 사이트로부터 문서 응답을 받지 못했다. 별도 HTTPS 요청에서 실행 환경의 프록시가 연결을 거절한 점도 확인했다. 따라서 Mirror의 실제 프로필, 대화 영상, 상품 구성, 모델 구조, 프레임레이트는 미확인이다. 아래는 우리 앱의 실측과 독립적인 기술 자료다. [조사 대상](https://mirror-apps.com/) · [Playwright 원본 기록](playwright-result.json)

## 전신 모델 제작 전 상태

전신 교체 전 커밋 67c56b7의 성인 네 명에게는 각각 512×512 정면 기준 사진 한 장이 있다. 실제 공개용 GLB를 회전하면 정면 사진에 담기지 않은 귀 뒤쪽·머리카락 외곽과 입 안이 드러난다. 동일한 인물의 옆모습, 입을 벌린 상태, 깜박이는 눈과 조명에 따른 피부 반응을 확인해야 대화 상대가 카드의 인물처럼 보이는지 판단할 수 있다. 메시에 적용된 삼각형 수나 동작 인식 테스트만으로 이 차이를 측정할 수는 없다. [기준 초상](https://github.com/yuilyoung/My_own_AI_assistant/tree/67c56b7/assets/cast3d/portraits) · [이전 모델의 회전 화면](https://github.com/yuilyoung/My_own_AI_assistant/blob/67c56b7/docs/design/original-3d-lineup-angled.webp)

## 어떤 기술이 무엇을 만드는가

| 방식 | 얻을 수 있는 결과 | 적용 조건 |
| --- | --- | --- |
| USC ICT-FaceKit Light와 Blender | 눈꺼풀, 안구, 입술, 치아, 혀를 갖춘 실제 3D 얼굴을 맞추고 표정을 편집할 수 있다. 휴대폰 브라우저에서 카메라를 회전할 수 있는 GLB로 내보낼 수 있다. | 배포된 Light 자료는 MIT 조건이다. 인물의 동일성과 피부·머리카락 질감은 별도의 원본 사진과 제작 작업으로 확보해야 한다. [공식 자료](https://github.com/USC-ICT/ICT-FaceKit/blob/da5f95a607f5e6b37755b38d3385d7f2853732e5/README.md) · [라이선스](https://github.com/USC-ICT/ICT-FaceKit/blob/da5f95a607f5e6b37755b38d3385d7f2853732e5/LICENSE) |
| COLMAP과 여러 시점의 촬영 | 같은 인물을 서로 다른 카메라 위치에서 촬영한 영상으로 보이는 지점의 3D 위치를 추정한다. 이 결과를 바탕으로 메시를 제작하거나 가우시안으로 여러 시점의 모습을 재현할 수 있다. | 촬영 시 인물과 조명을 고정하고 사진 사이에 겹치는 특징이 있어야 한다. 생성형 AI로 추정한 뒷모습에는 실제로 측정된 깊이가 없다. 정적인 재구성 후에는 발화·눈꺼풀·몸짓용 리깅이 따로 필요하다. [COLMAP 튜토리얼](https://github.com/colmap/colmap/blob/4.2.1/doc/tutorial.rst) · [gsplat 입력](https://github.com/nerfstudio-project/gsplat/blob/v1.5.3/examples/datasets/colmap.py) |
| Alibaba LAM | 단일 초상으로 모션을 구동할 수 있는 3D 가우시안 얼굴을 생성하는 연구다. | 공식 가중치는 CC BY-NC 4.0이며 CUDA 환경이 필요하다. 월 구독 상품에 이 가중치를 쓰려면 상업 이용 권리가 필요하다. [공식 자료](https://github.com/aigc3d/LAM/blob/339573649dd93df4cba8093a964e85a80d1b61f3/README.md) · [가중치 조건](https://github.com/aigc3d/LAM/blob/339573649dd93df4cba8093a964e85a80d1b61f3/LICENSE_WEIGHT) |
| MuseTalk 1.5 | 촬영 영상에서 입 주변을 음성에 맞게 생성한다. 제작진은 미리 준비한 인물 영상과 Tesla V100에서 30fps 이상을 보고했다. | 고정 카메라 영상에 적합하다. 사용자 드래그로 새 시점의 얼굴을 그리려면 별도의 3D 표현이 필요하다. 한국어 실측과 학습 데이터·의존성의 상업 이용 조건은 별도로 확인해야 한다. [실험 조건](https://github.com/TMElyralab/MuseTalk/tree/c7513c27150a86d8c11222a5058940269fd06196) · [고지](https://github.com/TMElyralab/MuseTalk/blob/c7513c27150a86d8c11222a5058940269fd06196/NOTICE) |
| NVIDIA Audio2Face-3D | 음성에서 이미 제작된 얼굴의 표정·입술 변형을 계산한다. 브라우저의 3D 카메라와 함께 사용할 수 있다. | CUDA GPU와 호환 리그가 필요하다. SDK와 모델 배포 조건이 다르다. 얼굴을 사진처럼 제작하는 작업은 별도로 필요하다. [SDK](https://github.com/NVIDIA/Audio2Face-3D-SDK) · [모델별 사용 조건](https://github.com/NVIDIA/Audio2Face-3D-Samples#license) |

## 30fps를 확인하는 방법

1. **제작 시간축.** 인사, 손인사, 가리키기, 갸웃하기의 자세는 1/30초 간격의 프레임에 배치한다. 시선이 먼저 이동하는 프레임, 팔꿈치가 접히는 프레임, 손목과 손가락이 따라오는 프레임을 따로 비교한다. 빠른 디스플레이에서는 두 프레임 사이를 보간할 수 있다.
2. **실시간 대화.** 모델 로딩을 마친 뒤 활성화된 미리보기에서 동작별 실제 렌더 횟수와 프레임 간격을 측정한다. 초당 30프레임에서 간격은 약 33.3ms다. 평균값과 함께 느린 프레임의 간격, 측정한 기기·해상도·렌더러를 기록한다. 실제 발화 시각에 맞춰 입 모양을 평가한다.
3. **영상 예시.** 내보낸 파일은 타임스탬프와 프레임 개수, 실제로 서로 다른 프레임인지 검사한다. 오프라인에서 만든 30fps 영상과 실시간 브라우저 측정값은 따로 기록한다.

# 실사 캐릭터의 동작과 60fps 재생

2026년 12월 10일, 기존 `main`의 여섯 캐릭터를 기준으로 영상을 전환할 때 자세가 튀는 원인을 조사했다. 이솔의 손인사에서는 어깨 높이에 있던 손이 허벅지 옆으로 내려오는 0.73초 분량을 플레이어가 0.31초 만에 재생할 수 있었다. 손을 내리는 속도는 파일의 프레임률과 별개로 플레이어가 바꾸고 있었다. [조사 기준 커밋](https://github.com/yuilyoung/My_own_AI_assistant/commit/3c81a18bd0ebd4734d2f465aee915373b4b9bf42)

## 기존 영상에서 측정한 현상

- 이솔의 무음 손인사는 384×640, 30fps, 103프레임이었다. `rea-video probe`와 `survey`로 본 전 구간은 카메라가 고정된 한 쇼트였다. 원본 71·76·82·88·93번 프레임을 따로 디코딩해 보니 손바닥이 바깥을 향한 상태에서 팔꿈치가 펴지고, 손이 몸 쪽으로 내려오면서 손가락이 아래를 향했다. 이 동작의 각 단계가 원본에 들어 있었다. [이솔의 조사 시점 영상](https://github.com/yuilyoung/My_own_AI_assistant/blob/3c81a18bd0ebd4734d2f465aee915373b4b9bf42/apps/web/src/cast-video/isol/wave.mp4) · [rea-video 판독 절차](https://github.com/JuneYaooo/rea-video/blob/601e82b76234690de3101fcf8d43d01956cea1e3/skills/rea-video/SKILL.md)
- 당시 플레이어는 같은 인물에게 다음 동작을 요청하면 현재 자세와 비슷한 복귀 프레임을 찾아 최대 2.5배속으로 재생했다. 여섯 명의 무음 동작 다섯 개에서 복귀가 가능한 시작점 1,719개를 전수 계산하니 931개가 2배속 이상이었다. 이솔은 71번 프레임에서 요청하면 71→93번을 2.40배속으로 재생하도록 설정돼 있었다. 수치는 테이블의 가능한 시작점 수이며 실제 사용 빈도는 별도로 측정해야 한다. [기존 재생 속도 공식](https://github.com/yuilyoung/My_own_AI_assistant/blob/3c81a18bd0ebd4734d2f465aee915373b4b9bf42/apps/web/src/cast-gesture-return.ts#L125-L133) · [당시의 복귀 프레임 인덱스](https://github.com/yuilyoung/My_own_AI_assistant/blob/3c81a18bd0ebd4734d2f465aee915373b4b9bf42/apps/web/src/cast-returns.json)
- 목례의 기준으로 삼은 CMU 실측에서는 120Hz에서 머리와 몸통 기울기의 정점이 네 프레임 어긋났고, 몸통이 거의 다 펴진 뒤에도 고개가 잠시 아래를 향했다. 60fps에서 이 정도 시차는 약 두 프레임이다. 이는 특정 사람의 깊은 절을 측정한 값이다. 가벼운 인사에는 골반의 균형 이동과 회복 순서를 참고하고, 각 캐릭터의 턱·옷깃과 발바닥을 확대해 확인할 수 있다. [실측 구간과 관절 궤적](human-bow-reference.md)

## 대화 연출과 영상 생성 자료

| 확인한 자료 | 이번 작업에 적용할 판단 |
| --- | --- |
| Mirror | Playwright Chromium 데스크톱 1440×900과 Pixel 7 에뮬레이션 모두 첫 문서를 받기 전에 `ERR_TUNNEL_CONNECTION_FAILED`가 발생했다. 이 환경에서 Mirror의 실제 장면, 촬영 방식, 모델 종류, 프레임률은 확인할 수 없었다. [조사 대상](https://mirror-apps.com/) |
| 연애 시뮬레이션 Monika After Story와 음성 동반자 AIRI | 전자는 상대의 대답에 맞춰 인사 대사와 포즈를 바꾼다. 후자는 소리의 크기와 모음 가중치를 받아 입이 열리고 닫히는 속도를 경과 시간에 맞춰 따로 계산한다. 질문 전의 시선, 질문 뒤 기다리는 표정, 말이 끊길 때 닫히는 입을 따로 연출할 근거다. [대답별 포즈·대사](https://github.com/Monika-After-Story/MonikaModDev/blob/01f1906a10e79fffd3f9e69dd68721b635bec7ab/Monika%20After%20Story/game/script-greetings.rpy#L3297-L3319) · [음성 기반 입 모양](https://github.com/moeru-ai/airi/blob/3f651a6a545c33cf3e63cf68d9ebe1ec42632a52/packages/model-driver-lipsync/src/shared/wlipsync/vowel-driver.ts#L98-L120) |
| Google Nano Banana와 Veo | Nano Banana의 공식 예제는 인물 이미지를 여러 차례 편집하고, 생성한 스프라이트 시트를 GIF로 조립한다. 기존 얼굴·의상·전신을 고정할 기준 사진을 만드는 데 해당한다. Veo 3.1은 최대 세 장의 참고 이미지와 동작 설명으로 영상을 생성하며, 시작·끝 프레임을 지정하는 별도 예제도 있다. 이 두 기능의 동시 지원 여부는 모델별로 확인해야 한다. [Nano Banana 제작 예제](https://github.com/google-gemini/cookbook/blob/659fad17dfdee365e7ef43a4cd1c54ec111f8d06/quickstarts/Get_Started_Nano_Banana.ipynb) · [Veo 인물 참조](https://github.com/GoogleCloudPlatform/generative-ai/blob/a1c9df68472db37a0662d7d7d9fe409d11910e14/vision/getting-started/veo3_reference_to_video.ipynb) · [시작과 끝 프레임 제어](https://github.com/GoogleCloudPlatform/generative-ai/blob/a1c9df68472db37a0662d7d7d9fe409d11910e14/vision/getting-started/veo3_advanced_controls.ipynb) |
| Meta Audio2Photoreal | 실제 대화 음성에서 실사 인체 동작을 합성하는 연구다. 공식 구현은 얼굴과 몸의 동작을 따로 생성한 뒤, 같은 인물의 표면으로 렌더링한다. 움직임을 판독할 때도 입술과 턱은 발음 시각에서, 손·상체는 대사의 강세와 상대의 말이 끝나는 시점에서 따로 살펴볼 수 있다. [공개 구현 및 얼굴·몸 생성 절차](https://github.com/facebookresearch/audio2photoreal/blob/eaadca73a29a2217a1a1645145635626fcb4f7b9/README.md#L27-L42) |
| Kling과 Google Research FILM | Kling의 공개 클라이언트는 시작·끝 이미지로 영상을 요청하며, 별도 립싱크 작업에 영상과 음성을 전달한다. FILM은 이미 주어진 인접 영상 프레임 사이의 중간 영상을 추정한다. 기존 동작에서 손이 소매 뒤로 사라지거나 턱이 칼라를 가릴 때는 중간 프레임의 경계까지 직접 확인해야 한다. [Kling 이미지 입력](https://github.com/KlingAIResearch/ComfyUI-KLingAI-API/blob/af14fd116f83c1d505edd77ca6c7412306412004/py/api/image2video.py) · [Kling 립싱크 입력](https://github.com/KlingAIResearch/ComfyUI-KLingAI-API/blob/af14fd116f83c1d505edd77ca6c7412306412004/py/api/lip_sync.py) · [FILM의 중간 프레임 생성](https://github.com/google-research/frame-interpolation/blob/69f8708f08e62c2edf46a27616a4bfcf083e2076/README.md#L85-L115) |

## 60fps에서 확인할 부분

1. **영상 시간과 실제 움직임.** 인코딩된 프레임의 표시 시각이 1/60초 간격인지 확인한다. 손이 들리는 중간처럼 연속해서 움직이는 구간에서는 새 프레임의 손목·손끝 위치를 앞뒤 프레임과 대조한다. 휴지기의 정지는 유지한다. 인코딩된 초당 프레임 수와 브라우저가 실제로 표시한 프레임 수는 각각 기록한다.
2. **전신의 가림과 균형.** 목례는 발을 기준으로 골반·가슴·머리의 이동을 따라가고 가장 깊은 곳에서 턱과 칼라를 확대한다. 손인사는 들어 올리기·손 방향 바꾸기·내리기를 따로 보며 손가락과 소매 끝에 두 겹 윤곽이 남는지 확인한다. 정면 화면에서 턱과 쇄골 사이에 보이는 픽셀 수는 고개 각도에 따라서도 달라진다. [기존 여섯 명의 손목·얼굴 비교](natural-motion-detail.webp)
3. **전환과 발화.** 같은 인물에서 동작을 바꿀 때 손의 위치와 진행 방향이 이어지는지 본다. 인물 자체를 바꿀 때는 이전 음성·동작이 끝나는 시점과 새 인물이 나타나는 시점을 확인한다. 한국어 샘플의 첫 음절, 문장 속 쉼, 마지막 입 닫힘을 원래 음성 시각과 비교한다. 영상 FPS나 슬로모션 배율을 바꿔도 그 시각은 유지해야 한다.

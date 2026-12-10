# Live2D 연결에 필요한 자산

현재 UI·API·음성 흐름은 구현되어 있지만 `UnavailableAvatar`가 실제 SDK를 대신하고 있다. 완성된 캐릭터 대화를 검증하려면 아래 자산이 필요하다.

## nizima LIVE에서 선택한 동작 녹화하기

nizima LIVE가 실행되는 **같은 PC**에서 선택한 모델의 최종 Cubism 파라미터를 녹화할 수 있다. 녹화 파일의 전체 파라미터는 해당 Live2D 모델과 앱의 로컬 Cubism 어댑터로 재생한다. 기본 하나·이솔·서린은 SVG/WebP 관절 리그를 사용한다. 이 원화에 머리·몸통을 적용하는 저작 절차는 아래에 있다. [nizima LIVE 공식 연결 절차](https://github.com/Live2D/nizimaLIVEPluginAPI/blob/444c0f96e97b0cb9de2e014649abacdf46156782/README.md) · [프레임별 파라미터 형식](https://github.com/Live2D/nizimaLIVEPluginAPI/blob/444c0f96e97b0cb9de2e014649abacdf46156782/methods.md#notifyframeupdated)

1. 녹화할 모델을 nizima LIVE에서 선택하고 플러그인 기능을 켠다. 저장할 폴더 안에 기존 파일과 겹치지 않는 이름을 고른다. Windows에서 Node.js 22.4 이상을 사용해 프로젝트 루트에서 실행한다.

   ```powershell
   node scripts/record-nizima-motion.mjs --seconds 5 --out "$env:TEMP\bow-take01.motion3.json"
   ```

2. 처음 실행하면 nizima LIVE 플러그인 매니저에서 **My own AI assistant motion recorder**를 활성화한다. 기본 포트는 22022이며 포트가 다르면 `--port`에 매니저가 표시한 번호를 넣는다. 콘솔에 녹화할 모델 ID가 나타나면 동작을 시작한다. 녹화기는 해당 모델이 보내는 눈·머리·몸 등 Cubism 파라미터를 이벤트 시각에 맞춰 저장한다. 포즈가 같을 때는 정지 구간의 양 끝을 남긴다. 녹화 후 파일명, 모델 ID, 수신 표본 수, 시간과 실측 주파수가 표시된다.
3. 모델을 바꾸거나 승인을 해제하면 해당 테이크는 중단된다. 재접속용 플러그인 토큰은 Windows 현재 사용자 폴더 `%LOCALAPPDATA%\.my-own-ai-assistant\nizima-plugin-token`에 저장된다. 도구는 같은 PC의 `ws://localhost`에만 연결한다.
4. 해당 모델의 **개인용 export 사본**에서 결과를 `motions/bow-take01.motion3.json`에 놓는다. 사본의 `.model3.json`의 `FileReferences.Motions`에 `"NizimaBow": [{"File": "motions/bow-take01.motion3.json"}]` 그룹을 추가한다. 기존 모션 그룹을 유지한다.
5. 앱에서 아래의 로컬 경로 설정 후 **모델 JSON 검사**, **참조 파일 접근 검사**을 진행한다. 의미 매핑에서 **허리 숙여 인사**에 `NizimaBow`를 지정하고 **로컬 Cubism 어댑터 연결** 후 모션 테스트 버튼으로 확인한다. 실제 표시에는 해당 모델의 `.moc3`, 텍스처, 호환되는 로컬 SDK 어댑터가 필요하다. 영상 비교용으로 전달할 것은 녹화한 `.motion3.json`과 동일한 모델에서 재생한 클립이다.

검증에서는 공식 프로토콜 형식을 따르는 합성 이벤트를 로컬 WebSocket으로 전송해 최초 등록과 토큰 재접속을 각각 실행했다. 비균일 시각의 5개 표본으로 만든 0.12초 모션을 공식 Cubism Web Framework에서 읽어 두 개의 파라미터 곡선과 최대값을 확인했다. 2026년 12월 10일 Cloud Linux의 기본 포트 22022는 IPv4·IPv6 모두 연결을 거부했다. 같은 환경에서 기본 설정으로 녹화기를 실행하자 연결 종료로 끝났고 촬영 파일이 생기지 않았다. 실제 사용자 PC의 nizima LIVE 검증은 해당 PC에서 녹화할 때 가능하다. [녹화기](../scripts/record-nizima-motion.mjs) · [모델 선택·권한·표본 시계 테스트](../apps/web/src/NizimaMotionRecorder.test.mjs)

## 녹화한 인사를 하나·이솔·서린 원화에 적용하기

모델의 파라미터 창에서 고개를 끄덕일 때의 머리 축과 허리를 숙일 때의 몸통 축을 확인한다. 먼저 똑바로 섰을 때의 값과 목표 깊이에서의 값을 각각 기록한다. 예를 들어 머리 `ParamAngleY`가 5에서 −15로, 몸통 `ParamBodyAngleY`가 −2에서 6으로 변했으면 변화량은 각각 −20과 +8이다. 아래 명령은 이 예의 녹화에서 0.4초부터 3초까지를 이솔의 원화에 연결한다. 실제 모델에 해당하는 ID·부호·값과 동작 구간을 사용한다.

```powershell
node scripts/import-nizima-bow.mjs "$env:TEMP\bow-take01.motion3.json" --actor isol --head ParamAngleY=-20 --body ParamBodyAngleY=8 --from 0.4 --to 3
```

- `--actor`는 `hana`, `isol`, `seorin` 중 한 명이다. 시작 프레임이 기준 자세다. 두 축을 0–1 범위로 변환해 1/60초마다 평가한다. 마지막 프레임의 숙임이 목표 가동 범위의 2.5%를 넘으면 동작을 마저 복귀시킨 구간을 고르도록 안내한다.
- 원래 녹화 시계에 맞춰 두 채널을 샘플링한다. 원본 카메라/추적기의 표본 사이에는 기록된 곡선을 보간한다. 끝 시각은 다음 60Hz 눈금까지 최대 한 프레임 유지한다. 원본이 30Hz이면 실제로 측정한 자세는 여전히 초당 30개다.
- 결과는 `apps/web/src/recorded-bows/isol.json`에 저장된다. 기존 파일은 덮어쓰지 않는다. `--out-dir`로 임시 폴더에 후보를 여러 개 만들 수 있다. 사용할 파일만 해당 배우 파일명으로 넣고 `apps/web`에서 `npm run build`를 실행한다. 기본 아바타에서 배우를 선택해 **인사하기**를 누른다.
- 네이티브 리그는 측정한 머리와 몸통 곡선을 배우별 두 관절의 각도에 적용한다. 시선과 무게 이동은 새 길이에 맞춘 기존 저작 곡선을 사용한다. 결과 파일에는 두 개의 정규화 곡선과 60Hz 표기만 들어간다. 배우 파일을 만들지 않은 원화에는 기본 인사가 재생된다.

공식 Haru m26에서 머리와 몸통이 0으로 시작해 0으로 돌아오는 1.00–4.50초를 적용했다. 짧게 끄덕인 다음 깊게 숙이는 이 구간을 공식 Cubism Web Framework와 211프레임씩 대조했다. 두 곡선 422개 값의 최대 정규화 오차는 0.000000496 미만이었다. 가장 깊은 자세는 몸통이 146번, 머리가 150번 프레임에 도달했다. 이솔 파일만 넣은 임시 빌드의 실제 첫 방문 화면에서 Playwright로 세 배우의 인사 버튼을 눌렀다. 2.50초에 이솔은 머리가 41.17°, 몸통이 31.54° 숙여졌고, 3.75초에는 두 각도가 0°였다. 하나·서린은 기본 인사를 마쳐 2.50초에 이미 0°였다. 이 공식 샘플은 임시 검증에만 사용했다. [저작 변환기](../scripts/import-nizima-bow.mjs) · [회귀 시험](../apps/web/src/recorded-bow.test.mjs) · [Haru 원본 분석](design/isol-greeting-benchmark.md)

## 전달할 파일

- 공식 **Cubism SDK for Web** 원본 압축파일: 버전/revision, Core, Framework, 포함된 라이선스·고지 파일을 유지한다.
- 사용할 캐릭터의 **실행용 export 전체 폴더**: `.model3.json`, 참조된 `.moc3`, 텍스처, 표정·모션, physics/pose 등 모델 JSON이 참조하는 부속 파일. `.cmo3` 원본만으로 브라우저 실행을 대신할 수 없다.
- 캐릭터 출처, 버전, 개인 로컬 테스트에 사용할 수 있는 조건. 사용 조건을 별도로 수락해야 하는 경우 사용자가 직접 확인한다.

기존 파일을 제공하거나, 공식 SDK와 선택한 공식 샘플 모델을 개인 로컬 검증에 사용하도록 지정할 수 있다. **공개 HTTPS Gateway에서는 `/avatar-local/` 요청을 차단하고 `ASSISTANT_AVATAR_DIR` 동시 설정을 거부한다. 로컬 PC에서 클라우드 LLM API를 선택하는 기능은 계속 사용할 수 있다.** 확인된 자산은 비공개 로컬 경로에서 읽고 임의로 공개 저장소에 재배포하지 않는다. `.gitignore`는 SDK/모델 로컬 디렉터리를 제외한다.

## 확보한 뒤 진행할 작업

파일 목록·SHA-256·revision을 기록하고 실제 SDK API에 맞는 어댑터를 구현한다. 실제 모델의 파라미터/표정/모션 목록을 읽어 허용된 neutral/happy/concerned/surprised/curious/thoughtful, idle/nod/greeting/tilt/point을 매핑한다. 없는 표정/모션을 임의로 성공 처리하지 않는다. 실제 렌더링, 음성 입모양, 취소·언로드, 오류 및 누락 자산 테스트를 수행한다.

`assets/manifest.example.json`은 기록 양식이며 현재 자동 로더가 아니다. 파일을 복사하는 것만으로 Live2D가 활성화되지 않는다. 실제 LLM/STT/TTS 가중치와 Windows 실기기 검증도 별도로 필요하다.

## 로컬 모델 JSON 사전 검사 (새 기능, 렌더링 아님)

1. 공식 SDK/Core 및 사용할 캐릭터의 이용 조건을 확인한다. Core·모델을 공개 Git 저장소에 커밋하지 않는다.
2. 내보낸 캐릭터 전체 폴더는 웹 빌드 밖의 비공개 디렉터리(예: `C:\\private-avatar-assets\\Haru\\`)에 둔다. `apps/web/public/avatar-local/`은 Vite 빌드시 `dist/`에 복사될 수 있어 사용하지 않는다.
3. `cd apps/web; npm ci; npm run build`로 React를 빌드한 뒤, `ASSISTANT_AVATAR_DIR=C:\\private-avatar-assets` 같은 로컬 환경 변수를 설정하고 **loopback Gateway**를 시작한다. 모델·SDK 파일 자체는 `dist/`에 복사하지 않는다.
4. React 화면의 **모델 JSON 검사**에 `/avatar-local/Haru/Haru.model3.json`처럼 실제 파일명을 입력한다.

**모델 JSON 검사**는 model3 메타데이터의 Moc·Textures·Expressions·Motions 및 모션의 선택적 `Sound`·LipSync 그룹을 읽고 안전한 상대 경로만 허용한다. 모션 `Sound`가 지정되어 있으면 해당 음성 파일도 HEAD 검사 대상이 된다. 빈 `Sound`는 허용하되 누락 파일·경로 탈출은 문제로 보고한다. 음성 자산의 접근 확인이 실제 모션 오디오 재생이나 SDK 호환성을 증명하지는 않는다. 이후 **참조 파일 접근 검사**를 누르면 모든 고유 참조 파일에 동일 출처 `HEAD` 요청을 보내 서버의 접근 가능성을 확인한다. 파일이 없으면 HTTP 오류, SPA의 HTML fallback, 비어 있는 파일을 문제로 표시한다. `HEAD` 미지원 서버도 실패로 보고된다. **이 검사는 실제 파일 내용·MOC3 무결성, SDK/모델 버전 호환성, 사용권 충족, 실제 캔버스 렌더링, 표정·모션·립싱크 구동을 검사하지 않는다.** 두 검사 모두 통과하더라도 앱 완성으로 표시하지 않는다.

공식 Cubism Web Samples의 model3 예시: https://github.com/Live2D/CubismWebSamples/blob/develop/Samples/Resources/Haru/Haru.model3.json
공식 Core 안내: https://docs.live2d.com/en/cubism-sdk-manual/cubism-sdk-for-web/

## 2026-11-02: 오디오/표정 브리지 (실제 렌더러는 미연결)

`apps/web/src/avatar-motion.ts`에 테스트 가능한 `AvatarMotionBridge`를 추가했다. 기존 `Player`의 정규화된 0~1 음성 레벨은 React에서 이 브리지로 전달된다. 현재 브리지에는 **렌더러가 부착되지 않았으므로 캐릭터 입모양이 움직이지 않는다.**

공식 SDK로 작성할 실제 `AvatarAdapter`는 `load(modelUrl)`, `setLipSync(level)`, `setExpression(name)`, `setMotion(group)`, `dispose()`를 구현해야 한다. `attach()`가 성공한 뒤에만 RMS 값을 전송하고, 중지·언로드 시 입 파라미터를 0으로 복구한다. 모션/표정은 검사한 모델의 실제 이름을 명시적으로 매핑해야 하며 임의의 `F01` 또는 `Idle`을 보편적인 이름으로 가정해서는 안 된다. 모델에 LipSync 그룹이 없으면 RMS 립싱크를 활성화하지 않는다. SDK 로딩이 취소되거나 뒤늦게 끝나도 상태가 되살아나지 않도록 단위 테스트한다.

React의 **모델 JSON 검사**는 이제 이 매핑에 필요한 표정 이름과 유효한 모션 그룹 이름도 표시한다. 이는 메타데이터 표시일 뿐 표정·모션 재생 또는 WebGL 렌더링 성공을 뜻하지 않는다.

공식 SDK 다운로드: https://www.live2d.com/en/sdk/download/web/ . 다운로드 시 공식 Proprietary/Open Software License Agreement를 직접 확인해야 한다. Cubism Core는 GitHub에 포함되지 않고 공식 SDK 다운로드 패키지에 동봉된다: https://docs.live2d.com/en/cubism-sdk-manual/cubism-core/ . SDK/모델 파일은 로컬 비공개 경로에 보관하고, 별도 허가 없이 GitHub에 푸시하지 않는다. 공식 SDK/Core/모델의 실제 버전·사용 조건을 확정한 후, 해당 버전의 샘플 API로 렌더러를 구현하고 Windows 실기기에서 검증한다.


## 2026-11-04: 모델별 의미 매핑 및 수동 동작 시험

참조 자산 HEAD 검사를 통과한 다음 React 아바타 패널에서 실제 `.model3.json`에 기록된 표정 이름과 비어 있지 않은 모션 그룹을 선택할 수 있다. 매핑의 기본값은 미연결이며, 사용자가 선택한 `neutral/happy/concerned/surprised/curious/thoughtful`, `idle/nod/greeting/tilt/point`만 `AvatarMotionBridge.attach()`로 전달된다. 기존 연결 중 매핑을 바꾸면 먼저 렌더러를 정리하므로 새 설정을 적용하려면 재연결해야 한다. SDK 어댑터가 부착된 뒤에만 수동 표정·모션 테스트 버튼이 나타난다.

이 기능은 애니메이션 이름을 정확하게 전달하기 위한 **UI/계약 검증 경로**이다. SDK, 캐릭터, 실제 WebGL/표정/모션 시각적 검증을 대체하지 않는다.

## 2026-11-03: 비공개 Cubism 어댑터 연결 진입점

`apps/web/src/licensed-avatar.ts`에서 별도 설치한 ES 모듈 `/avatar-local/runtime/adapter.js`의 `createAvatarAdapter(canvas)`를 **사용자 버튼 클릭 시에만** 가져오는 진입점을 제공한다. 디스크 경로는 `ASSISTANT_AVATAR_DIR` 아래 `runtime/adapter.js`이고 웹 `dist/`에는 넣지 않는다. 해당 경로는 `127.0.0.1` 로컬 Gateway에서만 제공한다. React의 **참조 파일 접근 검사**에서 모든 참조 자산이 접근 가능해야 **로컬 Cubism 어댑터 연결** 버튼이 활성화된다. 모델 JSON·HEAD 검사 자체는 이 모듈을 실행하지 않는다.

모듈은 공식 Cubism Web SDK/Core에 맞춰 사용자가 별도로 제작해야 한다. `createAvatarAdapter(canvas)`가 반환하는 객체에는 `load(modelUrl): Promise<void>`, `setExpression(name): void`, `setMotion(group): void`, `setLipSync(level): void`, `dispose(): void`가 필요하다. `setLipSync` 입력은 0~1이고 실제 파라미터 ID는 모델의 LipSync 그룹에 맞춰야 한다. 표정/모션도 실제 모델 export에 있는 이름에만 매핑한다. UI 언로드/모드 전환 시 브리지를 해제하여 `dispose()`를 호출한다.

**이 연결 지점은 SDK 자체나 범용 Cubism WebGL 렌더러가 아니다.** Core, Framework, 모델, 실제 어댑터 구현은 아직 미제공이다. 로컬 모듈은 브라우저에서 실행되는 신뢰 코드이므로 출처·라이선스를 검증해야 한다. 성공 메시지는 `load()` 완료만 의미하고 WebGL 실제 화면, 립싱크·모션 및 사용자 PC 성능은 수동 검증이 필요하다.

## 2026-11-05: SDK 로딩 취소·부분 초기화 정리

로컬 어댑터의 `load(modelUrl, signal?)` 두 번째 매개변수로 표준 `AbortSignal`을 전달한다. 패널 언로드·모드 전환·기존 모델 교체 시 브리지가 먼저 `abort()`를 호출하고 `dispose()`로 리소스를 정리한다. 이미 취소된 비동기 로드가 늦게 완료되거나 취소 오류를 던져도 현재 모델을 준비 완료로 표시하지 않는다. 지원되는 SDK 로더는 `signal.aborted`를 검사하고 파일 가져오기·텍스처/모델 초기화 과정에서도 가능한 한 조기에 중단해야 한다.

기존 1인자 `load(modelUrl)` 어댑터는 호출 호환성을 유지하지만, AbortSignal을 무시하면 비동기 리소스 생성까지 중단된다는 보장은 없다. 이 경우 로컬 런타임의 `dispose()`와 자체적인 생성 토큰 검사가 반드시 필요하다. 모듈이 잘못된 메서드 집합을 반환하더라도 `dispose`가 있으면 정리를 시도한다. **이는 모의 단위 테스트 대상이며 실제 Cubism Core의 취소·리소스 해제 성공으로 볼 수 없다.**

## 2026-11-06: 수동 입모양 확인과 모드 전환 분리

- 실제 어댑터가 준비되고 모델 JSON에 LipSync 파라미터 그룹이 있는 경우에만 **수동 입모양 테스트 강도**가 활성화된다. 0~1 수치는 `AvatarMotionBridge.onAudioLevel`을 통해 어댑터로 전달된다. 포인터·키 입력 종료, 포커스 이동, 명시적 닫기 및 UI 언로드에서 0으로 복귀하도록 요청한다.
- 모델에 LipSync 그룹이 없으면 테스트를 노출하지 않고 `setLipSync` 호출도 하지 않는다. 슬라이더 조작 자체는 실제 Cubism 화면/입모양 변화가 아닌 **전달 경로 테스트**이다.
- 비서↔소개팅 모드 전환 시 React 아바타 패널을 새로 마운트하므로 기존 SDK 어댑터와 모델 검사·매핑 상태는 폐기된다. 새로운 모드에서 재검사·재연결이 필요하다.
- 모델을 실제로 움직이려면 사용권이 확인된 공식 Cubism SDK/Core, 캐릭터와 이를 사용하는 사용자의 신뢰할 수 있는 로컬 `adapter.js`가 필요하다. 단위 테스트의 모의 SDK 호출이나 GitHub CI는 WebGL 렌더링·립싱크 실동작 및 사용자 Windows PC의 TTS 품질을 증명하지 않는다.

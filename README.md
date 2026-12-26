# My own AI assistant

Windows 로컬 PC에서 시작해 Mac mini로 이전할 수 있는 **개인 AI 비서 + 가상 소개팅 공통 엔진**입니다. 브라우저에서 여섯 인물의 사진 기반 전신 영상과 한국어 음성을 재생합니다. 같은 인물의 3D 모델과 기존 2D 캐릭터 세 명도 선택할 수 있습니다.

> 로컬과 클라우드 연결을 제공하는 React 화면에서 텍스트 대화, 버튼식 음성 입력·전사 검토, 음성 재생, 모드별 기억과 비서 메모를 사용할 수 있습니다. 내장 SVG/WebP 캐릭터가 기본 렌더러이며 공식 Live2D Cubism은 선택적 확장입니다. 기본 실행은 고정 응답 demo이며 실제 AI 대화에는 로컬 모델 설치 또는 클라우드 API 키·모델 설정이 필요합니다.

## 목표와 원칙

- 현재는 Windows 로컬 1인용으로 실행하고, Mac mini는 향후 서버 이전 대상입니다.
- 비서와 소개팅은 엔진 코드를 공유하지만 대화 기억과 도구 권한은 서버에서 분리합니다.
- Ollama로 로컬 대화를, whisper.cpp로 마이크 전사를, Supertonic 2 또는 MeloTTS로 한국어 답변 낭독을 연결할 수 있습니다.
- 기본 진단 모드의 고정 응답을 실제 AI 응답으로 표시하지 않습니다.
- 유료 API, API 키, 캐릭터 구매는 기본 진단 실행의 필수 조건이 아닙니다.
- 마이크는 사용자가 버튼으로 시작하며, 전사 결과를 확인한 뒤 직접 전송합니다.
- API 키, 대화 데이터, 모델 가중치와 개인 Cubism 자산은 각 실행 환경에 따로 둡니다. 저장소에는 이 프로젝트에서 만든 캐릭터 원화와 한국어 미리듣기 음원이 들어 있습니다.
- 공개 데모에는 로그인 없이 접근할 수 있습니다. 구매자별 월 이용권은 전용 키로 인증하며 대화 기록은 구매자·모드·캐릭터별로 저장합니다. 가격·결제사 연동은 미정입니다. [월 이용권 운영](docs/monthly-subscriptions.md)

## 캐릭터 영상 체험

첫 화면에서 전신 영상으로 보고 싶은 인물의 사진 카드를 고르세요. **인사말 듣기**, **자기소개 듣기**, **대화 샘플 듣기**는 로그인 없이 재생됩니다. 미리보기에서 인사하기·손인사·가리키기 같은 동작을 고르면 머리부터 신발까지 보이는 영상이 재생됩니다. 다른 카드를 누르면 이전 음성과 동작이 함께 멈춥니다. **미리보기 형식 → 3D 모델**에서는 같은 인물을 드래그해 돌려볼 수 있습니다.

하나의 실사 영상은 하이틴 아이돌 화보 느낌으로 연분홍 블라우스에 펄 장식 아이보리 재킷, 라즈베리색 플리츠 치마와 메리제인을 맞췄습니다. 서린은 30대 한국 아나운서 스타일로 블루 테일러드 재킷과 아이보리 블라우스, 네이비 미디스커트와 작은 진주 귀걸이를 착용합니다. 두 인물의 카드와 전신 사진, 여섯 인물의 숙이기와 손동작을 이전 영상의 같은 시점과 비교할 수 있습니다. [하나·서린 의상 비교](docs/design/natural-wardrobe.webp) · [여섯 인물의 30fps·60fps 동일 시점 영상](docs/design/cast-60fps-comparison.mp4)

같은 인물의 손인사나 목례를 중간에 바꾸면 현재 자세와 이어지는 복귀 구간을 찾아 원래 속도로 재생합니다. 다음 영상이 준비되는 동안에는 마지막 자세가 보입니다. **재생 중지**와 다른 인물 선택은 이 복귀 구간도 취소합니다. [실사 프로필 카드](docs/design/cast-60fps-cards.webp) · [여섯 인물의 같은 시점 실사 비교와 재생 검증](docs/design/motion-repair-photo.md) · [인물별 생성 사진·제작 코드·재현 절차](https://github.com/yuilyoung/My_own_AI_assistant/tree/6bfbc2e617eedaaf0573cd8ca35b0d5fd4577133)

2D 인사에서는 눈과 고개가 먼저 내려가고, 흉곽과 골반이 뒤따릅니다. 로컬 Windows의 nizima LIVE에서 녹화한 머리·몸통 곡선도 하나·이솔·서린에게 각각 적용할 수 있습니다. [세 배우의 인사 전후 비교 영상](docs/design/motion-repair-2d.mp4) · [목·어깨·손목의 실측과 확대 화면](docs/design/motion-repair-2d.md) · [첨부 영상의 동작 분석](docs/design/motion-repair-references.md) · [두 Kling 참고 영상과 최신 동작 비교](docs/design/reference-performance-timing.md) · [nizima LIVE 녹화·적용 절차](docs/live2d-asset-handoff.md)

하나·도윤은 일반 대화에, 이솔·서린·지후·현우는 일반 대화와 가상 소개팅에 참여합니다. 서버에 연결하고 **캐릭터 표현**에서 인물을 고르세요. 정해진 한국어 샘플은 음성과 입 모양이 담긴 60fps 전신 영상으로 재생됩니다. 새 대사를 말할 때는 같은 인물의 대기·끄덕이기·갸웃하기 영상 위에서 실제 답변 음량과 음색에 따라 입 모양이 바뀝니다. [가상 소개팅과 Nano Banana·Veo·Kling 조사](docs/design/companion-60fps-research.md) · [54편의 프레임·한국어 발화·브라우저 실측](docs/design/cast-60fps-audit.md)

## 로컬 MVP 인수 기준

하나·서린·이솔의 기존 원화를 유지하고 눈 깜빡임·호흡·고개 움직임·표정 전환·한국어 음성 RMS 립싱크를 실제 화면에서 확인합니다. 실제 LLM/STT/TTS와 물리 마이크·스피커, 모드별 기억·권한 분리, Windows 30분 대화 및 종료·재시작·리소스 정리, formatter/lint/빌드/단위·E2E/산출물 CI가 필수입니다. 모의 테스트와 준비 상태 PASS는 실기기 인수 결과가 아닙니다. Cubism SDK/Core나 외부 모델 미설치는 MVP 차단 요인이 아닙니다.

브라우저 smoke에서 세 2D 캐릭터의 실제 SVG 눈 레이어 닫힘·다시 열림을 확인하고, Windows 네이티브 펫 smoke에서 실제 종료 버튼과 이동·드래그·입력 마스크 타이머 정지 및 지연 명령의 재시작 차단을 검사합니다. 이 자동 검사는 실기기 30분 대화나 물리 음성 장치 인수를 대신하지 않습니다.

## 문서

- [상세 기술 설계](docs/design/technical-design.md)
- [오픈소스와 라이선스 검토](docs/design/sources-and-licenses.md)
- [구현 백로그](docs/design/implementation-backlog.md)
- [현재 구현·검증 상태](docs/implementation-status.md)
- [음성 입력 계약과 수동 검증](docs/voice-input.md)
- [Windows 실기기 30분 인수 절차 및 리소스 관측](docs/windows-physical-acceptance.md)

설계서는 전체 목표를 설명합니다. 실제 구현 여부와 검증 범위는 구현 상태 문서를 기준으로 확인하세요.

## 시스템 구조

```text
브라우저: 대화 UI / 마이크 / 음성 재생 / 내장 SVG·WebP (Cubism 선택)
                    |
        인증된 로컬 HTTP Gateway
                    |
  모드 정책 / 대화 취소 / 기억 / 제한된 비서 도구
          |          |          |          |
        SQLite     Ollama   whisper.cpp   Supertonic 2 / MeloTTS
```

React/Vite 화면과 개발용 진단 화면을 제공합니다. 두 화면은 동일한 인증 API와 음성 모듈을 사용하며 HTTP 폴링으로 상태를 확인합니다. Gateway는 React 운영 빌드가 있으면 이를 제공하고, 없으면 진단 화면을 제공합니다.

## 로컬·클라우드 전환

데모, 같은 서버의 Ollama, 설정한 클라우드 API를 웹 화면의 **LLM 서비스**에서 전환할 수 있습니다. 전환 시 새 대화를 시작하고 서비스별 기억·메모를 분리합니다. 클라우드 키와 모델은 서버에 설정하며, 키가 없으면 해당 옵션을 사용할 수 없습니다. Render의 로컬 옵션은 사용자 PC의 Ollama를 자동 연결하지 않습니다.

**개인 비서 → 아바타 종류**에서 한국 교복을 입은 고등학생 하나, 흰 셔츠와 차콜 스커트 정장을 입은 직장인 서린, 대학생 이솔을 선택할 수 있습니다. **가상 소개팅**에는 성인 캐릭터인 서린과 이솔이 등장합니다. **표정·동작 미리보기**에서 **인사말 듣기**와 **내레이션 미리듣기**를 누르면 캐릭터마다 다른 목소리로 인사하고 자신을 소개합니다. 여섯 샘플은 웹 앱에 포함되어 음성 워커를 설치하기 전에도 들을 수 있습니다. 대화 답변을 생성하거나 읽는 동안에는 아바타 선택이 잠기고, 답변이 끝나거나 중지되면 다시 선택할 수 있습니다. [캐릭터별 원화·동작 영상](docs/design/motion-characters.md) · [세 캐릭터의 자세 비교](docs/design/portrait-proportions.webp) · [서비스 설정 안내](docs/local-cloud-services.md)

## Windows에서 실행

### 바로 설치하고 실행하기

Windows에 Git 또는 Python이 없다면 PowerShell에서 필요한 항목을 설치한 뒤 새 PowerShell을 여세요.

```powershell
winget install --exact --id Git.Git
winget install --exact --id Python.Python.3.12
```

GitHub에서 기본 브랜치인 `main`을 받은 뒤 `Start.cmd`를 실행합니다. 파일 탐색기에서는 받은 폴더의 **Start.cmd**를 더블 클릭할 수 있습니다.

```powershell
git clone --branch main --single-branch https://github.com/yuilyoung/My_own_AI_assistant.git
cd My_own_AI_assistant
.\Start.cmd
```

설치기는 Python 3.11 이상으로 Gateway를 준비하고 저장소에 포함된 웹 빌드를 실행합니다. Python을 찾지 못하고 WinGet을 사용할 수 있으면 Python 3.12 설치 여부를 묻습니다. Windows용 공식 Claude Code 2.1.248 이상이 필요합니다. 프로그램이 없다면 다음 명령으로 설치한 뒤 새 PowerShell에서 `Start.cmd`를 실행하세요. [공식 Claude Code 설치](https://github.com/anthropics/claude-code#get-started)

```powershell
winget install --exact --id Anthropic.ClaudeCode
```

첫 실행의 기본 서비스는 **Claude 구독**입니다. 로그인 안내가 나오면 Anthropic 브라우저 페이지에서 자신의 구독 계정으로 로그인하세요. 앱은 내 PC의 공식 Claude Code에 답변을 요청하며, Claude Code가 해당 계정의 구독 한도를 사용합니다. Claude는 대화 요청에 포함된 메시지와 관련 기억을 처리합니다. [Claude 구독 사용 안내](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan) · [Anthropic 인증 조건](https://code.claude.com/docs/en/legal-and-compliance#authentication-and-credential-use)

첫 화면에서 토큰 없이 캐릭터 카드를 선택하세요. **인사말 듣기**와 **인사하기**를 누르면 캐릭터가 허리를 숙여 인사합니다. 손을 흔드는 모습은 **손인사**에서 볼 수 있습니다. [2D·3D 인사 전후 영상](docs/design/standing-greeting-comparison.mp4)

실제 대화를 시작하려면 콘솔에 표시된 로컬 연결 주소를 열거나 **이 앱의 연결 토큰**을 입력합니다. 토큰은 서버의 대화 기록, 저장한 기억과 AI 요청을 보호합니다. 데모에서 선택한 캐릭터가 첫 대화에 적용됩니다. 답변 낭독은 Supertonic 2 워커를 연결해 켤 수 있습니다. [캐릭터별 답변 낭독 설정](workers/tts-supertonic/README.md)

Claude 로그인 없이 설치와 화면만 확인하려면 `.\Start.cmd -Provider demo`로 실행합니다. 데모의 대화에는 고정 응답이 표시됩니다.

이미 `main` 또는 `codex/windows-claude-app`을 받았다면 그 폴더에서 `git pull --ff-only`로 갱신하고 `Start.cmd`를 다시 실행합니다.

### 바탕화면 펫으로 대화하기

Windows에서 **Pet.cmd**를 더블 클릭하면 선택한 캐릭터가 바탕화면 위에 나타납니다. 펫은 Windows x64용 Python을 사용하며 첫 실행에는 Qt와 내장 브라우저를 합해 약 260MB를 내려받습니다. 기본 연결은 로컬 Claude Code의 구독 계정을 사용합니다. Claude 로그인 전에 움직임과 고정 데모 응답을 확인하려면 다음과 같이 실행하세요.

```powershell
.\Pet.cmd -Provider demo
```

캐릭터를 끌거나 **Alt + 방향키**로 위치를 옮길 수 있습니다. **산책**을 켜면 펫이 화면 안에서 스스로 이동하고, **대화**를 열면 멈춥니다. **인사**는 내장 음원으로 동작합니다. 텍스트 대화는 바로 사용할 수 있습니다. 자유 대화의 음성 입력과 답변 낭독은 whisper.cpp와 Supertonic 워커를 설정한 후 `.\Pet.cmd -Microphone -Voice`로 켤 수 있습니다. **×**로 펫과 해당 창의 로컬 서버를 종료합니다. [음성 입력 설정](docs/voice-input.md) · [답변 낭독 설정](workers/tts-supertonic/README.md)

### 개발용 수동 설치

구현 커밋이 포함된 브랜치에서 Python 3.11 이상을 사용합니다. 최초 패키지 설치에는 인터넷 연결이 필요합니다.

```powershell
cd My_own_AI_assistant
.\scripts\setup.ps1
```

React 화면을 사용하려면 Node.js 22.22.2 이상인 22 LTS 또는 24.15.0 이상인 24 LTS에서 한 번 빌드한 뒤 Gateway를 시작합니다. 진단 화면만 사용하려면 빌드 없이 `scripts\start.ps1`을 실행할 수 있습니다.

```powershell
cd apps/web
npm ci
npm run build
cd ../..
.\scripts\start.ps1
```

웹 화면을 변경할 때는 운영 빌드 후 저장소 루트에서 `python scripts/package_windows_web.py`로 Windows 동봉 빌드를 갱신합니다.

콘솔에 표시되는 `http://127.0.0.1:8765/#token=...` 주소를 열고 **연결**을 누릅니다. React는 주소의 토큰을 즉시 지우고 메모리에만 보관합니다. `ASSISTANT_WEB_DIR=apps/diagnostics`를 지정하면 진단 화면을 선택할 수 있습니다. 토큰을 공유하지 마세요. 기본 모드는 **고정 응답 `demo` / TTS 없음 / STT 없음**입니다.

### Windows 로컬 준비 상태 점검 (비침습적 검사)

Gateway를 시작하기 전 현재 PC의 준비 상태를 확인할 수 있습니다. 빌드 파일, 클라우드 API 키와 모델 ID 설정 여부, Ollama 로컬 모델 등록 여부, whisper.cpp 실행 파일·다국어 모델 경로, 선택한 TTS 워커의 인증 라우트를 확인합니다. **모델 추론·합성·마이크 녹음·SDK 로딩을 실행하지 않으며 네트워크는 구성된 loopback 주소로만 연결합니다.**

```powershell
.\scripts\check-readiness.ps1
.\scripts\check-readiness.ps1 -Provider cloud
.\scripts\check-readiness.ps1 -Provider ollama -Voice -Microphone
.\scripts\check-readiness.ps1 -Provider ollama -Voice -Microphone -Json
```

`PASS`는 해당 파일·API 사전 조건만 확인했다는 뜻입니다. `FAIL`은 빌드·설정·인증 등을 수정해야 함을 뜻하고, `SKIP`은 미설치 또는 수동 검증이 필요한 영역입니다. React 빌드가 없으면 FAIL로 표시하고, 내장 캐릭터 실제 화면·실제 한국어 추론·마이크/스피커·장시간 안정성은 **항상 수동 검증 대상으로 남깁니다.** 준비 상태 명령의 종료 코드는 FAIL이 하나라도 있으면 1입니다. 개인 토큰과 프롬프트는 출력하지 않습니다.

### 선택적 Live2D 로컬 모델 사전 검사 (실제 렌더링 아님)

2026-11-21: 사전 검사는 이제 모션 항목의 선택적 `Sound` 파일도 안전한 모델 내부 상대 경로로 해석하여 참조 파일 `HEAD` 검사에 포함합니다. 음성 파일이 누락되면 SDK 연결 전 문제를 표시합니다. 이는 모션 오디오 **재생 기능을 추가한 것이 아니며**, SDK/Core 렌더링·모델 라이선스 및 실제 장치 검증을 대신하지 않습니다.



공식 SDK와 캐릭터별 사용권을 직접 확인한 모델 export 전체 폴더는 **웹 빌드 외부의 비공개 폴더**에 두고, 로컬 Gateway의 환경 변수 `ASSISTANT_AVATAR_DIR`에 그 폴더 경로를 설정합니다. `apps/web/public/avatar-local/`에 넣으면 Vite가 웹 배포 산출물(`dist/`)로 파일을 복사할 수 있으므로 권장하지 않습니다. SDK 자산 추가만으로 React를 다시 빌드할 필요는 없습니다. React 아바타 패널의 **모델 JSON 검사**에 `/avatar-local/Haru/Haru.model3.json`을 입력하면 모델 참조 경로와 LipSync 파라미터 목록을 검사합니다. 이 기능은 실제 Cubism Core/Framework를 실행하거나 모델을 그리지 않습니다. 추가로 **참조 파일 접근 검사**를 누르면 `.model3.json`에 명시된 고유 자산에 동일 출처 `HEAD` 요청(최대 4개 병렬)을 보내 HTTP 실패·빈 파일·HTML fallback을 보고합니다. 이는 현재 서버에서의 접근 가능성만 확인하며 파일 무결성, SDK 호환성, 이용 조건 또는 실제 렌더링을 증명하지 않습니다. [자산 전달·검증 안내](docs/live2d-asset-handoff.md)를 참고하세요.

> 2026-11-23: 공개 HTTPS Gateway는 인증되지 않은 `/avatar-local/` 정적 파일 요청을 **404로 차단**하고, `ASSISTANT_PUBLIC_ORIGIN`과 `ASSISTANT_AVATAR_DIR`의 동시 설정을 거부합니다. 클라우드 **LLM API를 로컬 PC에서 사용하는 것**과 `Render` 등의 **공개 Gateway 배포**는 다릅니다. 공개 배포에서는 SVG에서 WebP 원화 레이어를 합성하는 내장 캐릭터를 사용합니다. 사용권이 있는 Cubism 자산이라도 별도 인증·배포 설계 전에는 공개하지 마세요. 이미 빌드 산출물에 복사한 자산은 제거 후 재배포해야 합니다.
>
> Live2D 진행 상황: React 음성 RMS → SDK 어댑터 브리지와 모델별 표정·모션 이름 확인은 구현했으나, 공식 Cubism Core/렌더러와 캐릭터는 미연결입니다. 실제 렌더링·립싱크는 미완료입니다.
>
> 2026-11-20: 로컬 Cubism 어댑터 **재연결** 시 동일 WebGL canvas에 새 런타임을 만들기 전에 이전 렌더러를 해제합니다. 새 어댑터 팩토리가 실패해도 기존 SDK로 음성 RMS가 계속 전달되지 않도록 했습니다. 모의 SDK 재연결/실패 React 회귀 테스트 2개로 검증했으며, 공식 Cubism Core·모델의 실제 화면 및 사용자 Windows PC 검증 결과는 아닙니다. ([PR #24](https://github.com/yuilyoung/My_own_AI_assistant/pull/24))
>
> 2026-11-16: Gateway의 구조화 응답 `emotion`/`gesture`를 React 대화 세그먼트에서 받아, 허용된 의미값과 모델별 명시적 매핑이 있을 때만 로컬 Live2D 어댑터에 자동 전달합니다. 텍스트 응답을 표시한 다음 음성 재생 직전에 표정·모션을 요청하며, 오래된 턴이나 비정상 값은 무시하고 외부 SDK 오류가 음성 재생을 방해하지 않도록 분리했습니다. **자동 검증은 모의 SDK 호출**이며 실제 Cubism SDK, 모델 화면·립싱크 및 사용자 Windows PC는 미검증입니다.
>
> 2026-11-15: 사용자 설치 Cubism SDK 어댑터가 종료 시 입모양 초기화 또는 `dispose()`에서 예외를 던져도 연결을 먼저 해제하고 가능한 정리를 시도합니다. 모델 매핑 오류와 SDK 로딩 오류가 GPU 정리 오류에 가려지지 않도록 했습니다. 모의 SDK 예외 경로 테스트이며, 실제 Cubism 렌더링·GPU 자원 해제·Windows 장치 검증은 아닙니다.
>
> 2026-11-13: 마이크 AudioWorklet에서 빈 샘플 또는 NaN/Infinity가 포함된 PCM을 전달하면 WAV 변환을 기다리지 않고 즉시 녹음을 취소하고 오류를 표시합니다. 모의 AudioWorklet 데이터로 테스트하며 Windows 실물 마이크 동작은 미검증입니다.
>
> 2026-11-12: 이전 음성 재생에서 예약된 animation frame 콜백이 새 재생 시작 후 뒤늦게 실행되더라도 현재 오디오를 중지하지 않도록 보호합니다. 합성 AudioContext/RAF 테스트이며 사용자 Windows 스피커 검증은 아닙니다.
>
> 2026-11-11: 오디오 워크릿 처리기 오류(`processorerror`) 또는 손상·30초 한도 초과 PCM 샘플을 받으면 녹음을 정리하고 음성 입력 UI를 대기로 복구하며 오류를 표시합니다. 모의 이벤트·샘플 테스트로 검증하고, 실제 Windows 마이크·브라우저 장애 재현은 수동 검증이 필요합니다.
>
> 2026-11-10: 녹음 중 마이크 장치 연결이 끊기거나 권한이 철회되어 오디오 트랙의 `ended` 이벤트가 발생하면 녹음을 중단하고 입력 상태를 대기로 복귀시키며 오류를 표시하도록 보완했습니다. 연결 해제 후 도착하는 오래된 이벤트는 무시합니다. 자동 검증은 모의 트랙 이벤트 기준이며 Windows 실물 마이크의 연결 해제 재현 결과는 아닙니다.
>
> 2026-11-09: `AudioBufferSourceNode.start()` 또는 첫 오디오 분석 콜백이 실패해도 연결된 노드와 립싱크 레벨을 정리하고 오류를 사용자에게 전달하도록 보완했습니다. 모의 재생 실패 후 재시도 회귀 테스트를 추가했으며, 실제 Windows 오디오 장치에서 재현·검증한 결과는 아닙니다.
>
> 2026-11-07: 음성 재생을 중지하거나 모드를 전환할 때 `AudioContext.resume()`가 늦게 완료되어도 이전 음성을 디코딩하지 않도록 보호하고, 정상 재생 종료 후 AudioBufferSourceNode 연결을 해제하도록 보완했습니다. 이는 재생 수명주기와 모의 테스트 개선이며 실제 Windows 오디오 장치나 Cubism 화면의 검증 결과는 아닙니다.

### 모델별 표정·모션 매핑 및 수동 동작 시험

모델 참조 파일 접근 검사가 통과하면, 아바타 패널에서 모델 export에 실제로 존재하는 표정과 모션 그룹 이름을 **차분함·기쁨·걱정·놀람·호기심·사색** 및 **대기·끄덕임·인사·고개 기울임·가리키기**에 직접 대응시킬 수 있습니다. 기본값은 모두 **연결 안 함**이며 모델마다 서로 다른 이름을 임의로 추측하지 않습니다. 선택한 매핑은 로컬 어댑터가 연결될 때 검증되어 전달됩니다. 연결 후 나타나는 **표정 테스트/모션 테스트** 버튼으로 SDK 호출 경로를 직접 시험할 수 있습니다. 다른 매핑을 선택하면 기존 렌더러를 해제하고 다시 연결하도록 하며, 이전 모델의 설정은 유지되지 않습니다.

모의 어댑터를 통한 호출 테스트는 **실제 WebGL 표시나 물리 모션의 시각적 성공을 증명하지 않습니다.** 실제 모델·SDK는 별도 설치해야 하고 검증 결과도 수동으로 확인해야 합니다.

### 로컬 Cubism 어댑터 연결 (실제 SDK 별도 필요)

참조 자산 HEAD 검사가 모두 통과한 경우에만 **로컬 Cubism 어댑터 연결** 버튼이 활성화됩니다. 해당 버튼은 저장소에 포함되지 않은 사용자 설치 모듈 `/avatar-local/runtime/adapter.js`를 명시적으로 불러와 `createAvatarAdapter(canvas)`로 어댑터를 만들고 오디오 RMS 브리지에 부착합니다. 모듈의 `load(modelUrl)`, `setExpression(name)`, `setMotion(group)`, `setLipSync(level)`, `dispose()`가 필요합니다. 설치 모듈을 제공하지 않으면 명확한 오류를 표시하며 가짜 렌더러로 대체하지 않습니다. 자산 경로는 `ASSISTANT_AVATAR_DIR` 폴더 아래 `runtime/`에 둡니다. 저장소 `public/`이나 빌드 `dist/`에 파일을 복사할 필요가 없으며, 배포 산출물에 포함해서는 안 됩니다.

실제 로컬 어댑터가 연결되고 해당 모델에 LipSync 파라미터가 있을 때만 **수동 입모양 테스트 강도** 슬라이더가 나타납니다. 강도를 조절하면 0~1 수치가 어댑터에 전달되며, 포인터·키 조작 종료, 포커스 이동, **입모양 닫기**, 패널 해제 시 0으로 되돌립니다. 입모양이 실제 움직였는지는 직접 화면에서 확인해야 하며 음성 재생 중에는 수동 시험하지 않습니다. **비서/소개팅 모드 전환 시 아바타 패널을 새로 만들고 기존 렌더러를 해제**하므로 새 모드에서는 모델 검사 및 연결을 다시 수행해야 합니다.

SDK 연결 종료·모델 전환 시 로딩 중인 어댑터에 `AbortSignal`을 전달하고 정리를 요청합니다. 외부 어댑터가 이를 무시할 수 있으므로 실제 WebGL 리소스 해제는 수동 검증이 필요합니다.

**현재 저장소에는 이 인터페이스를 구현한 공식 SDK 렌더러가 없습니다.** 어댑터 초기화 성공은 WebGL 표시/동작 성공과 다릅니다. 신뢰하는 로컬 자산만 설치하고 Core·Framework·캐릭터 모델의 이용 조건을 직접 확인하세요. [자세한 연결 계약](docs/live2d-asset-handoff.md)을 참고하세요.

### WebGL 컨텍스트 손실 감지

2026-11-25: WebGL 손실 또는 패널 해제 시 진행 중인 모델 JSON 요청도 취소하며, 늦게 도착한 결과가 새 자산 검사 상태를 덮어쓰지 않도록 보호합니다. 실제 SDK/GPU 검증은 별도입니다.

2026-11-24: WebGL 손실 이후 복구된 새 연결을 이전의 취소된 모델 로딩 완료가 해제하지 않도록 보호합니다. 모의 SDK 지연 로드 회귀 테스트를 추가했습니다. 실제 GPU 복구 검증은 별도입니다.

로컬 Cubism 어댑터가 연결된 상태에서 브라우저가 `webglcontextlost`를 발생시키면 React는 해당 어댑터를 즉시 해제하고 음성 립싱크 전달을 중단합니다. SDK 로딩 중이었다면 늦은 팩토리 응답도 폐기합니다. 컨텍스트가 복구되기 전에는 다시 연결할 수 없으며, `webglcontextrestored` 이후 **로컬 Cubism 어댑터 연결** 버튼을 다시 눌러야 합니다. 복구를 캐릭터 렌더링 성공으로 간주하지 않습니다.

이 보호 기능은 모의 어댑터와 브라우저 이벤트 기반 자동 테스트 대상입니다. 실제 GPU 드라이버 손실·공식 SDK 리소스 재생성·실물 모델 렌더링은 별도로 수동 검증해야 합니다.

사용자 설치 어댑터가 음성 RMS 립싱크 업데이트나 수동 표정·모션 명령에서 예외를 발생시키면, 브리지는 해당 렌더러 연결을 끊고 리소스 정리를 시도합니다. 음성 애니메이션 프레임에서 발생한 SDK 예외는 음성 재생으로 전파되지 않으며, React 패널은 이전의 연결 완료 상태 대신 로컬 SDK 오류와 재연결 안내를 표시합니다. GPU 리소스 정리가 실패해도 후속 음성 이벤트는 실패한 SDK로 전달하지 않습니다. **이는 모의 SDK 예외 처리 검증이며, 실제 Cubism 모델 렌더링 또는 스피커 동작의 증거가 아닙니다.**

### 로컬 대화 모델

Ollama와 모델을 별도 설치하고 Ollama 서버에 `OLLAMA_NO_CLOUD=1`을 적용한 뒤 시작합니다. Gateway 설정만 바꿔도 이미 실행 중인 Ollama가 바뀌는 것은 아닙니다.

```powershell
ollama pull qwen3:4b
.\scripts\start.ps1 -Provider ollama
```

### 버튼식 한국어 음성 입력

공식 whisper.cpp 실행 파일과 다국어 모델을 별도 설치합니다. Gateway에서 whisper.cpp v1.8.2와 다국어 small 모델로 한국어 샘플 세 편을 전사했습니다. 브라우저의 가상 마이크로 재생한 이솔의 음성도 녹음부터 전사까지 시험했고, 띄어쓰기와 문장부호를 제외한 한글 음절이 대본과 일치했습니다. 물리 마이크와 생활 소음이 있는 방에서의 정확도·지연은 별도 측정이 필요합니다.

```powershell
$env:WHISPER_CLI = 'C:\tools\whisper.cpp\build\bin\Release\whisper-cli.exe'
$env:WHISPER_MODEL = 'C:\tools\whisper.cpp\models\ggml-small.bin'
.\scripts\start.ps1 -Provider ollama -Microphone
```

마이크로 입력 → 녹음 완료 → 전사 결과 확인·수정 → 전송 순서입니다. 자동 전송과 상시 청취는 하지 않습니다.

### 한국어 TTS

Supertonic 2 워커를 설치하면 하나(F2), 서린(F1), 이솔(F4)이 한국어 답변을 읽습니다. 캐릭터마다 음높이와 말의 속도를 조율하고, 질문은 조금 여유 있게 읽습니다. 짧은 쉼과 문장 억양도 살립니다. Windows x64와 Linux에서 운영 웹 앱을 빌드하고 워커를 연결하는 절차는 설치 안내에 있습니다. 먼저 데모의 고정 답변으로 세 목소리를 확인한 뒤 Ollama를 연결해 대화할 수 있습니다. [Supertonic 2 설치 및 확인](workers/tts-supertonic/README.md)

MeloTTS의 단일 한국어 음성을 사용하려면 별도 환경에서 `workers/tts-melo/server.py`를 실행합니다. 워커와 Gateway에 동일한 32자 이상 `MELO_TOKEN`을 지정하고 `.\scripts\start.ps1 -Provider ollama -TtsProvider melo`로 연결하세요.

## 테스트

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
node --test apps/diagnostics/tests/*.test.mjs
```

공급자 테스트는 모의 HTTP/프로세스를 사용합니다. 테스트 통과를 실제 모델 품질, 마이크 동작, Windows/macOS 실기기 실행의 증거로 해석하지 마세요.

## CI와 산출물

[검증된 빌드와 승인 절차](docs/verified-delivery.md)에 따라 PR과 main에서 8개 필수 작업을 실행한 뒤 같은 이미지로 격리 QA를 합니다. 작업별 산출물 이름 끝에는 실행 차수가 붙습니다. PR은 검토용이며 main도 자동 배포되지 않도록 새 배포 작업을 비활성화했습니다. 기존 Render의 별도 자동 배포는 이 파일로 중지할 수 없어 운영 전환 전에 담당자가 차단해야 합니다.

- Python: Ruff formatter/lint, Windows·Linux × Python 3.11·3.13 테스트, 필수 소프트웨어 시험 8개 자동 채점(`python scripts/check_acceptance.py`), Gateway wheel 빌드. CI의 각 OS/Python 조합은 테스트가 실패해도 점수·필수 사례 이름·결과를 `acceptance-<OS>-py<version>` JSON artifact로 보존합니다(보고서 생성 전에 중단되면 파일 없음으로 표시). 이 점수는 하드웨어 인수 결과가 아닙니다.
- Web: `npm ci`, Prettier, ESLint, TypeScript, Vitest/React 통합 테스트, Vite 운영 빌드.
- 운영 브라우저: Chromium의 합성 마이크 → AudioWorklet → WAV 업로드 → 합성 STT → 사용자 검토·전송 → 합성 TTS/RMS 재생, 모드 전환과 기억 격리.
- Windows 운영 smoke: GitHub Actions의 Windows 실행기에서 Gateway를 별도 프로세스로 시작해 빌드된 React·AudioWorklet MIME·로컬 API 인증·demo 응답·모드별 기억 격리를 검사합니다. **사용자 PC에서 실제 모델을 검증한 것은 아닙니다.**
- 내장 SVG 아바타 브라우저 E2E (2026-11-19, [PR #23](https://github.com/yuilyoung/My_own_AI_assistant/pull/23)): Linux/Windows Chromium의 합성 음성 재생 중 실제 React SVG의 기쁨·인사 신호와 입모양 크기 변화, 재생 종료 후 입 닫힘을 DOM에서 검사합니다. 이는 내장 SVG 출력 검증이며 **공식 Live2D Cubism Core·모델 WebGL 렌더링, 실제 음성 장치 또는 Windows 사용자 PC 동작 검증은 아닙니다.**
- Windows Chromium 합성 음성 E2E: Windows GitHub Actions 실행기에서도 `scripts/react_smoke.py`로 React의 합성 마이크 입력 → AudioWorklet → WAV 전사 → 사용자 검토·전송 → 합성 TTS/RMS 재생을 시험합니다. 충돌을 줄이기 위해 일회성 loopback 포트를 사용하며, 검증에 성공하면 `windows-synthetic-voice-report` JSON 산출물을 게시합니다. **실제 마이크·스피커나 Ollama/whisper.cpp/MeloTTS의 성능 검증이 아니며, Windows 실기기 검증도 아닙니다.**
- Actions의 `web-dist`에는 대화 UI와 기본 캐릭터 그림이 포함됩니다. `gateway-wheel`은 서버 패키지입니다. 개인 Cubism 모델·음성/언어 모델 가중치·로컬 데이터는 별도로 관리합니다.

브라우저 검증은 실제 whisper/Ollama/MeloTTS 모델의 인식률·자연스러움·지연을 측정하지 않습니다. 현재 검증 결과와 실행 링크는 [구현 상태](docs/implementation-status.md)에 기록합니다.

## 보안과 배포 범위

Gateway는 기본적으로 `127.0.0.1`에 바인딩하며 인증과 Host/Origin 검사를 적용합니다. 클라우드 배포는 명시적 HTTPS 공개 주소와 인증 토큰을 설정해야 합니다. 공개 바인딩 상태에서 `localhost` 또는 `127.0.0.1` Host 헤더는 실제 TCP 연결 상대도 loopback인 경우에만 허용합니다. 이는 위조된 Host를 통한 로컬 접근 오인을 방지하지만 HTTPS를 제공하지는 않습니다. 배포 시 TLS 프록시를 사용하고 애플리케이션 포트를 외부에 직접 개방하지 마세요. SQLite는 암호화 저장소가 아닙니다. 소개팅 모드에는 비서 도구를 제공하지 않습니다. 전사 임시 파일 삭제는 보안 삭제가 아니며 강제 종료 후 잔여 파일이 남을 수 있습니다. 외부 접속은 HTTPS 프록시와 공개 주소 설정을 사용하며, API 인증은 로컬·클라우드 모두 유지합니다.

Live2D SDK, 캐릭터, 모델 가중치에는 각각의 사용·배포 조건이 있습니다. 코드 공개가 해당 자산의 재배포 허가를 의미하지 않습니다. 라이선스 문서에서 확정된 사실과 공개 배포 전 확인 사항을 구분합니다.

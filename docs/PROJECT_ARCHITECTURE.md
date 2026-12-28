# My own AI assistant 구조 지도

[프로젝트 지도](PROJECT_MAP.md) · [진행판](PROJECT_PROGRESS.md) · [구조 지도](PROJECT_ARCHITECTURE.md) · [기능 지도](PROJECT_FEATURE_MAP.md)

기준: [main `5be66f6`](https://github.com/yuilyoung/My_own_AI_assistant/commit/5be66f633b583b7c31b6c0cf8c73b002e7b371d3). 기준 main의 실행 경로와 로컬 통합판의 추가 경로를 표시한다. [상세 기술 설계](design/technical-design.md)는 후속 목표도 포함한다.

## 시스템과 모듈

```mermaid
flowchart LR
  UI["React 대화·Windows 펫"] --> CONV["Conversation: 모드·녹음·턴"]
  CONV --> HTTP["GatewayClient: 인증 HTTP·조회"]
  HTTP --> API["FastAPI: 세션·전사·턴·오디오"]
  API --> STT["Transcriptions: whisper.cpp"]
  API --> ENG["Engine: 응답·취소·오디오"]
  ENG --> Provider["LLM·TTS 공급자"]
  API --> Store["Store: SQLite 대화·기억·메모"]
  ENG --> Store
  ENG --> Policy["모드 정책: Persona·표현 안내"]
  Store --> Scope["저장 접근 범위·비서 도구 검사"]
  Diagnostic["진단 화면: 수동 음성 입력과 선택형 VAD"] --> HTTP
  Launcher["공개 정적 시작 페이지"] --> UI
  CONV --> PLAY["Player: 오디오 재생·레벨"]
  PLAY --> AV["아바타 입모양·표정"]
  Studio["캐릭터 체험 DemoStudio"] --> Cast["CastVideoStage: 전신 영상·동작 전환"]
```

| 경계 | 코드와 책임 |
| --- | --- |
| UI | [App](../apps/web/src/App.tsx), [DesktopPet](../apps/web/src/DesktopPet.tsx), [DemoStudio](../apps/web/src/DemoStudio.tsx). |
| 통신·상태 | [Conversation](../apps/web/src/conversation.ts), [GatewayClient](../apps/web/src/gateway.ts), [API](../services/gateway/api.py), [계약](../services/gateway/contracts.py). |
| 로직 | [Engine/Turn](../services/gateway/engine.py), [Transcriptions](../services/gateway/transcription.py), [정책](../services/gateway/policy.py), [공급자 어댑터](../services/gateway/providers.py). |
| 데이터와 재생 | [Store](../services/gateway/store.py), [Mic](../apps/diagnostics/recorder.mjs), [Player](../apps/diagnostics/player.mjs), [MotionAvatar](../apps/web/src/MotionAvatar.tsx), [CastVideoStage](../apps/web/src/CastVideoStage.tsx), [인물별 영상·동작 자산](../apps/web/src/cast-video.ts). |

**읽는 법:** 화살표는 호출·의존·데이터 흐름을 요약한 것이며, 모두 네트워크 요청이라는 뜻은 아니다. 앱은 공급자를 직접 호출하지 않고 인증된 Gateway로 요청한다. 서버의 오디오 준비, 클라이언트 디코딩, 물리 스피커 출력은 서로 다른 경계다. 사진 기반 영상 선택과 2D 입모양·표정 적용도 별도 경로다.

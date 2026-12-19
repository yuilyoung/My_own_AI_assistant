# My own AI assistant 프로젝트 지도

코드 기준: [main `6469ef9`](https://github.com/yuilyoung/My_own_AI_assistant/commit/6469ef977fe3304b7327ee15c5d321458f2080b6) · 2026-12-19 KST. 비서·가상 소개팅은 엔진을 공유하되 기억과 도구 정책을 분리한다. 실제 사용자의 최신 영상이 아래 캐릭터 데모 자산과 같은지는 확인하지 않았다.

## 시스템과 모듈

```mermaid
flowchart LR
  UI["React 대화·Windows 펫"] --> CONV["Conversation: 모드·녹음·턴"]
  CONV --> HTTP["GatewayClient: 인증 HTTP·조회"]
  HTTP --> API["FastAPI: 세션·전사·턴·오디오"]
  API --> STT["Transcriptions: whisper.cpp"]
  API --> ENG["Engine: 응답·취소·오디오"]
  ENG --> Provider["LLM·TTS 공급자"]
  ENG --> Store["Store: SQLite 대화·기억·메모"]
  ENG --> Policy["모드별 기억과 도구 정책"]
  CONV --> PLAY["Player: 오디오 재생·레벨"]
  PLAY --> AV["아바타 입모양·표정"]
  Studio["캐릭터 체험 DemoStudio"] --> Cast["CastVideoStage: 전신 영상·동작 전환"]
```

| 경계 | 코드와 책임 |
| --- | --- |
| UI | [App](../apps/web/src/App.tsx), [DesktopPet](../apps/web/src/DesktopPet.tsx), [DemoStudio](../apps/web/src/DemoStudio.tsx). |
| 통신·상태 | [Conversation](../apps/web/src/conversation.ts), [GatewayClient](../apps/web/src/gateway.ts), [API](../services/gateway/api.py), [계약](../services/gateway/contracts.py). |
| 로직 | [Engine/Turn](../services/gateway/engine.py), [Transcriptions](../services/gateway/transcription.py), [정책](../services/gateway/policy.py), [공급자 어댑터](../services/gateway/providers.py). |
| 데이터와 재생 | [Store](../services/gateway/store.py), [Mic](../apps/diagnostics/recorder.mjs), [Player](../apps/diagnostics/player.mjs), [MotionAvatar](../apps/web/src/MotionAvatar.tsx), [전신 동작과 자산](../apps/web/src/cast-video.ts). |

## 문서와 진행

- **제품 범위:** [README 목표·로컬 인수 기준](../README.md). 별도 승인 PRD는 미연결.
- **스펙·아키텍처:** [기술 설계](design/technical-design.md), [음성 상태 계약](voice-input.md).
- **PLAN·진행:** [구현 백로그와 인수 기준](design/implementation-backlog.md), [구현 상태](implementation-status.md).
- **추적:** [이슈](https://github.com/yuilyoung/My_own_AI_assistant/issues) · [PR](https://github.com/yuilyoung/My_own_AI_assistant/pulls). 표는 작성 시점의 확인 상태다.

| 기능 또는 버그 | 코드 / 검증 근거 | 남은 확인 |
| --- | --- | --- |
| TTS 워커가 사용 중일 때 429 재시도 | [#78 병합](https://github.com/yuilyoung/My_own_AI_assistant/pull/78) · [Engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/50415593040) · [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/50415593036). 모의 HTTP와 대기 순서 검사 | 정상 응답이나 실제 스피커가 빨라졌다는 증거는 아님. |
| 한국어 응답 지연 | [#77 병합](https://github.com/yuilyoung/My_own_AI_assistant/pull/77) · [점수 계산기](../scripts/check_voice_latency.py): 발화 끝 → 첫 소리, 1,000ms 이하 | [Windows 물리 인수](windows-physical-acceptance.md) 미확인. 오디오 준비, 엄격한 1초 미만, 동시통역과 구분. |
| 인물 움직임 비교 | [전신 영상 A/B](design/motion-repair-photo.md) · [2D 인사 비교](design/motion-repair-2d.md) | 기록된 장면 밖의 자연스러움은 미확인. 인물별 타임코드에서 전후 비교. |

**다음 확인:** 음성은 실제 마이크·스피커 인수로, 모션은 인물별 동일 구간 A/B로 나눠 검증한다. CI 결과를 실기기 또는 자연스러움 합격으로 올려 표시하지 않는다.

지도를 갱신할 때 `$project-map`으로 기준 커밋과 근거를 다시 확인한다.

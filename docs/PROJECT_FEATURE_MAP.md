# My own AI assistant 기능 지도

[프로젝트 지도](PROJECT_MAP.md) · [진행판](PROJECT_PROGRESS.md) · [구조 지도](PROJECT_ARCHITECTURE.md) · [기능 지도](PROJECT_FEATURE_MAP.md)

코드 기준: [main `5be66f6`](https://github.com/yuilyoung/My_own_AI_assistant/commit/5be66f633b583b7c31b6c0cf8c73b002e7b371d3). 아래 표는 제품 목표와 구현·검증 근거를 연결한다. 이슈/PR을 연 것 자체는 구현·검증 완료가 아니다.

## 문서 흐름

1. **제품 범위(별도 승인 PRD는 미연결):** [README의 목표·로컬 MVP 인수 기준](../README.md).
2. **스펙:** [기술 설계](design/technical-design.md) 및 [음성 입력·상태 계약](voice-input.md).
3. **PLAN:** [구현 백로그와 인수 기준](design/implementation-backlog.md).
4. **구조 / 진행:** [코드 모듈 구조](PROJECT_ARCHITECTURE.md)와 [구현 상태 기록](implementation-status.md). 오늘의 우선순위와 변경되는 상태는 [진행판](PROJECT_PROGRESS.md).

| 기능 | 스펙·코드 | 문제 / 변경 근거 | 확인된 범위 · 남은 확인 |
| --- | --- | --- | --- |
| 비서·소개팅 모드 분리 | [기술 설계](design/technical-design.md) → [모드 정책](../services/gateway/policy.py), [Store](../services/gateway/store.py) | [이슈 검색](https://github.com/yuilyoung/My_own_AI_assistant/issues), [구현 상태](implementation-status.md) | 모드별 기억·도구 권한은 독립된 제품 기준. [30분 Windows 물리 인수](windows-physical-acceptance.md)는 별도로 확인 |
| 바쁜 TTS 워커 복구 | [음성 계약](voice-input.md) → [TTS 어댑터](../services/gateway/providers.py) | [#78 병합](https://github.com/yuilyoung/My_own_AI_assistant/pull/78) | 현재 main의 [Engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/51691202019)·[Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/51691201912) 통과. HTTP 429 모의 응답과 대기 순서 검사로, 평상시 응답이나 실제 스피커로 더 빨리 들린다는 증거는 아님 |
| 한국어 응답 지연 | [음성 입력·상태 계약](voice-input.md) → [Player](../apps/diagnostics/player.mjs), [점수 계산기](../scripts/check_voice_latency.py) | [#77 병합](https://github.com/yuilyoung/My_own_AI_assistant/pull/77) | 계산기는 발화 끝 → 첫 응답 소리 1,000ms 이하를 채점. 엄격한 1초 미만, 오디오 준비, 동시통역과 다름. [Windows 마이크·스피커 인수](windows-physical-acceptance.md)는 미확인 |
| 인물 움직임·영상 전환 | [기술 설계](design/technical-design.md) → [CastVideoStage](../apps/web/src/CastVideoStage.tsx), [MotionAvatar](../apps/web/src/MotionAvatar.tsx) | [전신 영상 A/B](design/motion-repair-photo.md) · [2D 인사 비교](design/motion-repair-2d.md) | 기존 비교가 기록된 장면만 근거. 사용자의 최신 영상이 같은 자산인지는 미확인. 인물별 어색한 타임코드의 동일 구간을 정상 속도로 다시 비교 |
| 답변 중단과 복구 | [대화](../apps/web/src/conversation.ts) · [진단 화면](../apps/diagnostics/app.mjs) | [#46](https://github.com/yuilyoung/My_own_AI_assistant/pull/46) · [#66](https://github.com/yuilyoung/My_own_AI_assistant/pull/66) | 턴 생성 응답에 이미 포함된 답변을 처리한다. 진단 화면에는 명시적으로 시작하는 발화 감지와 이전 턴 중단을 적용하며 전사 결과는 사용자가 검토한 뒤 전송한다. |
| 선택형 로컬 Cubism 모델 | [Inspector](../apps/web/src/AvatarInspector.tsx) · [모델 JSON](../apps/web/src/model3.ts) | [#42](https://github.com/yuilyoung/My_own_AI_assistant/pull/42) · [#47](https://github.com/yuilyoung/My_own_AI_assistant/pull/47) | 로컬 메타데이터를 검증한다. 내장 캐릭터는 Cubism SDK를 요구하지 않는다. |

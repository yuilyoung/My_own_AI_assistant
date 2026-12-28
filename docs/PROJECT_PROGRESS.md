# My own AI assistant 진행판

[프로젝트 지도](PROJECT_MAP.md) · [진행판](PROJECT_PROGRESS.md) · [구조 지도](PROJECT_ARCHITECTURE.md) · [기능 지도](PROJECT_FEATURE_MAP.md)

**실시간 상태** [열린 이슈](https://github.com/yuilyoung/My_own_AI_assistant/issues?q=is%3Aissue+is%3Aopen) · [열린 PR](https://github.com/yuilyoung/My_own_AI_assistant/pulls?q=is%3Apr+is%3Aopen) · [Actions/CI](https://github.com/yuilyoung/My_own_AI_assistant/actions). 이 페이지는 우선순위 스냅샷이며 GitHub Projects 보드나 자동 동기화 화면은 아니다.

## 2026-12-28 KST 우선순위

증거 기준: [main `5be66f6`](https://github.com/yuilyoung/My_own_AI_assistant/commit/5be66f633b583b7c31b6c0cf8c73b002e7b371d3). 최신 변경 여부와 검사 상태는 위 라이브 링크에서 확인한다.

| 순서 | 일 / 현재 상태 | 다음 확인·판단 |
| --- | --- | --- |
| 1 | **한국어 실제 음성 인수** · [#77](https://github.com/yuilyoung/My_own_AI_assistant/pull/77) 계산기 병합, 물리 결과 미확인 | [Windows 인수 절차](windows-physical-acceptance.md)로 마이크·스피커 실측과 30분 동작을 확인. 측정 전에는 1초 목표 달성으로 표시하지 않음 |
| 2 | **인물 모션 개선** · [전신](design/motion-repair-photo.md)·[2D](design/motion-repair-2d.md) 비교 기록 있음. 현재 문제 장면은 미확인 | 원본/편집 가능 여부와 인물 한 명의 3~5초 구간을 확인하고 같은 카메라·프레임 구간으로 수정 전후를 비교 |
| 3 | **Stop 이후 TTS 복구** · [#78](https://github.com/yuilyoung/My_own_AI_assistant/pull/78) 병합, 기준 커밋 Engine·Web CI 통과 | 문제가 관찰되면 평상시 측정과 분리해 Stop → 새 턴의 HTTP 429 횟수와 실제 첫 소리를 기록 |

로컬 통합판은 `dc1cf95c3ba73340b95eefda12b547b1cf0cb721`의 승인형 CI, 공개 정적 시작 페이지, 수동 기억 백업을 이어간다. 다음 단계는 Vercel/Supabase의 Git 자동 실행 범위를 확인하고 전용 브랜치에서 동일 커밋을 가상 환경에서 검증하는 일이다. 운영 Render 자동 배포는 꺼져 있고, 운영 SHA는 `ed65afdda548bdb077fd16c0c75228b95a0643f8`로 확인했다.

검증 기준과 연결 코드: [기능 지도](PROJECT_FEATURE_MAP.md). 별도 설계 변경이나 main 병합은 이 페이지가 승인하지 않는다.

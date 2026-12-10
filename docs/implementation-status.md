# 구현·검증 상태 — React 음성·기억 통합

최종 작업 확인일: 2026-12-08 (한국 시간). 이 문서는 목표 설계와 실제 구현을 구분한다.

## 2026-12-08 취소된 응답 큐 교착 수정 (검증 대기)

- PR #69의 [Engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47724464825)는 4개 테스트 잡이 약 6시간 후 취소되었고 quality 잡 및 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47724464894)는 성공했다. 취소된 테스트를 통과로 간주하지 않는다.
- 취소를 무시하고 응답을 반환하는 공급자가 소비자가 떠난 크기 1 큐에 응답과 종료 표식을 넣으려 하면 producer가 정리되지 않고 추론 잠금이 유지되는 교착을 최소 asyncio 재현으로 확인했다. 큐가 닫히면 늦은 응답·오류·종료 표식을 넣지 않도록 수정하고 기존 늦은 응답 테스트에 2초 종료 확인, 추론 잠금 해제, 후속 정상 턴을 추가했다. 실제 저장소 전체 테스트 결과는 새 PR CI에서 확인해야 한다.
- main의 기존 CI는 성공 상태다. 실제 사용자 Windows PC의 물리 장치, 실제 LLM/STT/TTS 및 30분 인수는 미검증이며 Cubism SDK는 선택 사항이다. 원화·웹 번들·기존 모드 권한 정책은 변경하지 않았다.

## 2026-12-07 음성 턴 중복 취소와 종료 안정성 (신규 검증 대기)

- [main 0502255](https://github.com/yuilyoung/My_own_AI_assistant/commit/0502255be8b45574500208a94c1729e261e87919)에 PR #68이 병합되었으며 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47590223312)와 [Engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47590223370)가 성공했다. Windows 설치·펫 demo·합성 음성 Chromium, Linux 브라우저 E2E, formatter/lint/정적 분석/빌드 및 4개 OS/Python 조합의 소프트웨어 검사가 통과했다. 실제 사용자 장치의 인수 결과는 아니다.
- Gateway의 중복 턴 DELETE와 종료가 이미 취소 중인 task에 추가 취소를 전달하지 않도록 했다. 스트리밍 공급자의 비동기 정리가 끝날 때까지 기다리고, 이전 턴의 음성·기억을 복구하지 않는 기존 정책은 유지한다. 중복 취소 후 새 턴 및 종료 경로에 대한 모의 스트리밍 회귀 사례 두 개를 추가했다. 이 변경의 CI는 별도 확인 전까지 미검증이다.
- PR #66은 최신 main 기준 충돌이 없지만 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47590264530)의 ZIP 일치 검사 실패로 병합하지 않는다. [Engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47590264635)는 통과했다. 공유 음성 모듈 변경으로 운영 빌드도 달라지므로 Windows ZIP 재생성 및 재검증이 필요하다.
- 내장 하나·서린·이솔 원화와 선택적 Cubism 어댑터는 변경하지 않았다. 실제 한국어 LLM/STT/TTS, 물리 장치, React 자동 발화 통합, Windows 30분 대화 및 시각 품질 인수가 남아 있다. [실기기 시험 절차](windows-physical-acceptance.md)를 따른다.

## 2026-12-06 실제 음성 중단 후 재합성 및 실기기 관측 준비

- [PR #62 병합 SHA 2f6c118](https://github.com/yuilyoung/My_own_AI_assistant/commit/2f6c11806078ea391319f64a4f56e7fa6eb63935)의 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47457611254) 및 [Engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47457611287)가 성공했다. [PR #67](https://github.com/yuilyoung/My_own_AI_assistant/pull/67)의 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47457560573), [Engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47457560550) 성공 및 변경 범위 대조 후 [68569eb](https://github.com/yuilyoung/My_own_AI_assistant/commit/68569eb6901442f91485a2a8c77b6780cc7d7463)로 병합했다. 병합 후 CI는 별도 확인 대상이다.
- [Windows 실기기 인수 절차](windows-physical-acceptance.md)와 리소스 관측 도구가 main에 포함되었다. 관측 도구 자체의 성공은 실제 30분 대화 성공이 아니다.
- MeloTTS도 Supertonic과 동일하게 로컬 워커의 429(기존 합성 종료 대기)만 제한 시간 내 재시도하도록 공통 처리한다. 401/503 등 다른 HTTP 오류는 즉시 실패하고 취소를 전파한다. HTTP 모의 회귀 검사를 추가했으며 실제 음성 품질·지연은 측정하지 않았다.
- PR #66은 진단 화면 음성 중단 개발이며 Web CI의 Windows ZIP 일치 검사가 실패했다. React 운영 화면의 자동 음성 대화와 실기기 시험은 여전히 필수다. 기존 원화 및 선택 SDK에는 변경이 없다.

## 2026-12-04 사진 기반 동작 변경 이후 통합 검증

- 기준 main [fbb6cdd](https://github.com/yuilyoung/My_own_AI_assistant/commit/fbb6cdda12e5598a2e3fba87f6c6a33ecd5f94f7)의 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47128103187) 및 [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47128103172)는 성공했다. PR #64의 사진 기반 의상·전신 모션 개선과 최신 웹 ZIP을 유지한다.
- PR #62의 이전 SHA에서 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47002900651), [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47002900687)는 성공했다. 최신 main에서 종료 및 눈 깜빡임 관련 세 소스 파일의 기준 blob이 동일함을 확인하여 기존 검증 코드를 다시 통합한다. 새 통합 SHA의 CI는 별도 확인해야 한다.
- 실제 사용자 PC/음성 장치/실제 모델 30분 검증은 미완료다. 공식 Cubism은 선택 사항이다.

## 2026-12-03 최신 main 기준 2D 캐릭터 및 Windows 종료 검사 통합

- 기준 main [58b8cd5](https://github.com/yuilyoung/My_own_AI_assistant/commit/58b8cd5139190c0c83569210f860262aba802f27)의 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47000516595), [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/47000516828)는 성공했다. React formatter/lint/test/build, ZIP 일치, Windows 설치 및 네이티브 펫 demo, Linux/Windows 합성 음성 E2E, 3D 캐릭터 studio, Docker, Python/Node OS 매트릭스가 포함된다. 동일 SHA의 중복 engine 실행 한 건은 취소됐다.
- 기존 #55 종료 타이머 수정은 기준 파일 SHA가 일치하여 재사용했다. 최신 smoke의 실제 네이티브 종료 버튼 클릭은 유지하고 이동 중 닫기, 타이머 정지 및 지연 명령 차단을 검사한다. #52의 양쪽 눈 레이어 닫힘·재열림 검사도 최신 브라우저 smoke에 이식했다. 두 이전 PR의 CI는 성공했지만 최신 통합 브랜치의 CI 결과는 별도 확인 대상이다.
- main에 추가된 3D 캐릭터/한국어 음원과 기존 2D 캐릭터 원화 및 동봉 ZIP은 변경하지 않았다. #61 AudioWorklet VAD 코어는 별도 음성 개발 PR이며 실제 마이크 통합이 아니다.
- 필수 인수 기준은 그대로 유지한다: 2D 캐릭터 실제 화면 및 자연스러움, 실제 LLM/STT/TTS·물리 장치, 모드별 기억·권한, Windows 30분 안정성 및 종료·재시작, CI. 공식 Cubism은 선택 사항이다. 실제 사용자 PC와 실제 모델의 장기 검증 증거는 아직 확보하지 못했다.

## 2026-11-30 자체 캐릭터 MVP 인수 기준 분리

- 기준 main [e4458dc](https://github.com/yuilyoung/My_own_AI_assistant/commit/e4458dc175cf9060b810fe769154bc657a36275f)은 PR #49의 제한된 LLM/TTS 병렬 처리를 포함한다. 실제 발화 지연은 미측정이다.
- PR #47에서 개발한 readiness 코드/회귀 테스트 및 설계·백로그를 최신 main에 파일별 기준 SHA 일치 확인 후 별도 브랜치로 분리했다. 웹 소스와 동봉 ZIP은 변경하지 않았다. 기존 원화·모션 및 선택 SDK 어댑터를 유지한다.
- PR #47의 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/46205421362)는 formatter/lint/React test/build, Linux 브라우저/Docker 및 새 ZIP을 사용하는 Windows smoke까지 성공했으나 저장소 ZIP 일치 검사에서 실패했다. [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/46205421438)는 성공했다. 새 분리 브랜치의 검증 결과가 아니므로 혼동하지 않는다.
- PR #50의 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/46329144358)와 [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/46329144354)는 성공했다. PCM VAD 코어 검증이며 실제 마이크 자동 입력/중단이나 1초 응답 실측을 뜻하지 않는다.
- 필수 완료 조건은 내장 캐릭터 실제 화면, 물리 마이크·스피커를 통한 실제 LLM/STT/TTS, 모드별 기억·권한 분리, Windows 30분 안정성 및 CI 증거다. 공식 Cubism SDK/Core 및 외부 모델은 선택적 확장으로 분리하며 미설치는 차단 요인이 아니다. 이 기준은 아래 과거 기록에 우선한다.
- 신규 브랜치 CI 및 실기기 인수는 별도 확인 대상이다. 사용자 PC 접근 및 실제 추론/장치 시험 증거는 확보하지 못했다.

## 2026-11-25 모델 JSON 검사 취소 및 PR #40 병합

- PR #40은 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/45295159495)와 [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/45295159260) 모두 성공한 뒤 [39c64ba](https://github.com/yuilyoung/My_own_AI_assistant/commit/39c64baf9fa04f216cd229c4118b1a637c1c7c70)로 병합했다. PR SHA 기준 Vitest 179개(19파일), Python 198개(경고 1건), Windows/Linux 합성 음성 브라우저, Docker 스모크 및 4개 OS/Python 인수 시험 잡이 통과했다. web-dist 2,872,524 B, gateway-wheel 23,383 B, Windows 합성 음성 보고서 2,673 B 및 인수 시험 보고서 4개 생성을 확인했다.
- 모델 JSON 검사도 AbortController를 사용한다. WebGL 손실/패널 해제에서 요청을 취소하고, 취소된 결과가 새 모델의 HEAD 검사 진행 상태를 변경하지 않게 했다. 늦은 응답을 재현하는 React 회귀 테스트를 추가했다. 이번 변경 CI는 별도 확인 대상이다.
- 공식 Cubism SDK/Core 및 사용권 확인 모델의 실제 렌더링, 사용자 Windows PC의 실제 LLM/STT/TTS·음성 장치 및 30분 안정성은 여전히 미검증이다.

## 2026-11-24 WebGL 복구 후 취소된 모델 로딩의 간섭 방지

- 작업 전 main: [6e7492b](https://github.com/yuilyoung/My_own_AI_assistant/commit/6e7492b2dc15c759172e5b21cc8aaeda01dd7a5f), PR #39의 서린 원화 및 캐릭터별 한국어 음성 속도 개선 포함. 해당 SHA의 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/45199997881)와 [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/45199997669)는 성공했다. 이는 수정 전 검증이다.
- WebGL 손실로 취소된 어댑터의 `load()`가 새 연결 이후 늦게 완료되면, 이전 React 호출이 공유 브리지를 해제할 수 있었다. 취소 시점의 해제 및 브리지의 연결 식별 검사에 맡겨 이전 호출이 새 연결을 건드리지 않게 수정했다.
- 모의 SDK가 AbortSignal을 무시하고 늦게 완료되는 상황을 재현하여 복구된 연결과 RMS 전달을 검사하는 React 회귀 테스트를 추가했다. 실제 SDK/GPU 동작 검증은 아니다. 이 수정의 CI 결과는 해당 커밋의 Actions에서 확인한다.
- 현재 기본 캐릭터는 WebP 원화 레이어를 합성하는 SVG이며, Supertonic 2의 캐릭터별 한국어 음성도 제공한다. 공식 Live2D Core·모델 렌더링과 사용자 Windows PC의 실제 모델·음성 장치·30분 안정성은 여전히 미검증이다.

## 2026-11-23 공개 서버의 Cubism 자산 유출 방지 (PR #33 병합 및 CI 통과)

- **작업 전 main:** [SHA `ca22411`](https://github.com/yuilyoung/My_own_AI_assistant/commit/ca22411cdd8e2114866d2d395f00cf9b96e19e33)에서 [PR #32](https://github.com/yuilyoung/My_own_AI_assistant/pull/32) 내장 SVG 캐릭터 하나·이솔 추가까지 병합된 것을 확인했다. 이에 대한 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44984690050)와 [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44984690038)는 성공했다. **이 결과는 아래 수정 전 코드의 CI다.**
- **문제:** `ASSISTANT_PUBLIC_ORIGIN`으로 공개한 HTTPS Gateway에서 `/api/`는 Bearer 인증을 검사하지만 `/avatar-local/` 정적 모델 파일은 인증 대상이 아니었다. `ASSISTANT_AVATAR_DIR`을 공개 서버에 지정하거나, Vite 빌드에서 `apps/web/public/avatar-local/`의 비공개 파일이 `dist/`로 복사되면 Core/모델 자산이 인증 없이 노출될 수 있었다.
- **수정:** 공개 Gateway에서는 `ASSISTANT_AVATAR_DIR` 자체를 거부하고 `/avatar-local` 및 하위 URL을 404로 차단한다. Linux/Windows 웹 빌드 CI가 `dist/avatar-local` 존재를 검사해 배포 산출물의 비공개 파일 포함을 거부하도록 했다. 로컬 loopback Gateway에서의 명시적 모델 폴더 마운트는 유지한다. UI·README·로컬/클라우드·자산 인계 안내를 이 정책에 맞게 수정했다.
- **새 회귀 검사:** 공개 설정의 비공개 폴더 거부, 공개 정적 웹 빌드에 이미 복사된 가짜 `.moc3` 파일의 차단을 검증한다. 테스트 파일은 실제 모델 파일을 사용하지 않는다.
- **main 병합 검증:** [PR #33](https://github.com/yuilyoung/My_own_AI_assistant/pull/33)을 [main 코드 SHA `982cac5`](https://github.com/yuilyoung/My_own_AI_assistant/commit/982cac5d46077cd974e2530a9ad379d0dc00c294)에 병합했다. 해당 SHA의 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/45087798142) 및 [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/45087798287)가 **모두 성공**했다. Vitest **147 passed (14 files)**, Python **172 passed / upstream 경고 1건**, 필수 소프트웨어 8개 시험 **100/100점**, Windows/Linux × Python 3.11/3.13 **모두 통과**; Prettier, ESLint, TypeScript/Vite, Ruff, Docker 스모크, Windows/Linux Chromium 합성 음성 통합도 통과했다. `web-dist` **106,437 B**, `gateway-wheel` **22,599 B**, `windows-synthetic-voice-report` **649 B**, 인수 시험 JSON 4개(각 **1,242~1,249 B**)의 생성도 확인했다. 첫 CI에서 Prettier·Ruff 포맷 검사가 실패했지만 각각 수정한 마지막 브랜치 SHA와 병합 SHA를 다시 검사했다.
- **검증 경계:** 공개 HTTP 경로 차단과 배포 산출물 검사 코드의 자동 검증이다. 이미 외부에 올린 artifact/CDN 복사본은 자동 삭제하지 않는다. 공식 Cubism SDK/Core와 사용권 확인 모델의 실제 WebGL 렌더링, TTS 립싱크, 사용자 Windows PC의 마이크·스피커·LLM/STT/TTS 및 30분 안정성은 **여전히 미검증**이다. 이후 문서 전용 커밋의 CI는 위 병합 코드 SHA 검증과 구분해야 한다.

## 2026-11-22 필수 소프트웨어 시험 결과 증거 보존 (검증 중)

- **기준 main 상태:** 2026-11-22 한국 시간(UTC 11월 21일) [PR #26](https://github.com/yuilyoung/My_own_AI_assistant/pull/26)~[PR #30](https://github.com/yuilyoung/My_own_AI_assistant/pull/30)이 병합되었다. [main HEAD `3e8cab0`](https://github.com/yuilyoung/My_own_AI_assistant/commit/3e8cab03162a9e797400aa7a106c6f1c888052fc)는 내장 SVG 캐릭터 서린, 대화 상태 보존, 필수 시험 채점 기능이 포함된 코드다. 이 SHA에서 [Web frontend CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44921573026) 및 [Local engine tests](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44921573013)가 성공했고 `web-dist`, `windows-synthetic-voice-report`, `gateway-wheel` 아티팩트가 생성되었다. **이것은 이번 보고서 보존 변경 전의 성공 결과다.**
- **이번 변경:** `scripts/check_acceptance.py`의 8개 필수 시험 점수와 각 필수 테스트 사례, 전체 테스트 성공 여부를 stdout과 UTF-8 JSON 파일로 저장하는 선택적 `ACCEPTANCE_REPORT_PATH`를 추가했다. Windows/Ubuntu × Python 3.11/3.13 CI에서 `acceptance-<OS>-py<version>` 아티팩트로 보존하며, 필수 시험 실패 시에도 생성된 보고서를 업로드한다. 보고서 작성 전 프로세스가 실패하면 별도 산출물 없이 경고가 남는다. JSON 직렬화 및 실패한 필수 시험의 보존 단위 테스트를 추가했다.
- **검증 경계:** 채점표는 이름이 지정된 **소프트웨어 테스트만** 평가한다. 실제 Cubism Core/모델 WebGL 출력, 립싱크의 물리적 시각 동작, Windows 사용자 PC의 Ollama·whisper.cpp·MeloTTS·마이크·스피커와 30분 안정성 검사는 포함하지 않는다. 공식 SDK/Core 다운로드 계약 및 모델별 권리는 계속 별도 확인이 필요하다.
- **[PR #31](https://github.com/yuilyoung/My_own_AI_assistant/pull/31) 병합 완료:** [코드 병합 SHA `a930e6f`](https://github.com/yuilyoung/My_own_AI_assistant/commit/a930e6fa9d7e61a3cbe6c892eb2b35fea18c08c1) 기준 [main Web frontend CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44965836878) 및 [main Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44965836882) **모두 성공**. Ubuntu/Windows × Python 3.11/3.13 **4개 잡 모두 성공**, Linux 3.11 로그에서 Python **168 passed, upstream warning 1건** 및 필수 8개 시험 **100/100점**, `suites_passed=true`를 확인했다. Web CI의 formatter/lint/TypeScript/Vite·Linux/Windows 합성 음성 Chromium·Docker 검사는 모두 성공했다. Artifacts: `web-dist` **94,674 B**, `windows-synthetic-voice-report` **603 B**, `gateway-wheel` **22,248 B**, `acceptance-ubuntu-latest-py3.11`/`py3.13` **각 1,242 B**, `acceptance-windows-latest-py3.11`/`py3.13` **각 1,249 B**. **이 검증은 코드 SHA 기준이며 후속 문서 커밋과 구별한다.**


## 2026-11-21 Live2D 모션 연결 음성 파일 사전 검사 보완 (PR #25 병합)

- `.model3.json`의 `FileReferences.Motions[*][].Sound`가 비어 있지 않으면 모션 파일과 별도로 동일 모델 폴더 내의 안전한 상대 경로로 검증하고 참조 자산 목록에 포함한다. 기존 코드는 모션의 `File`만 검사하여 연결된 음성 파일이 없더라도 모든 HEAD 검사에 성공한 것처럼 표시할 수 있었다.
- 모션 이름 매핑용 `motions` 목록은 이전처럼 `.motion3.json`만 보존한다. 빈 `Sound`는 선택 사항으로 허용하며, 경로 탈출은 거부한다. 실제 HEAD 404를 자산 문제로 보고하는 회귀 테스트를 추가했다.
- **[PR #25](https://github.com/yuilyoung/My_own_AI_assistant/pull/25) 병합 완료:** 기능 브랜치 HEAD [f234c10](https://github.com/yuilyoung/My_own_AI_assistant/commit/f234c100839cfa93eda5f07cfc8a2dabff72458b)에 대해 [PR Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44843256819), [PR Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44843256806)가 모두 성공했다.
- **병합 코드 [main SHA cf5233d](https://github.com/yuilyoung/My_own_AI_assistant/commit/cf5233dfe7c8850a5c863eae877823faf087ddbe) 검증 완료:** [main Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44843550855)와 [main Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44843550861) 모두 성공. React/Vitest **104 passed (13 files)**, Python **141 passed, upstream 경고 1건**, Prettier/ESLint/TypeScript/Vite 및 Ruff 검사 통과; Windows/Linux 합성 음성 E2E, Docker 컨테이너 스모크, Windows/Linux Python 3.11·3.13 검사 통과. main 산출물: `web-dist` **87,894 B**, `windows-synthetic-voice-report` **417 B**, `gateway-wheel` **21,661 B**. 여기의 CI는 위 병합 코드 SHA 기준이며 후속 문서 전용 커밋과 구분한다.
- **미검증 범위:** 공식 Cubism SDK/Core·사용권 확인 모델의 WebGL 렌더링, 모션 음성 재생, 실제 립싱크, 사용자 Windows PC의 Ollama·whisper.cpp·MeloTTS/마이크·스피커 및 30분 안정성 시험은 수행하지 않았다. 모션 음성 HEAD 성공은 파일 접근 가능성만 뜻하며 콘텐츠·사용권·재생 성공이 아니다.



## 2026-11-20 Live2D 로컬 SDK 재연결 자원 소유권 정리 (PR #24)

- [PR #24](https://github.com/yuilyoung/My_own_AI_assistant/pull/24): 로컬 Cubism SDK 어댑터를 같은 canvas에 다시 연결할 때 이전 SDK를 **새 런타임 팩토리 호출 전에** `detach()`하고 기존 음성 RMS 연결을 해제한다. 이전에는 새 팩토리 호출 후에야 이전 SDK를 해제했기 때문에, 동일 WebGL canvas에서 두 런타임의 GPU 자원 소유가 겹칠 수 있고 새 팩토리 실패 시 이전 렌더러가 활성 상태로 남을 수 있었다.
- [회귀 테스트 커밋 fb6ee51](https://github.com/yuilyoung/My_own_AI_assistant/commit/fb6ee51d3715b939442edd4800b6272afa59bf0c)과 [수정 커밋 3845646](https://github.com/yuilyoung/My_own_AI_assistant/commit/3845646d8981eb44878ccda1b6576dd361eed877): 재연결 중 이전 SDK 선해제, 새 팩토리 예외 시 이전 립싱크 재진입 방지 모의 SDK/React 테스트 2개를 추가했다.
- **코드 SHA `3845646` 기준 PR CI 통과**: [Web frontend CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44646799407) — Prettier, ESLint, Vitest **101 passed (13 files)**, TypeScript/Vite 운영 빌드, Linux/Windows Chromium 합성 STT/TTS·SVG, Docker 패키지 API 스모크 성공; `web-dist` **87,865 bytes**, `windows-synthetic-voice-report` **417 bytes** 생성. [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44646799384) — Windows/Linux × Python 3.11/3.13, Node 테스트, Ruff, wheel 성공; `gateway-wheel` **21,662 bytes** 생성. 이는 문서 커밋 이전 **코드 SHA의 PR 이벤트 결과**이며 최종 병합된 main의 검사와 구분한다.
- **[PR #24](https://github.com/yuilyoung/My_own_AI_assistant/pull/24) 병합 완료**: [main 코드 SHA `d8cec3d`](https://github.com/yuilyoung/My_own_AI_assistant/commit/d8cec3d4dc77c88d7b8fac3f871afdae16203318) 기준 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44647592443)와 [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44647592411) **모두 성공**. `web-dist` **87,865 bytes**, `windows-synthetic-voice-report` **417 bytes**, `gateway-wheel` **21,661 bytes** 생성 확인. 이 후속 상태 문서 커밋과 병합 코드 SHA는 구분한다.
- **검증 범위**: 어댑터는 모의 객체이며 실제 Cubism SDK/Core, 캐릭터 WebGL 렌더링·GPU 자원 반환·실물 립싱크는 시험하지 않았다. Windows CI는 합성 장치를 사용했고 사용자 PC의 Ollama·whisper.cpp·MeloTTS·물리 마이크/스피커와 30분 안정성 시험은 진행하지 않았다. 공식 SDK는 이용 계약 동의 후 별도로 설치하고, 모델별 사용권을 확인해야 한다. 실제 자산 확보 전 MVP 완료 판정 금지.

## 2026-11-19 PR #22/#23 main 병합과 내장 SVG 아바타 브라우저 검증

- [PR #22](https://github.com/yuilyoung/My_own_AI_assistant/pull/22)를 [main 병합 SHA d739a2b](https://github.com/yuilyoung/My_own_AI_assistant/commit/d739a2bd718245d741c06d0a453552a76a10a9c0)로 병합했다. 로컬 Ollama·클라우드 Chat Completions·데모 선택, 서비스별 기억/메모 분리, 자체 제작 기본 SVG 아바타, 비공개 자산 서버 마운트, Docker 런타임·Host 위조 방어가 포함된다. `CLOUD_API_KEY`·`CLOUD_MODEL`이 없는 초기 실행은 기존과 같이 demo이다. **외부 유료 API의 실제 사용 성공 및 Live2D 렌더링을 증명하지 않는다.**
- PR #22 병합 코드 SHA 기준 **[main Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44426956655) 성공**(React/Vitest, formatter/lint/타입 검사/빌드, Linux·Windows 합성 음성 Chromium, Docker 빌드 및 컨테이너 인증·Host 스모크). **[main Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44426956767) 성공**(Ruff, Python/Node, Windows/Linux × Python 3.11·3.13, wheel). Artifacts: `web-dist` 87,860 bytes, `windows-synthetic-voice-report` 387 bytes, `gateway-wheel` 21,660 bytes.
- [PR #23](https://github.com/yuilyoung/My_own_AI_assistant/pull/23)을 [main 병합 SHA f8955c1](https://github.com/yuilyoung/My_own_AI_assistant/commit/f8955c1102ca13026e4d38fa58ff2640fdf99dad)로 병합했다. `scripts/react_smoke.py`에서 합성 TTS 재생 동안 실제 React **내장 SVG**의 `emotion=happy`·`gesture=greeting` 적용, 입모양 반경 변화 및 재생 종료 뒤 닫힘을 DOM으로 검사하고 JSON 보고서의 검사 항목을 확대했다. 초기 Ruff formatter 실패를 별도 수정 커밋으로 고친 후 CI를 재검증했다.
- PR #23 병합 코드 SHA에서 **[main Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44428144768) 성공**: Prettier/ESLint/TypeScript/Vite, React/Vitest **99 passed (13 files)**, Linux/Windows Chromium 합성 음성·SVG 통합, Docker 이미지/컨테이너 스모크. Artifacts: `web-dist` **87,860 bytes**, `windows-synthetic-voice-report` **417 bytes**. **[main Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44428145019) 성공**: Ruff formatter/lint, Windows/Linux × Python 3.11/3.13, Python **141 passed, 경고 1건**, Node **31 passed**; `gateway-wheel` **21,669 bytes** 생성 확인.
- 여기서 **실제 브라우저의 내장 SVG 동작**과 **합성 오디오 경로**를 검증했을 뿐이다. 공식 Live2D Cubism Core/SDK·사용권 확인 모델의 WebGL 렌더링과 RMS 립싱크, 실제 클라우드 유료 API 호출, 사용자 Windows PC의 물리 마이크·스피커/Ollama·whisper.cpp·MeloTTS 및 30분 안정성 시험은 **미검증**이다. 필요한 SDK/Core·모델은 공식 사용 계약과 자산별 조건 확인 후 사용자 전용 로컬 경로에 설치해야 한다. 문서 전용 후속 커밋은 위 코드 SHA의 CI와 별도로 구분한다.

## 2026-11-18 공개 바인딩 보안·서비스 오류 안내 및 Docker 런타임 CI (당시 PR #22 브랜치 검증 기록)

- 기존 [PR #22](https://github.com/yuilyoung/My_own_AI_assistant/pull/22) 로컬·클라우드 기능 브랜치에서 **공개 포트에 전달되는 위조된 `Host: localhost`/`127.0.0.1` 헤더**를 로컬 TCP 접속으로 오인하지 않도록 수정했다. `ASSISTANT_PUBLIC_ORIGIN` 설정 시 실제 ASGI peer 주소가 loopback일 때만 해당 Host를 허용한다. 원격/로컬 접속을 나눈 회귀 테스트를 추가하고 테스트 클라이언트가 실제 loopback peer를 모사하도록 기존 fixture를 수정했다. **이 검사는 HTTPS를 강제하지 않는다.** 외부 공개 포트 차단 및 TLS 종료 프록시가 별도로 필요하다.
- 구조화 응답이 `error` 상태로 끝난 경우 React가 모든 공급자에 'Ollama 설정'만 안내하던 오류를 수정했다. 클라우드 오류는 API 키·모델·응답 형식, 로컬 오류는 Ollama 실행·모델을 구분하여 안내한다. 클라우드 오류 회귀 테스트를 추가했다.
- CI의 Docker 빌드 성공만으로 실제 컨테이너 동작을 판단하지 않도록, **빌드된 Docker 이미지 안의 실제 설치된 의존성으로 FastAPI 앱·정적 UI 제공·인증·상태 API·원격 localhost Host 차단**을 실행하는 스모크 테스트를 추가했다. 이것은 CI 컨테이너의 자체 검증이며 실제 Render 배포·Windows 개인 PC 검증은 아니다.
- 코드 기준 커밋 [58a594a](https://github.com/yuilyoung/My_own_AI_assistant/commit/58a594aaf471cdcdd8211c8829bbc3b9ddc4f0c1) / **PR 브랜치 [Web frontend CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44212555759) 성공**: Prettier, ESLint, TypeScript, Vite 빌드, React/Vitest **99 passed (13 files)**, Linux Chromium 합성 음성·서비스 전환, Docker 빌드 및 컨테이너 API 스모크, Windows Gateway와 합성 Chromium STT/TTS 통합 시험 통과. Artifacts: `web-dist` ID **14385844993** (87,860 bytes), `windows-synthetic-voice-report` ID **14386672125** (387 bytes).
- 같은 코드의 **PR 브랜치 [Local engine tests](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/44212555795) 성공**: Ruff formatter/lint, Python Windows/Linux × 3.11/3.13, Ubuntu Python **141 passed, 경고 1건**, Node 진단/음성 테스트 및 Gateway wheel 빌드 통과. `gateway-wheel` artifact ID **14385654023** (21,671 bytes).
- **이 단락은 2026-11-18 당시의 브랜치 상태 기록이다.** 당시 main HEAD는 `2b2e234`였으나 PR #22는 2026-11-19에 병합됐다(위 최신 항목 참조). 클라우드 유료 API 호출, 실제 공식 Live2D WebGL 모델 출력·립싱크, 사용자 Windows PC 음성 장치 및 30분 안정성은 수행하지 않았다. Live2D Core·모델 파일 사용권 및 다운로드 동의도 이 코드 작업으로 대신할 수 없다.

## 2026-11-17 Windows Chromium 합성 음성 검증 확장 (main CI 성공)

- Windows GitHub Actions에서 기존 Gateway demo/API/MIME smoke에 더해 프로덕션 React UI를 Chromium으로 실행하고, **가짜 마이크 WAV → AudioWorklet PCM → WAV 전사 요청 → 전사 결과 직접 전송 → 합성 TTS 재생·RMS → 모드 격리 및 녹음 취소**를 검증하도록 CI를 확장했다. `scripts/react_smoke.py`는 충돌 가능성을 줄이는 임시 loopback 포트를 사용하며 성공 시 `SMOKE_REPORT_PATH`에 JSON 증거를 남긴다.
- [PR #21](https://github.com/yuilyoung/My_own_AI_assistant/pull/21) 병합 SHA [0145932](https://github.com/yuilyoung/My_own_AI_assistant/commit/01459324588f7a791047ffa620ba9793a787c317)에서 **main의 [Web frontend CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43989023995) 성공**: Prettier/ESLint/TypeScript/Vite, React/Vitest **69 passed (12 files)**, Linux Chromium 합성 음성 및 Windows Gateway와 Chromium 합성 마이크→WAV→전사 검토→TTS/RMS 재생 통합 검사 통과. Windows 로그에서 비무음 WAV **16,000 Hz / 7,848 frames** 업로드, `react_browser=passed`와 `synthetic_stt_tts=true` 출력 확인. Artifacts: `web-dist` ID **14286109045**, 84,371 bytes, `windows-synthetic-voice-report` ID **14285404634**, 355 bytes 생성 확인.
- 같은 병합 SHA에서 **main의 [Local engine tests](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43989024020) 성공**: Ruff formatter/lint, Python Windows/Linux × 3.11/3.13, Python 3.11 Linux **64 passed, 경고 1건**, Node 진단/음성 **31 passed**. `gateway-wheel` artifact ID **14286637226**, 18,194 bytes 확인.
- 이 시험은 GitHub 호스팅 Windows 환경의 **합성 오디오 장치 테스트**다. 실제 사용자 Windows PC의 마이크/스피커, Ollama·whisper.cpp·MeloTTS 품질, 공식 Cubism 모델 WebGL 렌더링·실제 립싱크 및 30분 안정성은 여전히 미검증이다. SDK/Core 및 모델 라이선스가 확인되기 전에는 실제 렌더링을 완료한 것으로 표시하지 않는다.

## 2026-11-16 응답 감정·동작 → Live2D 브리지 (실제 SDK 미검증)

- Gateway의 `Reply.segments[].emotion`(`neutral/happy/concerned/surprised`)과 `gesture`(`idle/nod/greeting`)는 원래 생성되어 있었으나 React는 텍스트·오디오 ID만 처리했고, 아바타는 사용자가 누르는 수동 시험 버튼으로만 표정/모션을 호출했다.
- 이제 React `Conversation`이 현재 턴의 각 세그먼트를 출력할 때 **음성 재생 전에** 메타데이터를 아바타 브리지에 전달한다. 서버에서 온 미지의 문자열은 거부하며, 사용자 모델의 실제 이름에 명시적으로 매핑된 의미값만 사용한다. 모델/어댑터가 없으면 아무 애니메이션도 실행하지 않는다.
- SDK 예외는 텍스트 및 음성 재생으로 전파하지 않고 기존 브리지에 의해 어댑터를 해제한다. 이전 모드의 취소된 턴은 메타데이터를 전달하지 않도록 세대 검사 경계를 유지한다.
- 모의 어댑터 및 가짜 Gateway 응답으로 호출 순서·매핑·오류 격리·오래된 턴 차단을 테스트한다. **공식 Cubism Core, 캐릭터 WebGL 시각 출력, 자동 립싱크의 실제 동작, Windows 실기기는 검증하지 않았다.**
- [PR #20](https://github.com/yuilyoung/My_own_AI_assistant/pull/20) 코드 병합 SHA [10d8c1d](https://github.com/yuilyoung/My_own_AI_assistant/commit/10d8c1d63827ddb2e65c0153366d0be99c00427b). **병합한 코드 SHA에서의 main 검증**: [Web frontend CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43779508962) 성공 — Prettier/ESLint/TypeScript, Vite 빌드, Vitest **69 passed (12 files)**, Chromium 합성 STT/TTS 브라우저 검사 및 GitHub Windows 운영 Gateway smoke. `web-dist` artifact ID **14187334312**, **84,371 bytes** 생성 확인. [Local engine tests](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43779509093) 성공 — Ruff, Python Windows/Linux × 3.11·3.13, Linux 3.11 기준 **64 passed, upstream 경고 1건**, Node 음성·진단 **31 passed**. `gateway-wheel` artifact ID **14187483649**, **18,194 bytes** 생성 확인.
- CI의 WebGL·장치 검증 범위는 확대되지 않았다. GitHub Windows runner는 사용자 Windows PC 실기기가 아니며, SDK/Core·모델 설치와 실제 LLM/STT/TTS·마이크·스피커·30분 안정성은 계속 미완료다.

## 현재 구현

- FastAPI Gateway: loopback 바인딩, 토큰, Host/Origin, 입력 크기와 세션별 리소스 소유권 검사.
- SQLite: 대화·기억·비서 메모. 비서/소개팅 scope를 서버에서 결정하고 소개팅의 비서 도구 접근을 차단한다.
- React/TypeScript: demo/로컬 Ollama/클라우드 API 선택과 분리된 기억, 모드 선택·채팅·중지·비서 메모, 기본 SVG 캐릭터의 음성 RMS 입모양·표정·동작. 사용자 설치 Live2D 어댑터는 별도이며 실제 SDK 렌더링 미검증.
- 기존 음성 모듈을 React에서도 공유한다. 명시적 PTT, AudioWorklet PCM 수집, 16kHz 모노 PCM16 WAV, 최대 30초, 전사 검토 후 직접 전송.
- 인증 WAV 재생, RMS 레벨 표시, 재생 중지, 모드 전환·페이지 이탈·연결 해제 시 녹음·전사·응답·오디오 취소.
- 지연된 턴 생성 ID를 받아 서버에 취소 요청하며, 폴링 오류에서도 실행 중인 추론을 취소한다. 오래된 응답·기억 목록은 새 모드에 반영하지 않는다.
- Ollama 구조화 응답, 별도 MeloTTS 워커, whisper.cpp 실행 어댑터. 실제 모델 가중치는 포함하지 않는다.
- Gateway가 운영 React 빌드를 우선 제공한다. 빌드가 없으면 진단 UI로 실행하며 `ASSISTANT_WEB_DIR`로 명시적 경로를 지정할 수 있다.
- Windows의 레지스트리 MIME 설정과 무관하게 `.mjs`를 JavaScript로 제공한다.
- React에서 로컬 Cubism model3 JSON의 참조 경로와 LipSync 그룹을 사전 점검할 수 있다. 별도 HEAD 검사로 고유 자산의 HTTP 접근 가능성·빈 응답·HTML fallback도 구분할 수 있다. SDK/Core 렌더러는 없다.

기본 실행은 **demo 고정 응답 / TTS none / STT none**이다. UI는 이를 실제 AI 대화로 표시하지 않는다. API 버전은 0.2.0을 유지하며 이번 작업은 React 통합이다.

## 초기 React 통합 검증 (2026-10-31 당시 기록)

| 검사 | 결과 |
|---|---|
| Python 전체 | 59 passed |
| 기존 Node 음성 모듈 | 21 passed |
| Vitest/React | **36 passed** (2026-10-31 PR CI, 8 files) |
| Prettier / ESLint / TypeScript | 통과 |
| Ruff formatter / lint | 통과 |
| Vite 운영 빌드 | 통과, 별도 capture-worklet `.mjs` 생성 |
| Gateway wheel 빌드 | 통과 |
| Windows·Linux × Python 3.11·3.13 CI | 통과: [40874171930](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/40874171930) |
| Chromium 운영 음성 E2E | 통과: [40874172006](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/40874172006) |

로컬 검증 환경: Linux / Python 3.12 / Node 22. Starlette/AnyIO의 upstream deprecation warning 1건은 남아 있다. 로컬 Chromium 다운로드는 실패했으며 브라우저 검증은 GitHub Actions에서 수행한다.

브라우저 테스트는 테스트 전용 서버의 합성 STT/TTS와 명시적인 비무음 WAV 마이크 입력을 사용한다. 실제 AudioWorklet·업로드·전사 검토·사용자 전송·WAV 재생/RMS·모드별 기억을 검사하지만 실제 한국어 인식 품질과 모델 추론은 검사하지 않는다. 운영 Gateway에는 이 합성 공급자를 추가하지 않았다.

코드 기준 SHA: `bf6b545051a03deb1d1e38d09735e651ed601337`. 두 워크플로 모두 성공했고, `web-dist`(78,873 bytes), `gateway-wheel`(15,268 bytes) artifact가 만료되지 않은 상태로 생성됨을 API로 확인했다. 상세 실행·artifact digest는 [CI 증거 JSON](validation/react-voice-ci.json)에 기록했다. 이후 문서 전용 커밋의 검증 결과는 해당 커밋의 Actions에서 확인한다.

## 수정한 문제와 검증 방법

1. 지연 생성/모드 전환: Vitest에서 늦은 턴과 기억 응답을 반환하고 새 모드에 반영되지 않으며 턴이 취소되는지 확인했다.
2. 폴링 실패의 고아 추론: 실패 회귀 테스트를 먼저 확인하고 서버 취소 요청을 추가해 전체 14개 웹 테스트를 통과했다.
3. Windows worklet MIME: CI에서 `text/plain` 실패를 확인했다. Linux에서도 MIME 맵을 잘못된 값으로 설정해 재현한 뒤 명시적인 JavaScript 매핑으로 수정했다.
4. E2E 기억 선택자: 삭제 버튼 텍스트가 합쳐져 정확한 문자열 선택이 실패했다. 기억 listitem으로 검사 범위를 지정했다.
5. E2E 음성 입력: 422 실패를 진단 로그로 업로드 경계까지 추적했다. 기본 가상 마이크 대신 고정 WAV를 지정했고 16kHz, 7,523 frames, 비무음 PCM 업로드와 전사 검토를 확인했다.
6. E2E 재생 검사: 문자열 JavaScript 평가가 운영 CSP에 차단되어 DOM 속성 assertion으로 변경했다. 운영 CSP를 완화하지 않고 RMS 상승·0 복귀와 전체 브라우저 검증이 통과했다.


## 2026-10-30 확장·검증 완료 (합성 입력 기준)

- `scripts/windows_smoke.py`와 `windows-latest` CI 잡을 추가했다. GitHub의 Windows 실행기에서 실제 Gateway 자식 프로세스를 띄워 React 운영 빌드, JS/AudioWorklet MIME, 인증 거부, demo 턴, 비서·소개팅 기억 격리를 검사했다. **사용자 PC 실기기 검증은 아니다.**
- `apps/web/src/model3.ts`는 공식 `.model3.json` 형식의 Moc/Textures/표정/모션/LipSync 그룹을 분석하고 원격 URL·경로 탈출·위험한 이름을 거부한다. React 아바타 패널의 **모델 JSON 검사**에 연결했고 성공/오류 UI 및 모델 메타데이터 단위 테스트를 추가했다. 실제 파일 존재·라이선스·Core 초기화·WebGL 렌더링·입모양 구동을 확인하지는 않는다.
- [PR #2](https://github.com/yuilyoung/My_own_AI_assistant/pull/2)를 자동 CI 검증 뒤 squash 병합했다. 검증 대상 PR 마지막 코드 SHA는 `c4f2e283b4c15b0e082cb1efb54760c2729a311f`, 병합 SHA는 [`99eb905`](https://github.com/yuilyoung/My_own_AI_assistant/commit/99eb90522da52dd737a8c8a8a44fa1a8f767f19f)이다.
- [Web CI #47](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/40980055255) **성공**: Prettier, ESLint, TypeScript/Vite 빌드, Vitest/React **29 passed (7 files)**, 합성 STT/TTS 기반 Chromium 운영 브라우저 E2E, Windows Gateway 운영 smoke. `web-dist` artifact **80,379 bytes**, artifact ID `12943984130`.
- [Local engine CI #72](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/40980055226) **성공**: Ruff formatter/lint, gateway wheel, Windows·Linux × Python 3.11/3.13 매트릭스. Python 단위 테스트 **59 passed**, upstream 경고 1건은 남는다.
- CI의 음성·브라우저·운영 Windows 검증은 demo 및 합성 공급자를 사용한다. 사용자 PC의 실제 Ollama/MeloTTS/whisper.cpp, 마이크·스피커, 한국어 품질·30분 안정성, 공식 Cubism Core/캐릭터 렌더링은 아직 미검증이다.

## 2026-10-31 추가 구현 및 GitHub Actions 검증

- [PR #3](https://github.com/yuilyoung/My_own_AI_assistant/pull/3)을 최종 CI 성공 뒤 squash 병합했다. 구현 커밋: [b18c30b](https://github.com/yuilyoung/My_own_AI_assistant/commit/b18c30b6d26fc3dec798f70b914215f753f5a671).
- `apps/web/src/model-assets.ts`: 로컬 `.model3.json` 파싱 후 실제 참조 자산에 **동일 출처 HEAD**를 전송한다. 외부 URL·폴더 탈출·리다이렉트를 허용하지 않고, 최대 4개 동시 요청으로 제한한다. HTTP 오류/빈 파일/HTML(SPA fallback) 응답을 문제로 표시하며 중단 신호를 처리한다.
- React `AvatarInspector`에 별도 **참조 파일 접근 검사** 버튼, 정상·실패 자산 수, 최대 10개 오류 표시를 추가했다. 기존 JSON 메타데이터 검사는 그대로 유지한다.
- [Web CI #67](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41152358783) **성공**: Prettier, ESLint, TypeScript/Vite 운영 빌드, Vitest/React **36 passed (8 files)**, Chromium 합성 음성 E2E, Windows Gateway 운영 smoke. `web-dist` artifact ID **13022654704**, **81,122 bytes**, 생성 확인.
- [Local engine CI #95](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41152358736) **성공**: Ruff 검사, Windows·Linux × Python 3.11/3.13 테스트(59 passed), Gateway wheel 산출물 ID **13023801633**, **15,267 bytes**.
- **검증의 한계**: 새 검사에서 성공은 HEAD 응답 상태만 검증한다. 파일 내용, MOC3 무결성, Core/SDK 버전 호환성, 사용권, WebGL 렌더링, RMS 립싱크 동작 및 사용자 PC의 실제 STT/LLM/TTS·마이크/스피커는 미검증이다. 원본 자산은 저장소에 포함하지 않았다.

## 2026-11-01 Windows 로컬 설치 준비도 점검

- [PR #4](https://github.com/yuilyoung/My_own_AI_assistant/pull/4): `gateway.readiness_cli` 및 `scripts/check-readiness.ps1`를 추가했다. React 운영 빌드, Ollama 로컬 모델 목록·메타데이터, whisper.cpp CLI/다국어 모델 파일, MeloTTS 인증된 `/health`를 확인한다. 외부 네트워크 호출, 모델 추론, 합성·녹음, 자산 다운로드는 수행하지 않는다.
- MeloTTS 워커에 인증을 요구하는 `GET /health`를 추가하고 성공·실패·모드 비활성화·토큰 출력 방지·실제 추론 미호출을 모의 테스트한다. Windows CI에서 demo 프로필 CLI를 별도로 실행한다.
- CI 중복 실행을 줄이도록 워크플로별 최신 브랜치 실행만 남기는 concurrency 정책을 추가했다. 단, 이미 대기 중이던 과거 실행까지 소급하여 정리되는 것은 아니다.
- **검증 완료**: [PR #4](https://github.com/yuilyoung/My_own_AI_assistant/pull/4) 코드 SHA `0c54ce8e4a4ed714330dde1f7d814097ccf9dfcc`에서 [Local engine CI #132](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41259268470) **성공**: Ruff 검사·wheel 빌드, Windows/Linux × Python 3.11/3.13 테스트 **64 passed**(Linux 3.11 기준), `gateway-wheel` artifact ID **13064113012**, **18,194 bytes**. [Web CI #95](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41259268428) **성공**: Prettier/ESLint/TypeScript/Vite, Vitest **36 passed**, 합성 음성 Chromium 브라우저 E2E, Windows Gateway 운영 smoke 및 준비도 CLI. `web-dist` artifact ID **13064362738**, **81,122 bytes**. 이 두 실행은 해당 PR 코드 SHA에서 확인했으며 이후 문서 전용 커밋의 실행을 대신하지 않는다.
- 실제 Windows 사용자 PC 모델·마이크·스피커, 한국어 품질, 30분 안정성 및 공식 Live2D 렌더링은 여전히 미검증이다.

## 2026-11-02 오디오 → 아바타 브리지 구현 (SDK 실물 미검증)

- [PR #5](https://github.com/yuilyoung/My_own_AI_assistant/pull/5) 병합 (코드 병합 SHA [`212ebb5`](https://github.com/yuilyoung/My_own_AI_assistant/commit/212ebb589accc6c874d62982211ed10d2bcb7111)): `AvatarMotionBridge`가 React `Player`의 정규화 RMS(0~1)를 `AvatarAdapter.setLipSync()`로 전달하도록 연결했다. 현재 렌더러 어댑터는 **부착되지 않았으며 실제 화면에 캐릭터가 나타나지 않는다.**
- 실제 모델 JSON의 표정·모션 이름에 대해서만 의미별 매핑을 허용한다. LipSync 그룹이 없으면 립싱크를 사용하지 않는다. 중지/언로드에서 입 값을 0으로 초기화하고 지연된 SDK 로딩이 이전 세션을 되살리지 않도록 독립 단위 테스트를 추가했다.
- `AvatarInspector`가 메타데이터의 표정 이름과 유효한 모션 그룹을 표시하도록 변경했다. SDK/Core/모델 파일, 실제 WebGL, PC 마이크·스피커는 이 PR에 포함하지 않았다.
- **PR 코드 SHA `16e63dadb8482bb2283d0a77080b814ef12c3a8c` 검증:** [Web frontend CI #114](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41367987806) 성공 — Prettier, ESLint, TypeScript/Vite, Vitest **41 passed (9 files)**, 합성 STT/TTS Chromium E2E, Windows 운영 Gateway smoke. `web-dist` artifact ID **13107828306**, **81,764 bytes**, 생성 확인. [Local engine tests #156](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41367987821) 성공 — Ruff, wheel, Windows/Linux × Python 3.11/3.13; Linux 3.11에서 **64 passed, upstream 경고 1건**; `gateway-wheel` artifact ID **13108260256**, **18,194 bytes**.
- 이 두 실행은 **PR 코드 SHA 기준**이다. GitHub Actions 자체가 검증한 Windows 실행기는 사용자 PC 실기기와 다르며, 공식 Cubism SDK/Core·모델 렌더링·립싱크 실동작, Ollama/whisper.cpp/MeloTTS 실제 품질은 여전히 미검증이다.

## 남은 필수 작업

내장 SVG/WebP 캐릭터 하나·서린·이솔의 원화를 유지하고 눈 깜빡임·호흡·고개 움직임·표정 전환·RMS 입모양 및 중지 후 입 닫힘을 실제 화면에서 검증한다. 실제 Windows 사용자 PC에서 LLM/STT/TTS 추론 및 물리 마이크·스피커, 한국어 품질과 지연, 모드별 기억·권한 격리, 30분 대화·재시작·리소스 해제를 확인한다. 최신 소스와 Windows 동봉 ZIP 일치, formatter/lint/정적 분석/빌드/단위·E2E/산출물 CI를 확인한다. 모의 테스트만으로 완료 판정하지 않는다.

공식 Cubism SDK/Core와 사용권을 확인한 모델 export, 실제 어댑터와 WebGL 렌더링 검증은 선택적 확장이다. [자산 전달 안내](live2d-asset-handoff.md). 미설치는 내장 MVP 차단 요인이 아니다. macOS/Mac mini 이전, 인터넷 공개·다중 사용자 및 VAD 고도화도 후속 확장으로 분리한다.

## 게시 방식

작업을 작은 로컬 커밋으로 나누고, 일반 git push의 자격 증명 부재 때문에 연결된 GitHub Git-data API로 같은 파일 트리를 main에 반영했다. 강제 업데이트 없이 예상 head를 확인했다. 이 방식에서는 로컬/원격 커밋 SHA가 다르며 파일 트리 SHA 일치로 소스 동일성을 검증한다.


## 2026-11-03 사용자 설치 Cubism 어댑터 진입점 (실제 모델 미검증)

- [PR #6](https://github.com/yuilyoung/My_own_AI_assistant/pull/6)을 CI 검증 뒤 squash 병합했다. 구현 병합 SHA: [19723cf](https://github.com/yuilyoung/My_own_AI_assistant/commit/19723cfe444ee9e1b87e6d9eb0225b44ce82a6b3).
- `apps/web/src/licensed-avatar.ts`는 버튼 클릭에 한해 `/avatar-local/runtime/adapter.js`에서 비공개 `createAvatarAdapter(canvas)` 모듈을 가져온다. 필수 메서드를 검증하며 미설치·잘못된 계약은 오류로 처리한다. Core·Framework·모델을 다운로드하거나 리포지토리에 포함하지 않는다.
- React 모델 패널은 JSON/HEAD 점검이 모두 성공한 경우에만 로컬 어댑터 연결을 허용한다. 기존 `AvatarMotionBridge`가 재생 음성 RMS를 어댑터로 전달하며 언로드 시 해제한다. 이 연결부는 **실제 SDK를 구현하지 않으며** 모의 어댑터 테스트로 검증했다. 사용자 신뢰 코드와 라이선스가 확인된 Core·SDK·모델 export가 여전히 필요하다.
- **PR 코드 SHA `31a049b24e6255dc6072376867c37e46c335e1a2`에서 검증**: [Web frontend CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41551784582) **성공** — Prettier·ESLint·TypeScript/Vite 빌드, Vitest **47 passed (10 files)**, Chromium 합성 마이크/STT/TTS E2E, GitHub Windows 운영 Gateway smoke. `web-dist` artifact **82,376 bytes** (ID `13193715673`) 생성 확인.
- [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41551784460) **성공** — Ruff 검사 및 wheel, Windows/Linux × Python 3.11·3.13, Linux 3.11에서 **64 passed, upstream 경고 1건**. `gateway-wheel` artifact **18,194 bytes** (ID `13191697569`) 생성 확인.
- **미완료/외부 전제:** 공식 Cubism Web SDK/Core와 사용자 사용권이 확인된 캐릭터 및 실제 WebGL 렌더러 어댑터가 없으므로 아바타가 화면에 나타나거나 움직인다는 증거는 없다. Windows CI는 GitHub 호스팅 테스트 환경이며 사용자 PC의 실제 Ollama·whisper.cpp·MeloTTS·마이크·스피커 검증이 아니다. 실제 품질·지연·장시간 안정성도 미검증이다.


## 2026-11-04 모델별 표정·모션 연결 및 수동 호출 시험

- [PR #7](https://github.com/yuilyoung/My_own_AI_assistant/pull/7)을 CI 검증 후 squash 병합했다. 기능 병합 커밋: [1323095](https://github.com/yuilyoung/My_own_AI_assistant/commit/13230957b13a0144584079fb2ed6156ced8cccba).
- 기존 UI는 로컬 어댑터를 항상 빈 매핑 `{}`으로 부착하므로 실제 export의 표정/모션 그룹을 의미별로 지정할 수 없었다. 이제 모델 JSON과 동일 출처 HEAD 접근 검사를 통과하면, React에서 **중립·기쁨·걱정·놀람 / 대기·끄덕임·인사**를 실제 모델 이름에 명시적으로 연결할 수 있다. 모델에 없는 이름은 선택할 수 없다. 초기 설정은 모두 미연결이다.
- 로컬 어댑터가 성공적으로 부착되었을 때만 표시되는 테스트 버튼이 `AvatarMotionBridge.setExpression/setMotion`을 호출한다. 매핑을 바꾸면 기존 어댑터를 폐기하고 다시 연결하도록 한다. 이 동작은 모의 어댑터 기반 컴포넌트/React 테스트로 검증했으며 **공식 Cubism Core/Framework 또는 실제 모델을 포함하지 않는다.**
- **PR 코드 SHA `7595fe39809d31cf4300c760df65afca138bb046`의 검증:** [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41746757438) 성공 — Prettier, ESLint, TypeScript, Vite build, Vitest **50 passed (11 files)**, Chromium 합성 음성 E2E, Windows demo Gateway smoke. `web-dist` artifact ID `13283698229` (**83,067 bytes**) 생성 확인.
- [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41746757431) 성공 — Ruff, wheel 및 Windows/Linux × Python 3.11/3.13 매트릭스, Linux Python 3.11 기준 **64 passed, 1 warning**. `gateway-wheel` artifact ID `13283777562` (**18,194 bytes**) 생성 확인. 검증은 PR head SHA 기준이며 병합 뒤 main의 상태와 구분한다.
- **여전히 미완료:** 공식 Cubism SDK/Core 및 사용권을 확인한 캐릭터 export를 이용한 실제 WebGL 렌더러, 화면 속 표정·모션·RMS 입모양의 육안 동작 확인; 사용자 Windows PC의 Ollama·whisper.cpp·MeloTTS·마이크·스피커 통합과 한국어 품질·지연·장시간 안정성. GitHub의 Windows runner에서 통과한 demo 테스트를 사용자 실기기 검증으로 간주하지 않는다.

## 2026-11-05 로컬 SDK 비동기 로딩 취소·정리 (PR 코드 CI 검증 완료)

- `AvatarMotionBridge.attach`는 `AbortSignal`을 어댑터 `load`에 전달한다. 이전 연결 해제 시 초기화 중단을 요청하고, 늦은 로딩 성공·취소 오류가 준비 완료 상태를 다시 활성화하지 않도록 한다.
- 모델 메타데이터의 표정/모션 이름 검증이 실패해도 전달된 어댑터를 정리하며, 로컬 런타임 팩토리가 불완전한 객체를 반환하면 사용 가능한 `dispose`로 부분 생성 리소스를 정리한다.
- 신규 모의 단위 테스트는 비동기 취소·취소 후 오류·부정확한 계약 정리 경로를 검사한다. 실제 WebGL, 공식 SDK/Core, 캐릭터, 사용자 PC 음성 장치는 이번 변경에서도 미검증이다.
- **PR 코드 SHA [`cf59b91`](https://github.com/yuilyoung/My_own_AI_assistant/commit/cf59b91dbfcad78be8f10310ee736b4c8f9a616b) 기준 검증**: [Web frontend CI #153](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41940995781) **성공** — Prettier, ESLint, TypeScript/Vite 운영 빌드, Vitest/React **52 passed (11 files)**, Chromium 합성 STT/TTS E2E, GitHub Actions Windows demo Gateway smoke. `web-dist` artifact ID `13376138388` (**83,139 bytes**), 생성 확인.
- [Local engine tests #213](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/41940995547) **성공** — Ruff, wheel 패키지, Windows/Linux × Python 3.11/3.13 전체 검사. Python **64 passed**, Starlette/AnyIO 관련 upstream 경고 1건. `gateway-wheel` artifact ID `13376692263` (**18,194 bytes**), 생성 확인.
- 위 자동화는 모의 SDK/합성 음성/demo 기준이며 공식 Cubism Core의 WebGL 출력이나 사용자 소유 Windows PC의 로컬 LLM/STT/TTS·마이크·스피커를 검증하지 않는다. 이후 문서 전용 커밋은 별도 SHA이므로 검증 범위를 구분한다.

## 2026-11-06 수동 립싱크 검사·모드별 SDK 해제 (병합 및 main 검증 완료)

- [PR #9](https://github.com/yuilyoung/My_own_AI_assistant/pull/9)을 squash 병합했다. 구현 병합 커밋: [4081e52](https://github.com/yuilyoung/My_own_AI_assistant/commit/4081e522bd576696155d5efed031116b863c8c89).
- 사용권을 확인하고 **사용자가 별도로 설치한** Cubism 어댑터가 연결되며 model3에 LipSync 그룹이 있는 경우에만 수동 입모양 강도(0~1) 테스트를 제공한다. 강도값은 기존 `AvatarMotionBridge.onAudioLevel`로 전달하며, 조작 종료·포커스 이탈·닫기·언로드 시 0으로 되돌리도록 요청한다. LipSync 그룹이 없으면 해당 슬라이더를 표시하지 않는다.
- 개인 비서↔가상 소개팅 모드 전환 때 `AvatarInspector`를 다시 마운트하여 이전 모드의 어댑터·모델 검사·매핑 상태를 해제한다. 이 경로는 React의 모의 SDK 테스트로만 검증했다. 캐릭터 시각적 변화나 실제 GPU 자원 반환 검증은 **아니다**.
- 최종 PR 코드 SHA `e8772f02ccf9a694dd86167b1c874eab2cd9f979` 기준 [Web frontend CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42137704430) **성공**: Prettier·ESLint·TypeScript/Vite·Vitest **53 passed (11 files)**, Chromium 합성 음성 E2E, GitHub Windows Gateway demo smoke. [Local engine tests](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42137704417) **성공**: Ruff formatter/lint, wheel, Windows/Linux × Python 3.11/3.13, Linux 3.11에서 Python **64 passed**, upstream deprecation warning 1건.
- 병합 SHA `4081e522bd576696155d5efed031116b863c8c89` 기준 [main Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42137995991) 및 [main Python CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42137995848) **모두 성공**. main 산출물 `web-dist` **83,374 bytes** (artifact ID `13465398954`), `gateway-wheel` **18,194 bytes** (ID `13466646482`) 생성 확인.
- 기존 Prettier 실패는 포맷 자동 변경 diff를 임시 CI 진단으로 확인하고 **소스에 반영한 후 진단 단계를 제거**했다. 최종 CI는 다시 엄격한 `prettier --check`로 성공했다.
- **차단 요인/미검증:** 공식 Cubism SDK/Core, 사용권 확인된 캐릭터 모델 export 및 실제 `adapter.js` 구현이 저장소에 없다. 따라서 WebGL 캐릭터 실제 렌더링·표정·모션·립싱크 육안 확인, 사용자 Windows PC의 Ollama·whisper.cpp·MeloTTS·마이크/스피커 및 30분 안정성은 여전히 미완료다. 다음 우선순위는 해당 자산·런타임 확보 후 실제 모델로 렌더링과 취소/해제 검증, 이어서 Windows 실기기 음성 품질·성능 확인이다.

## 2026-11-07 오디오 재생 수명주기 보강 (PR #10 병합, PR CI 통과)

- 진단/React가 공유하는 `apps/diagnostics/player.mjs`에서 `AudioContext.resume()`가 대기하는 동안 사용자가 중지·모드 변경을 수행한 경우, 뒤늦은 unlock 이후 오디오를 디코딩하거나 새 소스를 만들지 않도록 generation/current 검사를 추가했다.
- 음성 재생이 자연스럽게 끝난 경우 `AudioBufferSourceNode.disconnect()`를 호출해 오디오 노드 연결을 정리한다. 명시적 중지에서는 `onended`를 해제하고 자체 정리하므로 늦은 이벤트가 상태를 건드리지 않는다.
- Node 회귀 테스트에 *resume 도중 중지*, *재생 종료의 노드 정리 및 입모양 0 복원* 두 시나리오를 추가했다. GitHub Actions의 `Local engine tests` 워크플로에서 Windows/Linux × Python 3.11/3.13 전체 및 Node 테스트가 성공했다.
- [PR #10](https://github.com/yuilyoung/My_own_AI_assistant/pull/10)을 [6162f93](https://github.com/yuilyoung/My_own_AI_assistant/commit/6162f9368eb0518ec23328534ec0296ddababeef)으로 squash 병합했다. PR head `d79d7affdec00b2a2a095b23efee5f85e2fc7652`의 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42316742803) 성공: frontend(build/formatter/lint/React/Chromium) 및 Windows demo Gateway smoke; `web-dist` 산출물 83,403 bytes (ID `13551700321`). [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42316742786) 성공: Python matrix, Ruff, Node diagnostics 테스트; `gateway-wheel` 산출물 18,201 bytes (ID `13551405808`). **이 결과는 PR head 기준이며 병합 후 main의 별도 검증과 구별한다.**
- 이번 변경은 음성 재생 lifecycle에 한정되며 공식 Cubism Core/캐릭터/로컬 `adapter.js`와 실제 WebGL 렌더링을 구현하지 않는다. 사용자 Windows PC의 마이크·스피커와 Ollama·whisper.cpp·MeloTTS 실측도 미완료다.

## 2026-11-08 WebGL 컨텍스트 손실 복구 경계 보강 (PR #11 병합·CI 통과)

- React `AvatarInspector`가 `webglcontextlost` 이벤트에 반응하도록 수정했다. 외부 SDK 어댑터를 해제하고 음성 립싱크 전달을 정지하며, 진행 중인 로컬 런타임 팩토리 작업을 취소한다. 손실 상태에서는 재연결 버튼을 비활성화하고 `webglcontextrestored` 이후 사용자 재연결을 요구한다.
- 모의 SDK 및 브라우저 이벤트 기반 회귀 테스트 **3개**를 추가했다: 연결된 어댑터 정리·입모양 0 복귀·재연결 게이트, 비동기 팩토리의 지연 응답 폐기, GPU 손실로 외부 `dispose()`가 예외를 던져도 복구 UI 유지. 이는 SDK 실제 WebGL 출력 테스트가 아니다.
- [PR #11](https://github.com/yuilyoung/My_own_AI_assistant/pull/11)을 **[8ef35aa](https://github.com/yuilyoung/My_own_AI_assistant/commit/8ef35aafa43564da5689c2ff084b0aa4ae1d222f)**로 squash 병합했다. PR head `a52091ee820dd2cb235189871198196b8b4eed4b` 기준 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42430834716) 성공: Prettier, ESLint, TypeScript/Vite 빌드, Vitest **56 passed (11 files)**, Chromium 합성 STT/TTS 브라우저 E2E 및 GitHub 호스팅 Windows Gateway demo smoke. `web-dist` 산출물 **83,648 bytes** (artifact ID `13596943110`)를 생성했다.
- 같은 PR head 기준 [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42430834784) 성공: Ruff, wheel 및 Windows/Linux × Python 3.11·3.13 매트릭스, Python **64 passed (upstream 경고 1건)**, Node 진단 **23 passed**. `gateway-wheel` 산출물 **18,194 bytes** (artifact ID `13596599153`)를 생성했다. 위 검증 결과는 PR head의 자동 테스트이며 사용자 실기기 검증이나 실제 GPU 강제 손실 검증이 아니다.
- **남은 차단 요인:** 공식 Cubism SDK/Core·사용권 확인된 캐릭터 모델·실제 `adapter.js`는 여전히 미포함. 실제 WebGL 복원·모델 렌더링·GPU 자원 반환, 사용자 Windows PC의 Ollama/whisper.cpp/MeloTTS·마이크·스피커·30분 안정성은 확인하지 않았다.

## 2026-11-09 음성 재생 시작 실패 복구 (PR #12 병합·PR CI 통과)

- `apps/diagnostics/player.mjs`: `AudioBufferSourceNode.start()` 또는 초기 분석 콜백 예외 시 오디오 소스/분석기 연결과 활성 프레임을 정리하고 입모양 레벨을 0으로 반환한다. 실패는 `play()`의 rejection으로 전파되어 React의 기존 텍스트 유지·오류 표시 경로가 작동하도록 한다.
- `apps/diagnostics/tests/player.test.mjs`: 첫 시작 실패 뒤 소스가 정리되고 다음 음성 재생이 가능한지 모의 AudioContext로 검증하는 회귀 테스트를 추가했다.
- [PR #12](https://github.com/yuilyoung/My_own_AI_assistant/pull/12)를 [4aa0a8d](https://github.com/yuilyoung/My_own_AI_assistant/commit/4aa0a8dbb32654f59e23936194952d3b7a769aee)로 squash 병합했다. PR head SHA `2b58c933bcd8dd8068bad78b986de0edcc812dbf` 기준 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42541109712) **성공**: Prettier, ESLint, TypeScript/Vite 빌드, React/Vitest **56 passed (11 files)**, Chromium 합성 음성 E2E 및 GitHub 호스팅 Windows Gateway demo smoke. `web-dist` artifact **83,704 bytes** (ID `13641472263`) 생성 확인.
- 같은 PR head 기준 [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42541109741) **성공**: Ruff formatter/lint, Gateway wheel, Windows/Linux × Python 3.11·3.13 전체 매트릭스 통과. Linux 3.11에서 Python **64 passed, upstream 경고 1건**, Node 진단 **24 passed**. `gateway-wheel` artifact **18,194 bytes** (ID `13641770866`) 생성 확인.
- 이 결과는 CI의 모의 오디오 및 GitHub Windows runner 기준이다. 실제 Windows PC의 AudioContext 시작 실패 재현, Ollama·whisper.cpp·MeloTTS, 실제 마이크·스피커, 30분 안정성과 공식 Cubism WebGL 캐릭터 출력·립싱크는 **아직 미검증**이다.

## 2026-11-10 예기치 않은 마이크 장치 종료 복구 (PR #13 병합·main CI 통과)

- `apps/diagnostics/recorder.mjs`: 녹음 중 오디오 트랙의 `ended` 이벤트를 구독해 USB 장치 분리·입력 중단·권한 철회 등의 경우 녹음과 오디오 리소스를 해제한다. 정상 중지 시에는 이벤트 핸들러도 제거하며, 취소 후 지연된 `AudioContext.resume()`가 끝나도 AudioWorklet을 다시 시작하지 않도록 검사한다.
- `apps/diagnostics/voice-input.mjs`: 예기치 않은 마이크 종료를 세션 단위 취소·오류 표시로 연결하며, 이전 세션에 속한 지연 이벤트가 새 녹음을 중단시키지 않도록 generation으로 보호한다.
- `apps/diagnostics/tests/voice.test.mjs`: 모의 마이크 트랙 종료 후 리소스 반환, UI 상태 복구, 이전 녹음의 뒤늦은 종료 알림 무시, AudioContext 재개 대기 중 취소를 검증하는 Node 회귀 테스트를 추가했다.
- [PR #13](https://github.com/yuilyoung/My_own_AI_assistant/pull/13)을 검증 대상 head `42f274cefdbf0023e8bd412f3ea20e5661c09118`에서 자동 테스트 통과 후 [7a5c601](https://github.com/yuilyoung/My_own_AI_assistant/commit/7a5c601281a3c2947947646a7918656bb067d5e5)으로 squash 병합했다. 초기 Node 테스트에서 중복 `track.stop()` 호출을 발견하고 release를 멱등적으로 수정했으며 React Prettier 오류도 정리했다.
- 병합된 코드 SHA `7a5c601281a3c2947947646a7918656bb067d5e5` 기준 [main Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42731083237) **성공**: Prettier·ESLint·TypeScript/Vite 빌드, Vitest **57 passed (11 files)**, Chromium 합성 음성 E2E, GitHub Windows Gateway demo smoke. `web-dist` artifact **83,926 bytes** (ID `13723973885`) 생성 확인.
- 같은 병합 SHA 기준 [main Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42731083528) **성공**: Ruff formatter/lint, Gateway wheel, Windows/Linux × Python 3.11·3.13 매트릭스 전부 통과. Linux 3.11에서 Python **64 passed**(upstream 경고 1건) 및 Node 진단 **27 passed**. `gateway-wheel` artifact **18,194 bytes** (ID `13725415591`) 생성 확인.
- **검증 경계:** 자동화는 모의 `MediaStreamTrack.ended`와 합성 음성·GitHub 호스팅 Windows runner 기준이다. 실제 Windows USB 마이크 분리·OS 권한 변경·한국어 STT/TTS 품질·30분 사용은 미검증이다. 공식 Cubism SDK/Core·사용권 모델·WebGL 출력·립싱크도 여전히 미완료다. 이 문서 전용 후속 커밋은 위 병합 SHA 이후이므로 CI 증거 범위를 구분해야 한다.


## 2026-11-11 AudioWorklet 비정상 종료·PCM 오류 복구 (PR #14 병합·main CI 통과)

- `apps/diagnostics/recorder.mjs`: 마이크 녹음 중 `AudioWorkletNode.processorerror`를 감지해 활성 녹음을 취소하고 스트림/오디오 컨텍스트를 정리하며 사용자 오류 알림으로 전달한다. 워크릿에서 Float32 PCM 외 데이터를 전달하거나 30초 분량을 초과하면 기존의 조용한 취소 대신 오류를 알리고 음성 입력 UI가 대기로 돌아오도록 한다. 해제 시 프로세서 오류 리스너를 제거하며, 이전 세션에서 늦게 전달된 이벤트는 generation 검사로 무시한다.
- `apps/diagnostics/tests/voice.test.mjs`: 모의 AudioWorklet 처리기 실패의 단일 오류·리소스 정리, 잘못된 PCM 자료형 및 30초 초과 샘플에 대한 복구 테스트 2개 추가. **실제 브라우저 AudioWorklet 크래시나 사용자 PC 마이크를 재현한 테스트는 아니다.**
- [PR #14](https://github.com/yuilyoung/My_own_AI_assistant/pull/14)를 head `65469b0bbb40552ee1a58c1aeeabccf06ec1e000`의 자동 검사 통과 후 [7493d2f](https://github.com/yuilyoung/My_own_AI_assistant/commit/7493d2fb0681a5f32711714d5c582f16163bbd0d)로 squash 병합했다. 병합 코드 SHA 기준 [main Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42931948151) **성공**: Prettier, ESLint, TypeScript/Vite, Vitest **57 passed (11 files)**, Chromium 합성 STT/TTS E2E, GitHub 호스팅 Windows Gateway demo smoke. `web-dist` **84,022 bytes** (artifact ID `13816463128`) 생성 확인.
- 병합 코드 SHA 기준 [main Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/42931948143) **성공**: Ruff 검사/포맷, wheel, Windows/Linux × Python 3.11·3.13 매트릭스. PR 검증 로그의 Ubuntu Python 3.11 실행 기준 Python **64 passed** 및 Node **29 passed**를 확인했다. `gateway-wheel` **18,194 bytes** (artifact ID `13816860853`) 생성 확인. **위 검사 수치는 PR head의 로그에 기반하며 main 실행의 개별 테스트 수를 재인용한 값은 아니다.**
- 실제 SDK/Core·사용권이 확인된 캐릭터 모델 및 `adapter.js` 기반 WebGL 렌더러는 여전히 미구현이며 가짜 렌더러를 제공하지 않는다. 사용자 Windows PC에서 실제 Ollama, whisper.cpp, MeloTTS, 마이크·스피커, 음성 지연·한국어 품질, 30분 안정성, SDK 모델 동작도 미검증이다.
- **다음 작업:** 공식 Cubism 5 SDK for Web의 버전 및 모델 사용 조건을 확인하고 로컬에 원본 SDK/Core와 실행용 모델 export를 설치한 다음, 신뢰할 수 있는 비공개 `adapter.js` 구현과 실제 캐릭터/입모양/모션 시각 시험을 수행한다. 사용자 PC 접근이 가능해지면 Windows 마이크/스피커 및 로컬 STT/TTS/LLM 연동 검증을 실시한다.


## 2026-11-12 예약된 오디오 animation frame 세대 격리

- 이전 음성 재생의 RAF 콜백이 이미 브라우저 실행 큐에 들어간 상태에서는 `cancelAnimationFrame` 이후에도 늦게 호출될 수 있다. 과거 콜백이 `Player.stop()`을 호출하면 뒤이어 시작한 새 음성까지 중단될 가능성이 있어, **재생 generation 불일치 시 현재 플레이어를 건드리지 않고 반환**하도록 수정했다. 현재 재생의 `isCurrent()`가 false라면 기존처럼 재생을 중단한다.
- `apps/diagnostics/tests/player.test.mjs`에 이미 예약된 구 세대 RAF를 새 재생 시작 후 강제로 호출하는 회귀 테스트를 추가했다. 모의 AudioContext 및 수동 실행 콜백을 사용한다.
- GitHub Actions Node/React/Python 및 운영 빌드 결과와 병합 SHA는 별도 검증 후 기록한다. 실제 Windows 스피커, 구독 모델, 공식 Cubism 렌더링/립싱크, 사용자 PC 30분 장시간 실행은 이 변경으로 확인되지 않는다.


### PR #16 병합 및 CI 증거 (2026-11-12, 검증 후 기록)

- PR [#16](https://github.com/yuilyoung/My_own_AI_assistant/pull/16)은 리뷰 대상 최종 코드 SHA `841e6316e41e3b3a377dac4a22b8cb077ff8669b`의 CI 전체 성공 이후 squash 병합했다. 병합 SHA: [ea7a2be](https://github.com/yuilyoung/My_own_AI_assistant/commit/ea7a2be0d6e2eb47e4530f590a3aba4965609b95). 앞선 PR #15는 동일 작업의 구버전으로 닫았고 병합하지 않았다.
- [PR Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43131598614) **성공**: Prettier, ESLint, TypeScript, Vite 운영 빌드, Vitest/React **57 passed**, 합성 음성 Chromium E2E, GitHub Windows Gateway demo smoke. `web-dist` 산출물 **84,023 bytes**.
- [PR Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43131598677) **성공**: Python Ruff 형식·lint, Windows/Linux × Python 3.11/3.13 전체 매트릭스, Python **64 passed (upstream 경고 1건)**, Node **31 passed**, `gateway-wheel` 생성.
- [병합 후 main Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43131783559) **성공**, `web-dist` **84,023 bytes**. [병합 후 main Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43131783617) **성공**, `gateway-wheel` **18,194 bytes**. 이 실행들은 병합 커밋 `ea7a2be` 기준이며 본 증거 문서 커밋의 검증을 대신하지 않는다.
- **실제 동작 경계:** 구 세대 RAF와 현재 턴의 무효화에 관한 테스트는 모의 브라우저 오디오 장치 기반이다. 공식 Cubism Core/SDK/캐릭터 자산, 실제 Live2D WebGL 렌더링과 립싱크, 사용자 Windows PC의 Ollama·whisper.cpp·MeloTTS·마이크·스피커/30분 안정성 검증은 여전히 미완료다.


## 2026-11-13 오디오 워크릿 비유한·빈 PCM 조기 차단

- `apps/diagnostics/recorder.mjs`: AudioWorklet에서 Float32Array의 빈 샘플이나 NaN·Infinity를 포함한 PCM 조각을 전달하면 **WAV 인코딩을 기다리지 않고** 즉시 녹음을 취소한다. 기존의 잘못된 자료형·30초 초과 데이터 차단과 같은 오류/UI 복구 경로를 사용한다.
- `apps/diagnostics/tests/voice.test.mjs`: 기존 자료형/길이 회귀 테스트를 빈 조각·NaN·Infinity 입력으로 확장하고 모의 스트림 해제 및 오류 전달을 검사한다. 실제 Windows 마이크 불량 재현이나 한국어 STT 품질을 검증한 것은 아니다.
- [PR #17](https://github.com/yuilyoung/My_own_AI_assistant/pull/17): head `9af0e30c230e338a71099fc84574c4f361d3ba09`의 CI 성공 뒤 squash 병합. 기능 병합 SHA [75376a2](https://github.com/yuilyoung/My_own_AI_assistant/commit/75376a2e0ac3fb178d3f85a1b145a106ec55ae8b).
- [PR Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43339255179) **성공** — Prettier, ESLint, TypeScript/Vite, Vitest **57 passed (11 files)**, 합성 STT/TTS 기반 Chromium E2E, GitHub Windows Gateway demo smoke; `web-dist` **84,043 bytes**.
- [PR Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43339255325) **성공** — Ruff, Python **64 passed/1 warning**, Node 음성·진단 **31 passed**, Windows/Linux × Python 3.11/3.13, `gateway-wheel` **18,194 bytes**.
- 병합 SHA 기준 [main Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43339491773) 및 [main Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43339491771) **모두 성공**. main의 `web-dist` **84,043 bytes**, `gateway-wheel` **18,194 bytes** 생성 확인. 아래 기록을 추가하는 문서 전용 커밋의 CI와 별도임.
- **미완료:** 공식 Cubism SDK/Core 및 사용권 확인 모델, 실제 WebGL 캐릭터 렌더러와 립싱크, 사용자 Windows PC Ollama·whisper.cpp·MeloTTS·마이크·스피커 및 30분 안정성 시험. GitHub Windows runner의 합성 검사는 실기기를 대체하지 않는다.


## 2026-11-14 비공개 Cubism 어댑터 콜백 오류 격리 (PR #18 병합·main CI 통과)

- `apps/web/src/avatar-motion.ts`: 사용자 설치 `setLipSync`, `setExpression`, `setMotion`에서 예외가 발생하면 브리지 상태를 먼저 비활성화하고 `dispose`를 시도한다. 이때 GPU 정리 자체가 실패해도 오류를 처리하여 음성 애니메이션 콜백이 예외를 밖으로 전파하지 않도록 보강했다. 수동 표정/모션 명령은 원본 오류를 UI에 전달한다.
- `apps/web/src/AvatarInspector.tsx`: 사용 중 SDK 콜백 실패로 연결이 끊어지면 이전의 '초기화 완료' 표시 대신 오류 원인과 재연결 안내를 표시한다.
- 모의 SDK가 립싱크·수동 모션·입모양 초기화에 실패하거나 GPU 정리 시 예외를 던지는 회귀 테스트 및 React 연결 상태 표시 테스트를 추가했다. **공식 SDK, 실제 캐릭터 파일 또는 사용자 Windows 실기기가 없어 시각적 렌더링·GPU 손실 재현·실제 TTS/STT 장치 시험은 수행하지 않았다.**
- [PR #18](https://github.com/yuilyoung/My_own_AI_assistant/pull/18)은 최종 head `5f01dd4605d35433e0e2a3a742e199874d2fd8ff`의 자동 테스트가 전체 통과한 뒤 squash 병합했다. 기능 병합 SHA: [e9e5dd3](https://github.com/yuilyoung/My_own_AI_assistant/commit/e9e5dd3b57f68259c139a2038ef5b79f18c66ff6). 초기 Prettier 형식 실패는 정확한 diff를 확인한 뒤 원본 테스트 파일에 적용하고 임시 진단 CI 단계를 제거했다.
- 최종 PR head 기준 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43536452322) **성공** — Prettier·ESLint·TypeScript/Vite, React/Vitest **61 passed**, 합성 STT/TTS Chromium E2E 및 GitHub Windows Gateway demo smoke. `web-dist` **84,181 bytes**. [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43536452353) **성공** — Ruff, Windows/Linux × Python 3.11/3.13 전체 매트릭스, Python **64 passed/1 warning**, Node 진단 **31 passed**, `gateway-wheel` **18,194 bytes**.
- 병합 SHA `e9e5dd3` 기준 [main Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43536678756) 및 [main Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43536678737) **모두 성공**. main artifact: `web-dist` **84,181 bytes** (ID `14090830082`), `gateway-wheel` **18,194 bytes** (ID `14090690223`). 이후 문서만 갱신한 커밋과는 검증 SHA를 구분한다.
- Live2D 공식 [Cubism SDK for Web 다운로드](https://www.live2d.com/ko/sdk/download/web/) 페이지는 2026-04-02의 Cubism 5 SDK for Web R5를 안내한다. 다운로드 시 Proprietary/Open Software 계약 확인 및 직접 동의가 필요하고, [Cubism Core](https://docs.live2d.com/en/cubism-sdk-manual/cubism-core/)는 공개 GitHub 소스에 없으며 SDK 패키지에 포함된다. 실제 모델 사용 허가도 별도로 확인해야 한다.
- **MVP 미완료/실기기 미검증:** 공식 SDK/Core·사용권 확인 캐릭터·실제 `adapter.js`와 사용자 Windows PC의 Ollama/whisper.cpp/MeloTTS·마이크·스피커·30분 안정성 시험이 필요하다. 모의 SDK 예외 처리는 실제 GPU 리소스 복구나 캐릭터 렌더링 검증이 아니다.

## 2026-11-15 비공개 SDK 종료 예외 격리 (자동 검증 진행 중)

- `apps/web/src/avatar-motion.ts`: 로컬 SDK의 `setLipSync(0)` 또는 `dispose()`가 예외를 던져도 **브리지를 먼저 비활성화**하고 `dispose()`를 한 번 시도하며, 정리 예외는 밖으로 전파하지 않고 `lastFailure`에 남긴다. 기존 SDK 콜백 오류가 있으면 원본 원인을 보존한다.
- 모델의 표정·모션 매핑이 유효하지 않을 때 부분 생성 어댑터의 `dispose()`가 실패하더라도 **원래 매핑 오류**를 반환한다. SDK `load()` 실패를 정리 오류로 덮어쓰지 않는다.
- `apps/web/src/avatar-motion.test.ts`에 리소스 정리 양쪽 예외, 로딩 실패+정리 예외, 잘못된 매핑+정리 예외를 재현하는 모의 SDK 회귀 테스트 3개를 추가했다.
- **검증 증거:** [PR #19](https://github.com/yuilyoung/My_own_AI_assistant/pull/19)는 최종 코드 head `06f8b13eb0c063828b90a2a9e164e00f4f8b72f9`의 [Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43659816826) 및 [Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43659816799)가 모두 성공한 뒤 [97338d3](https://github.com/yuilyoung/My_own_AI_assistant/commit/97338d3b2524d701b13e654a4e3920198ddd9f87)으로 squash 병합했다. 초기 PR 실행은 기존 WebGL cleanup 경고 테스트와 새 `detach()` 동작 간 불일치로 실패하여 UI가 `lastFailure`를 사용하도록 수정했고, 후속 lint 실패도 수정한 뒤 재검증했다. 최종 PR Web CI에서는 Prettier·ESLint·TypeScript/Vite, React/Vitest **64 passed**, Chromium 합성 음성 E2E와 GitHub Windows Gateway demo smoke가 성공했다. Local engine CI는 Ruff, Python **64 passed/1 warning**, Node 진단 **31 passed**, Windows/Linux × Python 3.11·3.13 전체 매트릭스 통과. 병합 SHA 기준 [main Web CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43659943300), [main Local engine CI](https://github.com/yuilyoung/My_own_AI_assistant/actions/runs/43659943355)도 **둘 다 성공**했고 `web-dist` **84,243 bytes** (artifact ID `14140215032`)와 `gateway-wheel` **18,195 bytes** (ID `14139945665`) 생성을 확인했다. 이 증거는 병합된 기능 코드 SHA 기준이며 뒤이은 문서 전용 커밋의 CI 증거와 구분한다.
- **여전히 미완료:** 공식 Cubism SDK/Core 및 사용권 확인 모델 export, 실제 `adapter.js`와 캐릭터 WebGL 출력·립싱크, 사용자 Windows PC의 Ollama·whisper.cpp·MeloTTS·마이크/스피커 및 30분 통합 검증. 모의 GPU 정리 오류는 실제 GPU 드라이버 오류 재현이 아니다.


## 2026-11-17 로컬·클라우드 전환 구현 검증

로컬 Ollama와 클라우드 Chat Completions를 명시적으로 선택하고 서비스별로 세션·기억·메모를 분리하는 구현을 추가했습니다. API 키는 서버에만 보관하며, 미설정/실패 시 데모나 다른 제공자로 자동 대체하지 않습니다. 기본 SVG 아바타와 기존 라이선스 Live2D 연결 화면을 선택할 수 있으며, Live2D 파일은 `ASSISTANT_AVATAR_DIR`로 동일 출처 제공이 가능합니다.

작업 환경에서 서버 테스트 140개와 프론트엔드 테스트 98개, 포맷·정적 검사·운영 웹 빌드가 통과했습니다. Chromium의 모의 제공자를 사용해 로컬→클라우드→로컬 전환, 서비스별 기억 분리, 녹음/전사 검토/재생을 확인했습니다. Docker 빌드와 컨테이너 API 인증/미설정 제공자 거부를 확인했습니다. 이는 실제 유료 LLM이나 실제 Windows 장치, 공식 SDK·캐릭터의 Live2D 표시를 검증한 결과가 아닙니다. Render의 실제 배포 완료 여부와 사용자 키·모델 호출은 별도로 확인해야 합니다.

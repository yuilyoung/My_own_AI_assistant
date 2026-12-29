# AI 비서 빌드 검증과 운영 승인

최종 확인 지점은 `Verified release gate`다. [워크플로](../.github/workflows/web-ci.yml)의 엔진 검사 네 개는 기존 보호 규칙과 같은 표시 이름으로 실행한다. 네 작업은 공통 YAML 단계와 각 실행 환경의 독립 증거를 사용한다. 이 변경은 운영 자격 증명이나 배포 권한을 요구하지 않는다. **현재 운영 작업은 비활성이다. 기존 Render 서비스의 자동 배포는 별도 설정이므로 이 변경만으로 멈추지 않는다.**

## 어떤 실행을 신뢰하는가

- 모든 PR은 병합 예상 커밋을 검증한다. PR의 결과는 `pr-only`이며 운영 후보가 될 수 없다. PR 코드에는 운영 환경·비밀·쓰기 권한을 전달하지 않는다. 공급자 테스트는 모의 입력을 사용한다.
- 정식 후보는 `yuilyoung/My_own_AI_assistant`의 `main` 푸시에서 동일한 워크플로·SHA·run ID·실행 차수로 검증한 결과다. 병합 전에는 아래 보호 규칙을 실제 적용해야 한다. 파일만으로 작성자를 신뢰할 수는 없다.
- 엔진 검사 네 개는 Ubuntu와 Windows 각각 Python 3.11·3.13 및 Node 22를 사용한다. 테스트 전체 성공과 필수 그룹 8개 전부 통과를 요구한다. 기존 개인용 소프트웨어 채점 기준은 유지한다.
- 품질 작업은 actionlint, Ruff, wheel을 담당한다. 웹 작업은 Prettier, ESLint, Vitest, TypeScript, Vite, ZIP 일치, 영상 검사와 Chromium 합성 음성 흐름을 실행한다. 시간에 민감한 갤러리는 자체 프로세스에서 먼저 실행한다. 나머지 파일도 필수다. 기존 아바타 스튜디오 브라우저와 Windows 설치·기동·펫·합성 음성 검사까지 총 8개 작업이다.
- 필수 단계와 작업의 누락·실패·취소·건너뜀, 체크아웃 불일치, 중복 ID, 다른 실행 차수, 해시 불일치가 있으면 진입을 거부한다. 실패 시 **전체 작업 다시 실행**을 선택한다. 한두 작업만 재실행하면 기존 성공 증거가 다른 차수에 속한다.
- Docker 이미지는 SHA로 태그하고 리비전을 표시한다. ZIP 원본 SHA-256, tar SHA-256, Docker 이미지 ID, 웹 ZIP SHA-256, manifest의 정규화된 해시를 구별한다. 레지스트리 digest는 아직 없다. 같은 소스를 재빌드해도 외부 기반 이미지·간접 의존성에 따라 산출물이 달라질 수 있다.

## 격리 QA 및 보존

검증한 이미지 아티팩트 ID 한 개만 해당 실행에서 원본 그대로 내려받는다. 외부 파일 해시·내부 manifest·tar·태그를 검증한 뒤 로드한 이미지 ID와 리비전을 재확인한다. 별도 러너에서 재빌드하지 않는다. 네트워크가 없는 읽기 전용 컨테이너와 임시 저장소만 쓴다.

1. 기본 `my-assistant` 명령이 시작되어 내부 루트가 200, 인증 없는 상태 API가 401인지 확인한다. 임시 인증 문자열은 실행마다 임의 생성한다.
2. 같은 이미지 안에서 계측한 Gateway의 TCP 요청으로 웹 파일 전체와 MP4 구간을 확인한다. 테스트 클라이언트로 원격 호스트 검사를 보완한다. 데모·역할 격리·첫 대화·서버 재시작 후 이력·유료 접근 차단을 확인한다. 임시 SQLite를 폐기한다. 외부 공급자 요청은 금지한다.
3. 이 검사는 한 이미지의 재기동 확인이다. 이전 운영 릴리스로 실제 복구하거나 결제·음향·실물 Windows 장치를 확인하지 않는다.

| 보관 | 포함하는 산출물 |
| --- | --- |
| 3일 | `assistant-image-{sha}-{attempt}` ZIP. image.tar와 manifest.json |
| 7일 | 실행 차수를 붙인 acceptance JSON 4개, gateway-wheel, web-dist, browser-report, windows-pet, windows-synthetic-voice-report |
| 14일 | 원본 단일 파일 `isolated-qa-{attempt}.json`과 `verification-{sha}-{attempt}` ZIP 내 verification.json |

이미지 보관 기한이 지나거나 필수 증거가 누락되면 새 전체 검증이 필요하다. 실제 대화·계정·로컬 데이터·개인 모델·토큰·전체 작업 디렉터리는 업로드하지 않는다. 비용은 Windows 실행 분과 이미지 저장 공간이 주된 항목이다. 첫 원격 실행 전에 Actions 한도와 사용량을 확인한다.

## 검토자가 직접 다시 확인하기

1. GitHub에서 최신 보호된 main의 push 이벤트와 이 워크플로, 모든 필수 작업 및 gate 성공, 아티팩트 ID와 digest를 대조한다. 오래된 후보, PR, 다른 실행, 승인 후 바뀐 HEAD를 거부한다. 검토용 값은 파일 외부의 신뢰할 수 있는 실행 화면과 API에서 얻는다.
2. 검증한 커밋을 깨끗하게 체크아웃한다. 별도 폴더에 verification.json, isolated-qa-{attempt}.json, raw-artifact/ 아래 압축을 풀지 않은 이미지 ZIP 한 개를 둔다. QA 파일은 줄바꿈을 바꾸지 않는다.
3. Python 3.11 이상에서 아래 명령을 사용한다. SHA는 전체 40자리, digest는 GitHub의 **이미지 아티팩트** SHA-256이다.

```sh
python scripts/delivery.py review --packet "$PACKET" --sha "$SHA" \
  --run-id "$RUN_ID" --attempt "$ATTEMPT" --image-digest "$IMAGE_ARTIFACT_DIGEST"
```

검증기는 네트워크 및 Docker 없이 증거 파일의 내부 일치성과 입력값을 대조한다. 검토에서는 ZIP 내부의 이미지 해시를 스트리밍으로 계산하므로 이미지 tar를 디스크에 다시 쓰지 않는다. 격리 QA에서 Docker에 로드할 때만 tar를 푼다. 검토용 실행 ID·SHA·digest는 GitHub에서 별도로 확인한다. 성공해도 `manual-approval-required`, `production_enabled=false`다. 수동 실행 버튼이나 환경변수로 승인을 대신할 수 없다.

## 운영 전환 순서

1. **원격 반영 전** [기존 Render 서비스](https://dashboard.render.com/web/srv-dbndkiff3r2c738c5arg)의 Auto-Deploy가 Off인지 확인한다. 진행 중 배포, 미리보기, 저장소 웹훅과 외부 배포 자동화를 점검한다. After CI Checks Pass는 건너뛴 작업이나 승인 요구를 대신하지 못한다. 연결 브랜치 `deploy/render-web`에는 직접 푸시하지 않는다.
2. `main`과 `deploy/render-web`의 음성 입력·취소·전사·지연 관련 차이를 검토한 전용 PR로 정리한다. 서비스 후보 및 별도 실사 작업은 따로 검토하고 통합 후 ZIP을 다시 빌드해 전체 검증한다. 승인 대상 ref는 최종적으로 main 하나로 고정한다.
3. 양쪽 브랜치에 직접 푸시·강제 푸시·우회를 차단한다. 리뷰와 최신 커밋 재승인, GitHub Actions 출처의 필수 `Verified release gate`, 워크플로·검증 코드·Dockerfile 변경의 독립 검토를 요구한다. 현재 필수 검사 8개 이름을 유지한다. 초안 PR에서 같은 이름과 발행 앱이 확인된 뒤 최종 gate의 필수 등록과 실패 시 병합 차단을 검증한다. PR 미리보기의 비용과 워크플로 쓰기 권한이 확인된 뒤에만 초안을 연다.
4. 요금제와 권한이 허용하면 관리자가 미리 `production` 환경을 만들고 허용 브랜치를 main으로 명시한다. 일용님의 실제 GitHub 계정 한 명만 필수 승인자로 지정하고 자기 승인 및 관리자 우회를 금지한다. 다른 권한자가 실행해야 한다. 별도 실행자가 없거나 보호를 확인할 수 없으면 운영 단계를 계속 잠근다. 처음부터 환경 이름만 참조하면 보호 없이 환경이 생성될 수 있다.
5. 현재 Git 기반 Render 빌드는 같은 SHA라도 새 이미지를 만든다. 기존 사설 레지스트리·접근 범위·비용과 Render의 digest 고정 승격 지원이 확인되기 전에는 이미지 푸시와 자동 승격을 사용하지 않는다. 추후 승인된 별도 변경에서만 검증한 tar를 재빌드 없이 비공개 저장소에 등록하고 registry digest 및 이미지 ID를 대조한다. 해당 digest의 QA와 일용님의 승인을 받은 후 운영 재검증 작업에서 최신 main, 실행, 만료, 환경 규칙, 대상 서비스 ID와 digest를 다시 확인한다. 일치하지 않으면 중단한다. 이 변경에는 운영 API 호출이 없다.
6. 승인자는 저장소·SHA·run·attempt·QA·이미지 ID·artifact digest·registry digest·직전 정상 배포와 복구 허용 범위를 한 기록으로 확인한다. 보호 환경이 없으면 접근을 제한한 수동 변경 기록과 별도 실행자 검토를 사용하고, 동일 이미지 검증이 불가능하면 승격하지 않는다. 소스 재빌드 방식 전환은 별도 승인과 새 QA가 필요하다.
7. 승인된 승격 후 Render의 실제 live 배포, 서비스 ID와 승인된 이미지, `https://my-own-ai-assistant.onrender.com/` 200, 미인증 상태 API 401, 데모 진입·미디어·비용 이상 여부를 확인한다. 장애 시 추가 승격을 중지하고 복구 승인 범위 안에서 직전 정상 배포의 가용성과 데이터 호환성을 확인한 뒤 Render의 Rollback을 사용한다. 같은 헬스 검사를 반복하고 Auto-Deploy는 Off로 유지한다. 디스크 없는 환경의 배포 복귀로 데이터가 복구되지는 않는다.

## 로컬 검증

`requirements-dev.txt` 설치 후 `python -m pytest -q services/gateway/tests/test_delivery.py services/gateway/tests/test_delivery_workflow.py services/gateway/tests/test_qa_release_container.py`로 검증 규칙을 확인한다. Docker BuildKit에서 별도 신뢰 체인이 필요한 조직만 빌드에 `--secret id=build_ca,src=/etc/ssl/certs/ca-certificates.crt`처럼 공인 인증서 번들을 일시 제공한다. TLS 검증을 해제하거나 개인 키를 사용하지 않는다.

[GitHub 환경 보호](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) · [Render 배포 설정](https://render.com/docs/deploys) · [Render 롤백](https://render.com/docs/rollbacks)

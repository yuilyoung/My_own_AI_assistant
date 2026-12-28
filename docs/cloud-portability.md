# 로컬 AI 비서의 공개 시작 페이지와 선택형 기억 백업

## 배치

Windows의 `Start.cmd`와 로컬 Gateway가 대화, 마이크, STT/TTS, 영상과 장치의 SQLite 데이터를 처리합니다. Vercel과 Cloudflare에는 같은 작은 시작 페이지를 쓸 수 있습니다. 이 페이지의 **PC에서 AI 비서 열기**는 실행 중인 같은 Windows PC의 `http://127.0.0.1:8765/`로 이동합니다. 포트를 바꿨거나 바탕화면 펫을 쓰는 경우에는 프로그램에서 표시한 주소를 사용하세요.

시작 페이지는 정적 HTML/CSS입니다. 브라우저 연결, 토큰 붙여넣기, 미디어 재생, 전송 양식이나 애널리틱스를 포함하지 않습니다. 브라우저는 페이지 출처를 PC 앱으로 넘기지 않습니다. 개인 비서의 기존 Gateway는 토큰을 동일 출처의 `/api`에만 보내며 Host와 Origin을 검증합니다. 뜯어낸 React 앱을 정적 호스팅하면 그 앱이 정적 사이트의 `/api/status`로 연결 토큰을 보내므로 정적 페이지의 번들만 사용합니다. 브라우저의 HTTPS 전용 설정이 로컬 링크를 막으면 `Start.cmd`가 직접 여는 탭을 이용하세요.

Supabase 옵션은 **사용자가 직접 고른 비서 기억 한 건**을 별도 백업 테이블에 보관합니다. Gateway는 백업을 자동 조회하거나 대화 프롬프트에 포함하지 않습니다. 실제 대화 기록·소개팅 기억·메모·원음·영상·구매자 계정은 전송 대상에서 제외됩니다. Supabase 연결이 끊겨도 PC의 기억과 대화는 계속 동작합니다.

## 플랫폼 선택

| 선택 | 맞는 역할 | 승인 전 확인할 점 |
| --- | --- | --- |
| Windows Gateway | 실제 로컬 대화, GPU·음향 사용, SQLite | 실제 PC에서 설치, 마이크와 스피커, 대화 중단과 첫 음향 지연을 확인합니다. |
| 기존 Render Docker | 보존 중인 운영 서비스 및 서버 데모 | 기존 커밋 자동 배포 Off와 운영 SHA를 유지합니다. Free 인스턴스 중지·재시작 때 로컬 파일이 사라질 수 있으므로 영속 사용자 데이터나 매출을 의존시키기 전에 저장소와 롤백을 승인받습니다. |
| Vercel 정적 시작 페이지 | Vercel을 쓰는 개인 평가, 유료 서비스는 승인된 상업 플랜 | 프로젝트 Root Directory에 `deploy/assistant-launcher`를 지정해야 설정이 적용됩니다. 상위 저장소 파일 포함을 끄고, 새 경로의 Git 자동 배포도 끕니다. 기존 다른 프로젝트의 설정은 해당 파일로 보호되지 않습니다. Hobby는 개인·비상업용입니다. |
| Cloudflare Pages 또는 Workers Static Assets | 무료 로컬 검증을 거친 작은 공개 안내·설치 입구 | Pages는 여기의 `public/`만 올립니다. Workers의 `wrangler.json`도 정적 자산만 지정합니다. 외부 트리거, 접근 대상, 실제 요금제와 프로젝트 매핑을 확인한 뒤 별도 승인을 받습니다. |
| Supabase Auth·Postgres | 동의받은 비서 기억 한 건씩 수동 복사 | 대상 비운영 프로젝트와 Auth 사용자 ID를 확인합니다. Free의 활성 프로젝트 두 개는 계정 범위입니다. 별도의 브랜치 환경 비용과 자동 마이그레이션 동작을 반드시 구분합니다. |

공식 제한은 [Vercel 가격](https://vercel.com/pricing), [Vercel Hobby 범위](https://vercel.com/docs/plans/hobby), [Vercel 파일 및 함수 제한](https://vercel.com/docs/limits), [Cloudflare Pages 한도](https://developers.cloudflare.com/pages/platform/limits/), [Workers 가격](https://developers.cloudflare.com/workers/platform/pricing/), [Render Free 저장소 제한](https://render.com/docs/free#ephemeral-filesystem), [Supabase 가격](https://supabase.com/pricing)에 있습니다.

- Vercel Hobby의 CLI **소스 업로드** 한도는 100 MB입니다. 기존 앱의 빌드 웹 파일은 220개 약 129.8 MB였고 Windows ZIP은 별도입니다. 이 수치를 Git 기반 빌드의 업로드 한도와 동일시하지 않습니다. Functions의 Fluid Compute WebSocket 지원은 공식 문서에 있으며, 별도 연결 상태 및 한도에서의 재접속이 필요합니다. 현재 Gateway에는 WebSocket 서버가 없고 HTTP 폴링을 유지합니다. [Vercel 제한](https://vercel.com/docs/limits#static-file-uploads) · [WebSockets](https://vercel.com/docs/functions/websockets)
- Cloudflare Pages Free는 사이트당 20,000개, 자산 파일당 25 MiB 제한이 있습니다. 작은 안내 페이지만 공개 후보에 포함합니다. Workers Free는 요청 100,000건/일과 호출당 CPU 10ms 조건입니다. Durable Objects는 조정된 상태에 대한 옵션입니다. Cloudflare Containers는 Workers Paid와 사용 요금이 필요하며 현재 Windows·GPU 워커의 대체 대상으로 검증되지 않았습니다. [Pages 한도](https://developers.cloudflare.com/pages/platform/limits/) · [Workers 제한](https://developers.cloudflare.com/workers/platform/limits/) · [Durable Objects 요금](https://developers.cloudflare.com/durable-objects/platform/pricing/) · [Containers 요금](https://developers.cloudflare.com/containers/pricing/).
- 한국어 첫 음향, 60fps, 실제 모바일과 Windows 설치·장치 준비 시간은 여기의 로컬 소프트웨어 검사로 증명할 수 없습니다. 데이터·음성 관련 변경을 Edge 라우팅의 지연 개선으로 계산하지 않습니다.

## 로컬에서 시작 페이지 검증

저장소 루트에서 다음 명령으로 Vercel 설정의 헤더를 적용한 로컬 정적 서버를 띄우고, 실제 Gateway로 이동하는 흐름을 검사합니다. Python 개발 환경의 Playwright, Chromium, 이전에 검증한 웹 빌드 또는 새 `apps/web/dist`가 필요합니다. 앱의 기본 루프백 포트 8765를 잠시 사용하므로 현재 사용자 앱을 실행 중이라면 별도 테스트 환경을 쓰세요.

```sh
python scripts/cloud_launcher_smoke.py --chromium /usr/bin/chromium
```

검증한 Wrangler를 설치한 환경에서는 각 터미널에서 다음을 실행할 수 있습니다. CI나 로컬 모드에는 계정 토큰을 주입하지 않습니다.

```sh
(cd deploy/assistant-launcher && \
  WRANGLER_SEND_METRICS=false WRANGLER_SEND_ERROR_REPORTS=false CLOUDFLARE_CF_FETCH_ENABLED=false \
  wrangler dev --local --ip 127.0.0.1 --port 8787 \
  --config wrangler.json --show-interactive-dev-session=false)
python scripts/cloud_launcher_smoke.py --chromium /usr/bin/chromium \
  --launcher-url http://127.0.0.1:8787
```

[Wrangler 로컬 개발](https://developers.cloudflare.com/workers/wrangler/commands/workers/#dev) · [Pages 분기 빌드 제어](https://developers.cloudflare.com/pages/configuration/branch-build-controls/) · [Vercel 프로젝트 설정](https://vercel.com/docs/project-configuration/vercel-json) · [Vercel Git 자동 배포 제어](https://vercel.com/docs/project-configuration/git-configuration#turning-off-all-automatic-deployments)

## 비서 기억 한 건의 백업

`local_private`에 있는 비서 기억만 읽습니다. 먼저 PC 앱에서 LLM 서비스를 로컬로 선택하고 **기억 저장**을 사용하세요. 데모나 소개팅에서 남긴 기억은 이 백업 명령에 나타나지 않습니다. 앱의 데이터 디렉터리를 정확히 지정합니다.

```powershell
$assistantPython = Join-Path (Get-Location) ".venv\Scripts\python.exe"
$env:PYTHONPATH = Join-Path (Get-Location) "services"
& $assistantPython -m gateway.memory_backup list-local --data-dir .local-data
```

승인된 Supabase 프로젝트에만 `deploy/supabase/migrations/20261228013600_assistant_memory_backups.sql`을 적용합니다. SQL은 Git 연동의 기본 마이그레이션 경로에 배치하지 않았습니다. 실제 프로젝트에 적용하려면 담당자의 스키마 변경 승인이 필요합니다. 시작 페이지나 Vercel·Cloudflare의 공개 환경에는 Supabase 설정이 필요하지 않습니다. 운영 Gateway에도 이 설정을 추가하지 않습니다.

```powershell
$env:ASSISTANT_SUPABASE_PROJECT_REF = '<승인한 프로젝트 ref>'
$env:ASSISTANT_SUPABASE_PUBLISHABLE_KEY = '<해당 프로젝트의 publishable 키>'
& $assistantPython -m gateway.memory_backup backup --data-dir .local-data '<선택한 기억 UUID>'
& $assistantPython -m gateway.memory_backup list-cloud
& $assistantPython -m gateway.memory_backup delete-cloud '<삭제할 복사본 UUID>'
```

1. 클라우드 명령은 프로젝트 설정과 대화형 터미널을 확인한 뒤 선택한 로컬 기억을 읽습니다. 설정이 없거나 출력을 파일로 보내면 명령을 중단합니다. 오프라인에서도 `list-local`을 실행할 수 있습니다. 같은 프로젝트의 기존 Auth 로그인에서 발행한 본인의 **비익명 사용자 액세스 토큰**은 명령의 숨김 입력에만 넣습니다. 이 후보는 Auth 가입·로그인 화면을 추가하지 않습니다. 프로젝트 서비스 키, 갱신 토큰, Gateway 토큰은 이 입력에 쓰지 않습니다.
2. CLI는 먼저 목적지와 선택한 내용을 표시합니다. `CONNECT` 확인 뒤 Supabase Auth가 검증한 계정 ID를 보여주고, `BACKUP` 확인 뒤 ID와 텍스트만 보냅니다. 사용자 아이디는 데이터베이스에서 `auth.uid()`로 정합니다. 안전하게 표시할 수 없는 로컬 텍스트는 복사하지 않습니다. 이미 서버에 이런 텍스트가 있다면 목록에 그 ID와 표시 생략 안내를 남겨 삭제할 수 있게 합니다.
3. 동일 사용자·기억 ID의 재시도는 기존 복사본을 유지합니다. 목록은 사용자별 50건 단위입니다. 로컬에서 지운 기억의 클라우드 사본은 `delete-cloud`로 별도 삭제합니다. 클라우드 삭제는 로컬 기억에 영향을 주지 않습니다. Auth 계정 삭제 시 관계형 테이블은 연쇄 삭제합니다. 로그, 서비스 관리자 접근 및 공급자의 백업·삭제 보관은 별도 정책입니다. 선택한 텍스트는 앱에서 별도로 암호화하지 않고 HTTPS로 Supabase에 전달합니다.
4. 외부 전송 목적, 저장 위치와 기간, 삭제 방법을 서비스 고지에 반영하세요. 출시 초기에는 민감한 정보의 백업을 허용할 법적 근거, 상업 플랜 비용, 권한 분리와 사고 대응을 실제로 검토해야 합니다. [Supabase 일반 요금](https://supabase.com/docs/guides/platform/billing-on-supabase) · [API 키와 시크릿](https://supabase.com/docs/guides/getting-started/api-keys) · [RLS](https://supabase.com/docs/guides/database/postgres/row-level-security) · [브랜치 비용](https://supabase.com/docs/guides/platform/manage-your-usage/branching)

## 발행 전 점검표

1. GitHub 저장소와 Vercel·Supabase·Cloudflare의 정확한 프로젝트/계정 매핑, 자동 푸시·PR 프리뷰와 Supabase 스키마 배포 트리거를 소유자 권한에서 확인합니다. GitHub 비용 한도는 해당 외부 공급자의 비용까지 제한하지 않습니다. Render 자동 배포와 기존 운영 SHA를 재조회합니다.
2. Vercel에서 상용 여부와 플랜, Root Directory와 Git 자동 발행 Off를 확인합니다. Cloudflare를 검토할 때는 계약·요금, Pages 빌드 연결 또는 Workers 전용 배포 중 한 경로를 선택합니다. 실제 런타임과 데이터는 분리하고 비운영 프리뷰 접근자를 정합니다.
3. Supabase의 프로젝트 여유와 과금, Auth 회원가입 정책과 리디렉션, 새 스키마의 grant/RLS, 개인정보 처리를 승인받습니다. 기존 unrelated 앱 DB를 공동 사용하지 않습니다. 실행 시 비운영 프로젝트에만 적용하고 서로 다른 두 테스트 계정의 읽기/쓰기/삭제, 누락 권한 실패, 가격과 종료 후 복구를 확인합니다.
4. 해당 후보의 원격 CI와 격리 QA가 성공하고 승인자가 동일 SHA를 확인한 뒤 별도 운영 배포 승인을 받습니다. 실서버 배치에는 후보·직전 정상 이미지의 digest, 헬스와 첫 대화, 사용자 데이터 복구·삭제 절차, 롤백 결과가 필요합니다. 사용자 결제, 운영 비밀, 도메인과 DNS 변경은 별도 승인이 필요합니다.

## 유료 서비스에 앞서 확인할 사항

초기 공개 체험 범위는 작은 설치 입구와 기존 제품의 고정 데모로 한정할 수 있습니다. Windows 사용자는 자신의 장치 모델을 구성해 계속 쓸 수 있습니다. 이용권 판매를 시작하려면 상업 플랜, 비용 상한, 사용자별 인증과 허용 기능, 결제 성공·취소·만료·환불, 개인 데이터 삭제와 연락 창구를 시험해야 합니다. 기존 로컬 이용권 발급 흐름과 Supabase의 기억 백업 계정은 서로 다른 기능입니다. 이번 설정은 결제, 이용권 발급 자동화, 운영 데이터 가져오기 기능을 연결하지 않습니다.

## Supabase 정책을 로컬로 확인하기

`deploy/supabase/tests/pglite_auth_fixture.sql`은 비어 있는 테스트 데이터베이스에 합성 Auth 역할과 함수를 만듭니다. PGlite 0.6.4에서 이 fixture, 마이그레이션, `deploy/supabase/tests/assistant_memory_backup_roles.sql` 순서로 실행합니다. fixture는 호스팅된 데이터베이스에 적용하지 않습니다. 브라우저에서 만든 합성 기억을 로컬 CLI로 조회하는 검사와 Python MockTransport 검사도 별도로 실행합니다.

```sh
python -m pytest -q services/gateway/tests/test_memory_backup.py services/gateway/tests/test_cloud_launcher.py
```

이 검사는 PostgreSQL 정책과 클라이언트의 요청 경계를 확인합니다. 실제 Supabase Auth의 토큰 발급, 프로젝트의 PostgREST 설정과 권한, 호스팅 프리뷰는 소유자가 승인한 비운영 환경에서 검증합니다.

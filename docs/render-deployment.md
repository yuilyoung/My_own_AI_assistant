# Render에서 외부 브라우저로 접속

공개 주소의 첫 화면에는 사진 카드 여섯 장과 2D 프로필 세 장이 표시됩니다. 사진을 누르면 해당 인물의 전신 영상이 열리고, 인사·자기소개·대화 샘플을 토큰 없이 재생할 수 있습니다. Docker 이미지는 카드 사진, 한국어 음성을 담은 동영상과 선택 가능한 3D 모델을 웹 앱과 함께 제공합니다. 실제 대화와 기억은 연결 토큰으로 보호합니다. 공개 사이트의 AI 대화에는 아래에 설명한 서버 측 OpenAI 호환 API 설정이 필요합니다. Claude 구독 연결은 Windows 설치본에서 로컬 Claude Code로 사용합니다. [Windows 설치](../README.md#바로-설치하고-실행하기)

1. Render Web Service에 GitHub의 `deploy/render-web` 브랜치를 연결합니다. 기존 서비스는 Settings에서 연결된 브랜치를 확인합니다.
2. Web Service의 Language/Runtime은 Docker, Root Directory는 비워 두고 Dockerfile Path는 `./Dockerfile`로 지정합니다. 빌드·시작 명령은 Dockerfile을 사용합니다.
3. Environment에서 다음 값을 설정합니다.
   - `ASSISTANT_PUBLIC_ORIGIN`: Render가 서비스에 지정한 정확한 `https://서비스명.onrender.com` 주소. 끝에 `/`를 넣지 않습니다. 이름만으로 주소를 추측하지 말고 Render 표시 주소를 확인합니다.
   - `ASSISTANT_TOKEN`: 비밀번호 관리자로 생성한 무작위 64자리 영숫자. 채팅이나 Git에 저장하지 않습니다.
   - `LLM_PROVIDER`: `demo`
   - `TTS_PROVIDER`: `none`
   - `STT_PROVIDER`: `none`
   - `PORT`: `10000`
4. 테스트에 사용할 플랜의 비용을 확인하고 배포합니다. 자동 배포가 꺼져 있으면 **Manual Deploy → Deploy latest commit**을 실행합니다. 해당 서비스의 **Events**에서 **Live**인 커밋과 GitHub의 `deploy/render-web` 커밋을 대조합니다. Health Check Path를 지정한다면 `/`를 사용합니다. `/api/status`는 인증이 필요합니다.
5. 공개 주소의 `/`를 열어 사진 카드 여섯 장이 먼저 표시되는지 확인합니다. 도윤의 카드를 눌러 **인사말 듣기**로 전신 인사와 한국어 음성을 확인한 뒤 이솔의 카드로 전환해 이전 음성이 멈추는지 확인합니다. **미리보기 형식**에서는 영상과 3D 모델을 전환할 수 있습니다. 실제 비서 서버에 연결할 때는 외부 브라우저 주소창에 `https://실제주소/#token=설정한토큰`을 직접 입력합니다. 토큰은 배포 로그에 출력하지 않습니다.

**보안 경계:** HTTPS는 Render 프록시가 제공해야 합니다. 앱의 직접 HTTP 포트를 외부에 공개하지 마세요. 공개 바인딩에서 위조된 localhost Host는 비루프백 접속자로부터 거부하지만, 이것만으로 HTTPS 우회 또는 직접 포트 노출 위험이 해결되지는 않습니다. 서비스 인증 토큰은 TLS 연결에서만 입력하세요.

첫 배포 뒤 주소를 확인할 수 있는 UI라면 환경 변수에 실제 주소를 넣고 다시 배포해야 합니다. 주소를 변경할 때도 이 값을 함께 바꿉니다.

기본 디스크는 임시 저장소입니다. 재시작·재배포 시 대화가 사라질 수 있습니다. 계속 사용하려면 Render 영구 디스크를 `/app/.local-data`에 연결하고 비용을 확인하세요. 실제 AI 응답은 `CLOUD_API_KEY`, `CLOUD_MODEL`을 추가하고 `LLM_PROVIDER=cloud`로 설정하거나 웹에서 클라우드 API를 선택합니다. 다른 호환 API는 `CLOUD_BASE_URL`도 설정하세요. [로컬·클라우드와 아바타 설정](local-cloud-services.md)을 참고하세요.

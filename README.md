# 전신 캐릭터의 Blender 원본

인사 동작을 수정하려면 [새 허리 숙여 인사의 Blender·GLB 동작 원본](creator/standing-greeting-actions.zip)을 받으세요. 여섯 인물의 시작 자세, 허리를 숙이고 돌아오는 관절 키를 Blender에서 열 수 있습니다. [실제 앱에서 비교한 인사](https://github.com/yuilyoung/My_own_AI_assistant/blob/main/docs/design/standing-greeting-verification.md)

하나·이솔·서린·도윤·지후·현우의 모델, 모션과 비교 화면을 담았다. 앱에서 쓰는 전신 GLB는 [앱 소스](https://github.com/yuilyoung/My_own_AI_assistant/tree/main/apps/web/src/models3d)에 있다.

| 작업 | 열 파일 |
| --- | --- |
| 인물의 얼굴·옷·신발·전신 골격 편집 | [creator 폴더](creator)의 인물별 `*-editable-character.zip`을 풀어 Blender에서 연다. |
| 초당 30개 자세로 만든 동작과 골격 편집 | [편집용 모션 파일](creator/cast-editable-motion.zip) |
| 사진과 소스 메시부터 다시 만들기 | [제작 설명](creator/README.md)과 같은 폴더의 공통·ICT·인물별 제작 입력 ZIP |
| 한국어 대화 장면과 전신 동작 보기 | [인물별 30fps 영상](motion) |
| 앱에서 보이는 여섯 전신 모델 | [실제 브라우저 화면](comparison/fullbody-app.webp) |
| 실제 화면 표시 속도와 1초 최소 프레임 | [데스크톱·모바일 72개 측정 결과](comparison/frame-pacing) |
| 정수리·손끝·신발이 화면에 들어오는 범위 | [전신 구도 검증](comparison/full-figure-framing.md) |
| 생성 기준 사진과 렌더링 비교 | [여섯 명 전신 비교](comparison/native-six-reference-comparison.webp) |

각 파일의 GitHub 보기 화면에서 **Download raw file**을 선택하면 ZIP과 동영상을 내려받을 수 있다.

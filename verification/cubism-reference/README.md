# Haru 관절 곡선 재생 측정

Haru의 공식 30fps 손인사와 인사 동작에서 파라미터 곡선을 1/60초마다 평가했다. 머리·몸통·팔·손의 값은 각 모델에 부여된 파라미터 단위다. `haru-curves.json`은 첫 음·양 정점과 3.433초·3.500초의 값을 기록한다. 두 시간의 차이는 60Hz에서 네 구간이다. 공식 Framework의 JSON 검사와 곡선 평가기를 호출했다. 모델 정점의 변형과 최종 픽셀은 이 검사 범위 밖이다.

재현 시 앱의 웹 개발 의존성이 설치된 환경에서 아래 명령을 실행한다. `APP`은 앱 체크아웃, `SOURCE`는 이 브랜치를 가리킨다. 샘플러를 노출하기 위한 한 줄은 임시 Framework 사본에서만 필요하다.

```bash
WORK=$(mktemp -d)
git clone -q https://github.com/Live2D/CubismWebFramework.git "$WORK/framework"
git -C "$WORK/framework" checkout -q d4da0aa07e47d2c1e4f5fa7ea6047861ea5e5d0b
for motion in 06 26; do
  curl -fsSL "https://raw.githubusercontent.com/Live2D/CubismWebSamples/b1de66b0b1f1cb881d95fb6158622aeb6a2827bd/Samples/Resources/Haru/motions/haru_g_m$motion.motion3.json" -o "$WORK/m$motion.json"
done
printf '\nexport { evaluateCurve as sampleStudyCurve };\n' >> "$WORK/framework/src/motion/cubismmotion.ts"
cp "$SOURCE/verification/cubism-reference/sample-haru.ts" "$WORK/framework/sample-haru.ts"
"$APP/apps/web/node_modules/.bin/esbuild" "$WORK/framework/sample-haru.ts" --bundle --platform=node --outfile="$WORK/study.cjs"
node "$APP/scripts/import-nizima-bow.mjs" "$WORK/m26.json" --actor isol --head ParamAngleY=-22 --body ParamBodyAngleY=-7 --from 1 --to 4.5 --out-dir "$WORK/derived"
HARU_NATIVE_BOW="$WORK/derived/isol.json" node "$WORK/study.cjs" "$WORK/m06.json" "$WORK/m26.json"
```

1.00–4.50초 구간은 짧게 끄덕이고 두 번째로 깊게 숙인 뒤 두 축 모두 원래 0으로 돌아온다. 211개 프레임에서 몸통은 146번, 머리는 150번에 가장 깊다. 공식 곡선과 파생 곡선의 422개 값에서 최대 정규화 오차는 0.000000496 미만이었다. 이전에 시험한 3.10–3.95초 구간의 마지막 값은 시작보다 머리 +6.33, 몸통 +6.20 파라미터 단위 높았다. 두 방향의 종료 오차를 확인하면 이 구간은 제외된다.

`haru-native-stage.json`은 임시 웹 체크아웃을 빌드하여 실제 첫 방문 화면의 2D 배우 선택과 인사 버튼을 Chromium Playwright로 실행한 결과다. 위 `isol.json` 한 파일을 임시 앱의 `apps/web/src/recorded-bows/`에 복사하고 `npm --prefix apps/web run build`를 실행한다. 아래 명령으로 원화를 불러와 정확히 60Hz 간격으로 시간을 진행하며 12, 72, 150, 180, 225번 프레임의 SVG 머리·몸통 각도를 읽을 수 있다. 웹 앱에 내장된 샘플을 재생하는 기본 하나·서린도 같은 시각에 측정한다.

```bash
python "$SOURCE/verification/cubism-reference/preview_native.py" "$APP/apps/web/dist" "$WORK/haru-native-stage.json"
```

공식 Git blob은 m06 `b03be909a778b2fc8f976ab0f197b9cad6eff078`, m26 `0b1b05d86a82975b6dcd2bad343a724d7350131f`이다. [Framework 서브모듈 지정](https://github.com/Live2D/CubismWebSamples/tree/b1de66b0b1f1cb881d95fb6158622aeb6a2827bd) · [CubismMotion 곡선 평가](https://github.com/Live2D/CubismWebFramework/blob/d4da0aa07e47d2c1e4f5fa7ea6047861ea5e5d0b/src/motion/cubismmotion.ts#L204)

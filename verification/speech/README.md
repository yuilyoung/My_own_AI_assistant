# 한국어 영상 입 모양 검수

검사 대상은 여섯 배우의 최종 `video/<actor>/{greeting,intro,dialogue}.mp4`다. FFmpeg로 MP4의 오디오 트랙을 디코딩하고, 원본 한국어 녹음과 파형·지연을 비교한다. 화면 검사는 OpenCV가 디코딩한 H.264 프레임에서 독립적으로 얼굴 특징점을 검출한다. 실제 발성·쉼 사이의 입술 간격 차이, 눈·코를 기준으로 정렬한 입 중심의 좌우 이동, 음성 에너지와 입 움직임의 대략 시차가 결과에 포함된다.

검사 스크립트를 제작 작업 폴더의 `qa/speech` 아래에 둔다. 앱 저장소에서 명령을 실행하거나 `CAST_QA_REPO`를 앱 저장소 위치로 설정한다. 제작 작업 폴더는 `CAST_QA_WORK`로 지정할 수 있다. Python에 MediaPipe 0.10.x의 solutions API, OpenCV, NumPy, SciPy, Pillow가 필요하다. `ffmpeg`와 `ffprobe`는 PATH에서 실행할 수 있어야 한다.

```sh
export CAST_QA_REPO=/path/to/My_own_AI_assistant
export CAST_QA_WORK=/path/to/cast-motion-v2
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

python "$CAST_QA_WORK/qa/speech/watch.py"
python "$CAST_QA_WORK/qa/speech/report.py"
python "$CAST_QA_WORK/qa/speech/plot_traces.py"
```

`watch.py`는 인코딩이 끝난 파일을 검사하고 18개가 모두 확인되면 종료한다. 특정 파일만 검사하려면 `python qa/speech/analyze.py video/hana/greeting.mp4`를 실행한다. 파일별 JSON에 최종 MP4의 SHA-256을 기록한다. 재실행하면 해시가 바뀐 영상을 다시 검사한다. 대표 프레임과 수치 추적 결과는 `measured/`에 저장한다.

한국어 받아쓰기 검사는 저장소의 `scripts/align_cast_speech.py`와 같은 sherpa-onnx 한국어 Zipformer를 재사용한다. 이 단계의 환경에는 `sherpa_onnx`가 필요하다. 압축을 푼 `sherpa-onnx-zipformer-korean-2024-06-24` 폴더로 `CAST_QA_ASR_MODEL`을 설정한다.

```sh
export CAST_QA_ASR_MODEL=/path/to/sherpa-onnx-zipformer-korean-2024-06-24
python "$CAST_QA_WORK/qa/speech/decode_korean.py"
python "$CAST_QA_WORK/qa/speech/report.py"
```

`report.md`는 사람용 표이고 `results.json`에는 수치와 측정 범위, `korean-asr.json`에는 실제 MP4에서 받아쓴 음절과 시각이 있다. 전신 구도에서 입술은 몇 픽셀 너비여서 한 프레임이나 개별 음소의 판독에는 오차가 있다. 가려진 얼굴이나 쉼이 짧은 샘플은 검출률·프레임 수와 함께 읽는다. 음성 인식기의 이름이나 조사 받아쓰기 오류는 원본 파형 비교와 함께 판단한다.

이 검수에서 사용한 한국어 음성 인식 런타임은 sherpa-onnx 2.0.3이다. 모델 압축 파일 SHA-256은 `24bd409318f389cd2de0e295eb1acf91f4e8dfcc0d650490dd2a01f5b50d2c77`이다. [공식 모델 배포](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-zipformer-korean-2024-06-24.tar.bz2)

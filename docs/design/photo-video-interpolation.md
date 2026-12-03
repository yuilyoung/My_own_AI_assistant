# 전신 영상의 30fps 보간 재현

15fps로 만든 전신 포즈 가이드 사이의 홀수 프레임을 사전학습된 RIFE v4.6으로 추론한다. 입력 가이드가 인물의 외모, 골반과 어깨 움직임, 발 위치, 시선과 한국어 입 모양을 결정한다. RIFE는 이웃한 두 RGB 프레임에서 중간 시점의 흐름과 가림을 추정한다. 움직임이 크거나 손이 옷깃을 가릴 때는 가이드를 보면서 손가락과 소매가 뒤섞이는지 확인해야 한다. 출력 영상의 시점과 옷 뒷면은 가이드 사진에서 볼 수 있는 범위에 한정된다.

## 도구 준비

제작 데스크톱에 Python 3.11 이상, Pillow, FFmpeg와 ffprobe를 설치한다. 공식 20221029 릴리스에서 운영체제에 맞는 압축 파일을 풀어 실행 파일과 같은 패키지의 `rife-v4.6` 디렉터리를 사용한다. Linux 제작본에 사용한 파일은 다음 값으로 확인할 수 있다. [공식 배포 파일](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029)

| 파일 | SHA-256 |
| --- | --- |
| rife-ncnn-vulkan-20221029-ubuntu.zip | `1e2c7ee7fa7daa326542d50622f0afedc80cf6f1858bda411d16385ffa5cdf68` |
| rife-v4.6/flownet.param | `724569596bcd1e7b9fa50455c604777ebed99746d2ef40aa86e31b5725f1053c` |
| rife-v4.6/flownet.bin | `f334ed2260149ce0188a6dcf049844e8b0cdd912e01cbcfb63553157d2508958` |

원본 RIFE 연구 코드에는 Megvii Inc.의 MIT 라이선스가 있고, ncnn 구현과 가중치를 담은 위 배포본에는 nihui의 MIT 라이선스 파일이 함께 있다. 이 배포본의 모델 폴더는 `flownet.param`과 `flownet.bin` 두 파일로 구성되어 있다. 출력 영상을 웹과 Windows 앱에 넣으며 제작용 추론 실행 파일과 가중치는 공식 배포본에서 별도로 받는다. [원본 프로젝트 라이선스](https://github.com/hzwer/ECCV2022-RIFE/blob/main/LICENSE) · [ncnn 배포본 라이선스](https://github.com/nihui/rife-ncnn-vulkan/blob/20221029/LICENSE)

## 클립 한 개 만들기

가이드 디렉터리에 같은 크기의 `0000.png`, `0002.png`, `0004.png` 순서로 RGB 전신 이미지를 준비한다. 숫자는 최종 영상의 0부터 시작하는 프레임 번호다. 제작 해상도는 384×640이며 CPU 실행 파일의 행 경계에 맞도록 가로·세로를 32의 배수로 맞춘다. 설치 경로와 입력 디렉터리를 지정해 실행한다.

```sh
python scripts/interpolate_cast_guides.py \
  keys/isol/greeting output/isol/greeting.mp4 audit/isol/greeting.json \
  --binary /opt/rife/rife-ncnn-vulkan --model /opt/rife/rife-v4.6
```

`N`개 가이드로부터 `N−1`개 중간 프레임을 추론한다. 각 가이드가 인코딩 직전의 짝수 프레임과 픽셀 단위로 일치해야 한다. CLI의 마지막 반복 프레임을 제외하고 30fps H.264 무음 영상으로 쓴다. 한국어 대사의 입 모양과 쉼은 가이드 제작 단계에서 정하고 동일 대사 오디오를 이후 패키징 단계에서 결합한다. 완성된 JSON에는 실행 파일·가중치·가이드와 출력의 SHA-256, 실제 프레임 수, 앞뒤 가이드와 픽셀이 다른 중간 프레임 수 및 단순 중첩과 다른 중간 프레임 수가 기록된다. 이 숫자는 픽셀 변화의 검사이며 입 모양의 정확성이나 얼굴 유사도를 점수화하지 않는다.

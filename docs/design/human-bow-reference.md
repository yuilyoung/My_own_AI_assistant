# 서서 고개 숙여 인사하는 사람의 움직임

CMU Graphics Lab의 `113_02 Bow`에서 사람은 발을 거의 제자리에 두고 골반을 뒤로 보내며 허리를 깊이 굽힌다. 몸통이 가장 낮아지는 부근에서 움직임이 느려지고, 올라올 때는 몸통이 먼저 펴져도 고개는 잠시 아래를 향한다. 이 사례는 큰 절에 가까울 정도로 깊다. 앱에서 일상 인사를 만들 때 참고할 부분은 각도의 크기보다 골반과 발이 균형을 잡는 방식, 정점 부근의 감속, 머리와 몸통이 펴지는 순서다. [동작 목록](https://github.com/una-dinosauria/cmu-mocap/blob/09a07f54f3bbb58797325f009282d0b2048a2871/cmu-mocap-index-text.txt#L2086-L2091) · [113_02 관절 데이터](https://github.com/una-dinosauria/cmu-mocap/blob/09a07f54f3bbb58797325f009282d0b2048a2871/data/113/113_02.bvh)

![한 사람의 인사를 여섯 시점에서 측면으로 투영한 그림과, 골반에서 어깨 및 머리에서 정수리 방향의 기울기를 시간에 따라 그린 그래프](human-bow-landmarks.webp)

| 첫 실측 자세 이후 | 골반에서 어깨까지 전방 기울기 | 머리에서 정수리까지 전방 기울기 |
| --- | ---: | ---: |
| 0.50초 | 20° | 25° |
| 0.75초 | 44° | 69° |
| 1.00초 | 71° | 108° |
| 1.50초 | 102° | 143° |
| 2.25초 | 43° | 89° |
| 2.75초 | 2° | 19° |

머리 기울기는 1.508초에 143.20°, 몸통은 1.542초에 101.85°로 최대였다. 두 정점은 120Hz에서 네 프레임 차이가 난다. 몸통이 최대 기울기의 90% 이상인 구간은 1.242~1.800초이며 그 안에서도 서서히 움직였다. 가장 깊이 숙였을 때 골반은 시작 위치에서 신장의 9.9% 뒤로, 2.1% 아래로 이동했다. 동작 전체에서 왼쪽과 오른쪽 발가락 관절의 위치 변화는 각각 신장의 0.53%, 3.75%까지였다. 같은 목록의 `111_02 Bow`에서는 한쪽 다리를 들어 올려 왼쪽 발가락이 신장의 70%까지 이동했다. 두 발을 놓고 하는 인사의 발 위치는 `113_02`를 참고했다. [111_02 비교 데이터](https://github.com/una-dinosauria/cmu-mocap/blob/09a07f54f3bbb58797325f009282d0b2048a2871/data/111/111_02.bvh)

**측정 방법.** `113_02`의 530개 프레임 중 변환기가 추가한 첫 T자세를 빼고 남은 529개를 사용했다. 프레임 간격은 0.0083333초다. 각 관절에 BVH의 Z·Y·X 회전 순서와 고정 오프셋을 적용하고 부모부터 자식까지 세계 좌표를 구했다. 처음 12개 실측 프레임의 양쪽 어깨 방향을 바닥에 투영해 측면 좌표계를 만들고 발끝 방향을 앞으로 정했다. 골반 중심(`Hips`)에서 양쪽 `Arm` 관절의 중점까지, 머리(`Head`)에서 그 끝점까지의 두 방향을 측면에 투영했다. 수직선에서 앞쪽으로 기운 각도의 첫 12프레임 중앙값을 각각 뺐다. 표의 값은 이 기준 대비 변화량이며, 신장은 시작 자세의 정수리와 양쪽 발가락 평균 높이 차이로 근사했다. 조회한 BVH의 SHA-256은 `ec649ab14591024b80d3d6514ae25c2898411357e22c1fe2c90ae5855042deee`다. [변환 방법 및 원본 프레임 속도](https://github.com/una-dinosauria/cmu-mocap/blob/09a07f54f3bbb58797325f009282d0b2048a2871/READMEFIRST.txt)

**2D 연출과의 대조.** Live2D Haru `m26`의 실제 30fps 모션 파일에서는 몸통 `ParamBodyAngleY`의 음의 키가 3.433초에 −7, 고개 `ParamAngleY`의 음의 키가 3.500초에 −22다. 되돌아오는 양의 키도 몸통 3.900초(+9), 고개 3.967초(+12)로 두 프레임 어긋난다. 이 값은 모델 전용 파라미터다. 2D에서는 턱이 옷깃 쪽으로 돌아오는 프레임, 3D에서는 골반·어깨·정수리와 발바닥의 궤적을 직접 비교해야 어떤 단계에서 움직임이 어색한지 찾을 수 있다. [Haru 모션 원본](https://github.com/Live2D/CubismWebSamples/blob/b1de66b0b1f1cb881d95fb6158622aeb6a2827bd/Samples/Resources/Haru/motions/haru_g_m26.motion3.json) · [이솔의 손인사 측정](isol-greeting-benchmark.md)

CMU는 연구·상업 프로젝트에서 데이터를 무료로 사용할 수 있다고 명시하며, BVH 변환자 Bruce Hahne도 추가 제한을 두지 않았다. 위 그림은 해당 관절 좌표를 투영해 새로 그렸다. The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217. Haru 자료에는 Live2D Free Material License와 해당 모델의 사용 조건이 적용된다. 여기에는 관찰한 키의 시점과 파라미터 값만 인용했다. [CMU 출처 및 이용 조건](https://github.com/una-dinosauria/cmu-mocap/blob/09a07f54f3bbb58797325f009282d0b2048a2871/READMEFIRST.txt#L169-L184) · [Live2D의 샘플 모델 이용 조건](https://github.com/Live2D/CubismWebSamples/blob/b1de66b0b1f1cb881d95fb6158622aeb6a2827bd/LICENSE.md#L43-L62)

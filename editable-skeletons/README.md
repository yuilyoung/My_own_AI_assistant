# 60fps Blender 골격 동작

각 .blend는 앱에서 회전해 볼 수 있는 3D 인물의 편집용 골격이다. Blender 4.3의 Action Editor에서 idle, nod, wave, bow, point, tilt, speak를 선택해 본다. 1프레임이 동작 시작이고 각 인물의 발과 손은 해당 인물의 체형에 맞춰져 있다. 실사 영상은 같은 브랜치의 production 디렉터리에서 별도로 제작한다.

앱의 GLB를 변경한 뒤 편집용 골격을 다시 만들려면 그 앱 버전에서 아래 명령을 실행한다. 세 번째 경로에는 이전 .blend 또는 이 디렉터리의 .blend를 사용한다. 스크립트가 각 동작의 다섯 시점에서 Blender와 glTF의 골반·목·머리·손·발 위치와 회전을 비교한 뒤 저장한다. [이전 30Hz 편집 원본](https://github.com/yuilyoung/My_own_AI_assistant/blob/7706c2bec2cb20fd2a573354838b55aa3c824a98/creator/standing-greeting-actions.zip)

```bash
ACTOR=seorin
MODEL="apps/web/src/models3d/$ACTOR.glb"
blender -b -t 1 --python-exit-code 1 -P scripts/sync_editable_body_actions.py -- \
  "$MODEL" "$MODEL" "/path/to/editable-skeletons/$ACTOR.blend" "/tmp/$ACTOR.blend"
```

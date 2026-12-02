# OpsPilot-X 웹 승인함 시연

이 장면은 Stageshow의 `Stage`, `Window`, `Collapse`와 커서 스크립트를 사용합니다. `hero-demo` 예제의 이름 붙은 조작 대상과 장면 전환 구조를 참고했습니다. 승인함의 원문, 충돌 잠금과 규정 변경 줄, 독립 승인 영수증을 합성 데이터로 재현합니다. [Stageshow](https://benji.org/stageshow) · [사용한 키트 버전](https://github.com/benjitaylor/skills/tree/299140fafd08df55a9c234e610c3f64af3f45531/stageshow) · [MIT 라이선스](stageshow/LICENSE)

## 편집과 재생

```powershell
pnpm --dir web dev --port 5192
```

브라우저에서 [로컬 시연](http://127.0.0.1:5192/demo/)을 열면 커서 흐름이 재생됩니다. 장면과 타이밍은 [`approval-demo.tsx`](approval-demo.tsx), 화면 배치는 [`approval-demo.css`](approval-demo.css)에서 편집합니다. 작은 화면에는 358×608px 구성을 사용하고, 모션 감소를 활성화하면 영수증 장면을 정지 화면으로 표시합니다.

```powershell
pnpm --dir web exec tsc --project demo/tsconfig.json
$stageshowRepo = 'C:/path/to/benjitaylor-skills'
node "$stageshowRepo/stageshow/scripts/film.mjs" http://127.0.0.1:5192/demo/ --select .ss-stage --width 1280 --gate
```

같은 촬영 명령을 `--width 390`으로 실행해 좁은 화면의 텍스트와 조작 대상도 확인합니다. 배포용 GIF는 1100×640px 장면의 `source`, `conflict`, `diff`, `receipt`, `export`, `complete` 마크를 기준으로 확인합니다. [README용 GIF](../../docs/portfolio/opspilot-web-demo.gif)

## 검증 결과

16초 GIF와 MP4의 전체 프레임을 디코딩하고, Chrome에서 MP4 재생과 주요 장면 이동을 확인했습니다. 390px 화면에서도 원문, 충돌 비교, 영수증, 내보내기 장면을 확인했습니다. 실시간 390px 자동 리허설은 프레임 수집 공백으로 판정을 보류했고, 요청 영역과 알림의 간격 및 좁은 화면의 패널 전환에 관한 지적을 기록했습니다.

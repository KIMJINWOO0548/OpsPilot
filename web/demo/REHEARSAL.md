# OpsPilot-X Stageshow 시연

[운영 코파일럿 MP4](../../docs/portfolio/opspilot-web-demo.mp4) · [README용 GIF](../../docs/portfolio/opspilot-web-demo.gif) · [데스크톱](../../docs/portfolio/opspilot-web-preview.png) · [모바일](../../docs/portfolio/opspilot-web-preview-mobile.png) · [기본 승인함 v1](../../docs/portfolio/opspilot-approval-demo.gif)

## 로컬 재생

Node.js 24와 pnpm 11을 사용합니다. 저장소 루트에서 실행합니다. 이미 웹 의존성을 준비했다면 첫 줄을 생략합니다.

```powershell
pnpm --dir web install --frozen-lockfile
pnpm --dir web dev --port 5192 --strictPort
```

- [운영 코파일럿 v2](http://127.0.0.1:5192/demo/)는 [장면과 커서 동작](copilot-demo.tsx), [스타일](copilot-demo.css)에서 편집합니다. 1080×648 화면과 740px 미만에서 사용하는 360×698 구성이 있습니다. 모션 감소 환경에서는 정정된 원문과 보류 권고를 표시합니다.
- [웹 승인함 v1](http://127.0.0.1:5192/demo/approval.html)은 [기존 장면](approval-demo.tsx)과 [스타일](approval-demo.css)을 사용합니다. 모션 감소 환경에서는 승인 영수증을 표시합니다.

두 페이지는 Vite 개발 서버에서만 재생합니다. [Stageshow](https://benji.org/stageshow)의 `Stage`와 커서 스크립트로 합성 화면을 구성했습니다. 서버 계정, API, DB, 워커를 사용하지 않습니다. 실제 요청과 증빙을 확인하려면 [로컬 코파일럿 실행 절차](../../docs/DEPLOYMENT.md#로컬-코파일럿-합성-작업공간)를 따릅니다.

## 영상과 정지 미리보기 만들기

[렌더러](render.mjs)는 저장소의 Stageshow 가상 시계를 사용합니다. 별도 터미널에서 아래 명령을 실행합니다. Chrome과 Playwright가 필요합니다. `web`에서 `playwright` 모듈을 찾을 수 없다면 이미 준비한 Playwright 또는 Playwright Core의 `index.mjs`를 가리키는 파일 URL을 `OPSPILOT_BROWSER_PLAYWRIGHT`에 지정합니다. 영상 인코딩에는 H.264 인코더가 있는 FFmpeg가 필요합니다.

```powershell
pnpm --dir web exec tsc --project demo/tsconfig.json
$out = Join-Path $env:TEMP ('opspilot-film-' + [guid]::NewGuid().ToString('N'))
node web/demo/render.mjs "$out" --film
```

기본 주소는 `http://127.0.0.1:5192/demo/`입니다. 다른 포트를 사용할 때는 `OPSPILOT_DEMO_URL`에 로컬 URL을 지정합니다. `--film`을 빼면 인코딩 없이 장면 검사와 미리보기만 생성합니다. 촬영 시 기존 프레임을 섞지 않도록 새 출력 폴더를 사용합니다.

| 마크 | 확인할 내용 |
| --- | --- |
| `compare`, `source` | 센서 진단, 수동 점검, 현장 점검의 순서와 SOP-A103 v3 인용. 이 요청에는 조건부 승인 버튼이 없습니다. |
| `impact`, `verified` | 별도 읽기 권한 요청의 변경 범위를 확인합니다. 60초 조건으로 필수 확인이 0/3에서 3/3으로 바뀝니다. |
| `changed`, `checked` | 커서로 60초를 30초로 고칩니다. 원복 확인이 풀리며 2/3에서 승인이 잠깁니다. 새 조건을 확인한 뒤 3/3으로 돌아옵니다. |
| `approved`, `active` | 조건부 승인과 카나리 시작을 분리합니다. 10초 단위 집계를 사용하며 영상에서는 대기 시간을 압축합니다. |
| `due` | 09시 45분 30초에 기한이 지났습니다. 워커가 처리하기 전까지 읽기 권한은 남아 있고 원복 영수증도 없습니다. |
| `rollback`, `export`, `complete` | 09시 45분 32초에 권한을 회수하고 원복 영수증과 PDF 저장 안내를 보여 줍니다. 첫 장면으로 돌아옵니다. |

렌더러는 390px과 1080px에서 12개 마크의 순서, 화면 넘침과 자막 겹침, 조건 변경 전후의 승인 잠금, 원복 전후의 권한과 영수증, 모션 감소 미리보기를 확인합니다. `timeline.json`에 데스크톱 마크별 시간을 남깁니다. 프레임과 장면별 PNG는 임시 출력 폴더에 보관하고 검토한 `opspilot-web-demo.mp4`, `opspilot-web-demo.gif`, `opspilot-web-preview.png`, `opspilot-web-preview-mobile.png`만 [시연 자료](../../docs/portfolio/)에 반영합니다.

시연에 쓰인 2초의 원복 지연은 설명용입니다. 실제 원복 시각은 워커가 처리한 영수증으로 확인합니다. [같은 규정 정정을 실제 API와 Chrome에서 재현하기](../../docs/design/COPILOT_DECISION_EVIDENCE.md#브라우저-재현)

## 키트와 추가 점검

[Stageshow 고정 버전](https://github.com/benjitaylor/skills/tree/299140fafd08df55a9c234e610c3f64af3f45531/stageshow) · [MIT 라이선스](stageshow/LICENSE)

공식 리허설 도구를 별도로 준비한 경우 아래처럼 실행할 수 있습니다. 실시간 리허설과 위의 가상 시계 검사는 별도 결과로 기록합니다.

```powershell
$stageshowRepo = 'C:/path/to/benjitaylor-skills'
node "$stageshowRepo/stageshow/scripts/film.mjs" http://127.0.0.1:5192/demo/ --select .ss-stage --width 1280 --gate
```

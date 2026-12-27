# 승인 조건을 실행 결과와 대조하는 검토 공간

2026-12-27 갱신 · 로컬 합성 v2 · 기본 v1 유지

## 검토 과업

교대 운영자는 원문과 영향 범위를 확인하고, 승인자가 허용한 조건을 읽고, 실행 뒤 어느 구간에서 왜 원복됐는지 설명할 수 있어야 한다. 창을 옮기거나 JSON 필드 이름을 알아야 이 질문에 답할 수 있는 흐름을 줄인다. 기존 검토 API와 독립 승인 권한은 유지한다.

| 비교 근거 | 검토할 질문 | 재현 방법 |
|---|---|---|
| [IAM Policy Simulator](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_testing-policies.html)와 [Google Cloud Policy Simulator](https://docs.cloud.google.com/policy-intelligence/docs/simulate-iam-policies) | 변경 전후와 미확인 범위를 구별할 수 있는가 | 권한 허용·회수·미확인 값을 대조하고 현재 열람 가능한 규정 원문만 연다. |
| [GitHub 배포 검토](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments)와 [MCP Tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) | 실행 대상과 조건을 확인하고 독립적으로 거절할 수 있는가 | 작성자와 승인자 세션을 분리한다. 입력 오류와 확인 누락을 고친 뒤 승인해도 별도 시작 전에는 효과가 없어야 한다. |
| [Argo Rollouts Analysis](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/)와 [AWS AppConfig](https://docs.aws.amazon.com/appconfig/latest/userguide/monitoring-deployments.html) | 측정 부족과 실제 임계치 초과를 구별할 수 있는가 | 정상, 표본 부족, 오류, 충돌, 만료를 제어된 시각에 재생한다. 시각과 분자·분모를 검증한다. |
| [OPA 결정 로그](https://www.openpolicyagent.org/docs/management-decision-logs) | 다른 검토자가 정책과 판단 근거를 재구성할 수 있는가 | 실행 ID로 승인·원복·영수증을 연결하고 현재 ACL 회수 후 재조회를 거부한다. |

제품 문서에서 비교 과업을 도출했다. 타 제품 직접 실행, 실사용자의 과업별 소요 시간·오답률·탐색 횟수, 독립 평가와 G0/G1 수용은 미측정이다. 비교 실험에서는 공통으로 지원하는 과업별로 환경·버전·계정·데이터를 고정하고 순서를 교차한다. 미지원 항목은 별도 보고한다. 합성 계약 검사와 외부 제품 비교 결과는 분리한다.

## 설계와 검증 순서

1. 같은 조직·팀·대상의 미결 실행을 시작 트랜잭션 안에서 검사한다. 기존 실행 키의 재조회와 새 실행을 구별한다. 만료한 임시 값이 다음 원복의 기준이 되는 경우를 재현한다.
2. 오류율은 등록된 작업 표본으로, 규정 관측은 실제 EIE 확인으로 판단한다. 열린 구간과 늦은 표본을 빼고, 충돌 여부를 모르는 구간을 정상으로 간주하지 않는다. 활성 상태는 읽기 전용 계산 시점을 표시한다. 원복 결과는 검증된 영수증에 고정한 판정 시각과 관측 창을 사용한다. 과거 영수증에 없는 값을 추정하지 않는다.
3. 요청 목록, 영향과 근거, 결정 영역의 읽기 순서를 정리한다. 데스크톱은 기준과 근거를 동시에 볼 수 있게 한다. 좁은 화면은 목록에서 상세로 키보드 초점을 옮기고 원래 위치로 돌아오게 한다. 임계치의 단위와 초과 경계, 승인 기한과 효과 만료 시각은 분리한다.
4. 같은 요청에서 운영자가 원문과 관측 비교를 검토하는 동안 실행 갱신이 열람을 방해하지 않도록 한다. 재조회는 현재 권한과 동일한 검토 버전에서만 정보를 유지한다. 범위가 바뀌면 이전 응답을 버린다.
5. 기존 UI와 개선 UI를 같은 합성 요청으로 비교한다. 키보드만으로 선택, 인용 열기와 복귀, 잘못된 조건의 제출 차단, 고위험 독립 승인, 별도 시작, 원복과 증빙 확인을 검증한다. 390px과 데스크톱에서 화면 넘침과 초점 이탈을 확인한다. 문제가 남으면 원인을 기록하고 다시 구현한다.

외부 작업, 실제 권한 변경, 공개 배포, 새로운 모델 호출은 수행하지 않는다. 브라우저 시계와 화면 상태에 승인·원복을 맡기지 않는다. 시각과 판정은 서버가 제공하고, 모의 효과는 기존 격리 워커만 수행한다.

## 구현에서 확인할 경계

[승인 전 검토 화면](../portfolio/copilot-review.png) · [원복 뒤 판정 기록과 규정 원문](../portfolio/copilot-rollback.png)

- 권고의 근거는 최대 3개다. 실패 이력과 의존 작업의 근거는 계산한 수치로 표시한다. 상반된 현행 규정은 서로 다른 지침의 인용을 먼저 선택한다. 영향도 만료 등 차단 사유가 있으면 이를 먼저 보여 준다. 이미 실행한 요청의 현재 재평가는 승인 기록 아래에서 따로 연다.
- 조건부 승인의 오류율은 `오류 수 × 10000 > 임계치(bp) × 작업 수`일 때만 초과다. 최소 표본에 못 미친 구간에서는 오류율로 결론을 내리지 않는다. 충돌 임계치가 0이면 첫 충돌을 포함하는 구간이 끝난 뒤 워커가 평가할 때 원복한다. 두 지표가 켜져 있으면 기한 안에 작업 표본과 규정 판정을 각각 확인해야 한다.
- 활성 구간은 시작 시각을 포함하고 종료 시각은 제외한다. 기록 시각이 창 종료보다 늦은 표본은 제외한다. EIE는 동일 근거의 반복 확인을 새로운 표본으로 세지 않는다. 따라서 종료한 창 수와 기록이 있는 창 수는 다를 수 있다. 화면에 표시하는 창은 최근 기록 8개와 각 임계치의 최초 초과 구간이다. 생략 수와 관측 한도 초과를 표시한다.
- 실행 조회는 현재 계정과 원문 범위를 확인한다. 활성 상태에서는 읽기 전용 계산 결과를 보여 주며 조회가 원복 의도를 만들지 않는다. 원복 시 워커가 판정 시각·관측값·승인 조건을 함께 고정한다. 완료된 판단은 검증된 적용·원복 영수증에서 읽는다. 저장된 과거 영수증에 창 정보가 없으면 비워 둔다.
- **JSON 파일 SHA-256**은 외부 공개용 필드만 담은 JSON 바이트의 해시다. 파일을 다시 들여쓰기하면 해시가 바뀐다. 작업 입력 해시와 JSON 해시의 목적을 구분한다. DB 전체를 제어하는 관리자가 관련 레코드를 함께 교체하는 상황에 대한 전자서명 보장은 없다.
- 새 원복 영수증에서 `trigger.conflictEvidence`는 충돌 임계치를 실제로 넘긴 관측과 그때 인용한 문서 버전을 가리킨다. 해당 규정에 대한 권한이 없으면 원문, 해당 영수증의 다운로드와 캐시 재사용을 허용하지 않는다. 기존 적용 영수증은 독립적으로 검증한다. [원복 증빙과 이전 DB](COPILOT_REVIEW_CONTINUITY.md)

## 브라우저 재현

Chrome, Node.js 24, 프로젝트의 Python 개발 환경과 웹 의존성이 필요하다. 이미 준비한 Playwright 또는 Playwright Core의 로컬 `index.mjs`를 파일 URL로 지정한다. 저장소 루트에서 아래 명령을 실행한다. 예시의 경로는 실제 모듈 위치로 바꾼다.

```powershell
pnpm --dir web build
$env:OPSPILOT_BROWSER_PLAYWRIGHT = 'file:///C:/path/to/playwright/index.mjs'
$out = Join-Path $env:TEMP ('opspilot-browser-' + [guid]::NewGuid().ToString('N'))
.venv/Scripts/python.exe tests/browser/run_copilot.py --scenario trace --captures "$out/trace"
.venv/Scripts/python.exe tests/browser/run_copilot.py --scenario review --captures "$out/review"
.venv/Scripts/python.exe tests/browser/run_copilot.py --scenario continuity --captures "$out/continuity"
```

Linux에서는 저장소 루트에서 웹 빌드 후 다음 형태로 실행할 수 있다. 검증에 사용한 호스트는 Windows다.

```bash
export OPSPILOT_BROWSER_PLAYWRIGHT='file:///path/to/playwright/index.mjs'
out="$(mktemp -d)"
.venv/bin/python tests/browser/run_copilot.py --scenario review --captures "$out/review"
```

각 실행은 독립된 임시 SQLite 파일과 임의 비밀번호의 합성 계정 세 개를 만들고 루프백에서만 서버를 연다. 종료 시 서버와 임시 작업공간을 정리한다. 터미널에는 시나리오별 확인 메시지를 출력한다. `--captures`는 화면 PNG만 보존하며 생략하면 이미지를 남기지 않는다. 저장할 때는 기존 폴더와 네트워크 공유 경로를 사용할 수 없다.

기본 단계는 Phase 3이다. `review`에만 `--phase 1` 또는 `--phase 2`를 붙일 수 있다. 이때 워커는 시작하지 않는다.

| 시나리오 | 확인하는 경계 | 시계와 워커 |
| --- | --- | --- |
| `trace` | 09시 당시 규정, 09시 12분에 기록된 정정, 09시 30분에 발효된 지침을 구분한다. 정정 원문과 보류 권고를 확인하고 별도 권한 요청에서 입력 오류를 바로잡는다. | 코파일럿 기준 시각은 2026-11-25 09시 30분 KST로 고정한다. 실행을 요청하지 않는다. |
| `review --phase 1` | 영향도와 관측 비교를 조회한다. 승인자 계정에도 검토 패널과 승인 버튼이 없어야 한다. | 영향도만 허용한다. |
| `review --phase 2` | 조건부 승인 응답, 두 시각의 줄바꿈과 카나리 시작 버튼 부재를 검사한다. 승인자와 시각 값의 정확성은 자동 대조하지 않는다. | 승인 기록까지만 저장한다. |
| `review` | 의존 경로, 독립 승인, 조건 편집 후 재확인, 별도 시작, 원복 영수증과 PDF, 첫 페이지 밖 요청의 검색과 키보드 복귀를 확인한다. | 실제 시계를 사용한다. 별도 워커 프로세스가 기한을 관측한다. |
| `continuity` | 원복을 촉발한 충돌 원문과 키보드 복귀를 확인한다. 별도 요청을 보류·재개·승인·인계하고 승인 회수와 이전 세션의 재계산 거부를 확인한다. | 이전 원복만 고정 시계와 워커로 준비한다. 현재 검토에는 실제 시계를 사용한다. |

폭 320·390px과 데스크톱에서 본문과 표시되는 컨트롤의 크기, 가로 넘침을 확인한다. 체크박스는 클릭할 수 있는 레이블 전체를 측정한다. 이 검사는 화면 낭독기와 실제 터치 기기 검토를 대신하지 않는다.

### 좁은 화면과 느린 연결

2026-12-27에 로그인한 승인자가 고위험 읽기 권한 요청을 여는 경로를 확인했다. 별도 Chrome 프로필과 임시 루프백 서버를 사용했다. Lighthouse가 로그인 화면으로 돌아가지 않았는지 최종 요청 주소와 해당 상세 응답 200으로 확인했다. 자동 검사 결과는 이 화면에만 해당한다.

| Lighthouse 13.6.0 설정 | 접근성 | 성능 | 최대 콘텐츠 표시 시점(LCP) | 누적 레이아웃 이동(CLS) |
| --- | ---: | ---: | ---: | ---: |
| 데스크톱, 접근성만 검사 | 100 | 미측정 | 미측정 | 미측정 |
| 모바일 412×823, 기본 속도 시뮬레이션 | 100 | 75 | 14.9초 | 0.002 |
| 모바일 412×823, Chrome에 직접 속도 제한 | 미측정 | 39 | 7.1초 | 0.072 |

기본 시뮬레이션의 원본 루프백 기록에서 제목이 표시된 시점은 약 0.35초다. 속도 제한을 직접 적용한 기록에서는 스크립트 전송이 약 3.6초, 요청 상세 응답이 약 6.4초, 제목 표시가 약 7.1초, Pretendard 파일 전송이 약 16.5초에 끝났다. 글꼴을 모두 받기 전에 제목이 보였으므로 글꼴 하나를 지연 원인으로 확정할 수 없다. 점수는 각 방식으로 한 번 측정한 결과다. 서로 다른 방식의 점수 차이를 개선 폭으로 해석하지 않는다.

직접 속도 제한을 적용한 기록에서 HTTP 전송량은 2,700,785바이트였고 이 중 글꼴 3개가 2,246,068바이트였다. 요청 시각은 문서 탐색 시작을 기준으로 반올림했다.

| 구간 | 시작 → 종료 | 다음 작업의 전제 |
| --- | ---: | --- |
| 웹 JavaScript | 0.67 → 3.61초 | 첫 세션 조회를 시작할 수 있다. |
| 로그인 상태 확인 | 3.83 → 4.43초 | 서버의 세션을 확인한 후 기능을 조회한다. |
| 코파일럿 기능 조회 | 4.87 → 5.47초 | 현재 계정에서 코파일럿을 열 수 있는지 판단한다. |
| 선택한 변경 요청 | 5.72 → 6.41초 | 목록 및 카탈로그와 병렬로 상세를 받는다. |
| Pretendard | 3.76 → 16.45초 | 글꼴을 받는 동안 대체 글꼴로 읽을 수 있다. |

### 전송량을 줄이기 위한 후속 설계

첫 실험 후보는 정적 JS·CSS에만 압축을 적용하는 것이다. 문구를 최종 정리한 빌드의 두 파일은 합계 441,724바이트였다. Python 3.12에서 각각 `gzip.compress(data, compresslevel=6, mtime=0)`로 압축하면 합계 122,550바이트였고 압축을 풀면 원본과 일치했다. 동일 조건에서 Pretendard는 12,278바이트만 줄었고 JetBrains Mono 두 파일은 오히려 커졌다. 빌드 결과로 비교한 파일 크기이며 HTTP 압축과 화면 표시 시간 개선은 미구현·미측정이다.

1. 같은 계정과 요청, 같은 빌드에서 정적 파일 압축 유무만 바꿔 전송량, 세션 조회 시작, 요청 상세 완료와 LCP를 대조한다. API 본문과 권한 판정은 변경하지 않는다.
2. 권한 조회보다 앞서 요청 상세나 원문을 가져오지 않는다. 현재 [세션과 기능 확인](../../web/src/main.tsx) 후 [요청 목록과 상세](../../web/src/copilot-workspace.tsx)가 시작되는 순서를 유지한다. 미인증과 v2 비활성 환경에서도 확인한다.
3. 글꼴 전송을 줄이는 실험은 분리한다. 한글 인계 사유, 긴 해시, 시각과 KST가 대체 글꼴과 원래 글꼴에서 모두 읽히는지 확인한다. 좁은 화면에서 승인 버튼이 이동하거나 초점이 가려지는지 살핀다.

실제 기기, 여러 사용자의 동시 접속과 외부 네트워크는 미측정이다. 원본 보고서에는 세션 중 본 화면과 요청 경로가 포함될 수 있어 저장소에 배포하지 않는다.

### 실제 HTTP 계약

브라우저와 독립적으로 [영향도](../../tests/contracts/copilot_v2.hurl), [인계 후 검색과 재계산](../../tests/contracts/copilot_v2_handover.hurl), [실행 의도](../../tests/contracts/copilot_v2_start.hurl)를 검증한다. [로컬 실행 안내](../DEPLOYMENT.md#로컬-코파일럿-합성-작업공간)의 새 DB 준비와 계정 두 개 생성까지만 실행한 후, 인계받을 승인자를 추가한다. 세 계정은 모두 `demo/team_a` 소속이다.

```powershell
.venv/Scripts/python.exe scripts/manage_users.py --username successor --tenant demo --team team_a --role approver
$env:OPSPILOT_V2_PHASE = '3'
.venv/Scripts/python.exe -m uvicorn opspilot_x.api:app --host 127.0.0.1 --port 18081 --no-proxy-headers
```

워커를 끈 상태로 다른 터미널에서 Hurl을 실행한다. 시작 요청을 두 번 보내도 실행 한 건만 `APPLY_QUEUED`로 대기하고 효과 영수증은 없어야 한다. Hurl은 이 DB를 정리하지 않는다. 검사 후 같은 파일에 워커를 연결하거나 일반 데모에 재사용하지 않는다.

[Hurl 변수](https://hurl.dev/docs/manual.html)에 `baseUrl`, `at`(현재 UTC ISO 시각), `runKey`(이번 실행의 고유 키), `author`, `reviewer`, `successor`를 지정한다. 계정은 서로 달라야 하며 뒤 두 계정은 같은 팀의 승인자다. 비밀번호는 실행 프로세스에만 `HURL_SECRET_authorPassword`, `HURL_SECRET_reviewerPassword`, `HURL_SECRET_successorPassword`로 전달한다. 다른 값에는 `HURL_VARIABLE_` 접두사를 사용한다. 계정 정보와 세션 값이 포함된 상세 통신 로그를 저장하지 않는다.

```powershell
hurl --test --jobs 1 --no-proxy '*' tests/contracts/copilot_v2.hurl tests/contracts/copilot_v2_handover.hurl tests/contracts/copilot_v2_start.hurl
```

### 직접 준비한 합성 서버

기존 브라우저 스크립트도 사용할 수 있다. [실행 안내](../DEPLOYMENT.md)에 따라 **비어 있는 새 합성 DB**, 두 계정과 같은 DB를 보는 워커를 준비한다. `OPSPILOT_BROWSER_URL`에는 `http://127.0.0.1:18081`처럼 호스트를 `127.0.0.1`로 지정한다. `localhost`와 `::1`은 거부된다. `OPSPILOT_BROWSER_AUTHOR`, `OPSPILOT_BROWSER_REVIEWER`와 각각의 `_PASSWORD` 변수에 임시 계정 정보를 설정한다. 실제 사용 중인 DB에는 실행하지 않는다.

```powershell
$env:COPILOT_VERIFY_PHASE = '3'
node tests/browser/copilot_v2.mjs
```

검사는 페이지 크기를 첫 조회에서 1로 제한해 두 번째 페이지의 선택·검색·초점 복귀도 확인한다. 저장된 영수증을 내려받아 화면, PDF에 있는 SHA-256과 다운로드한 JSON 파일의 해시를 비교한다. `OPSPILOT_VERIFY_DIR`에 기존 폴더 경로를 설정하면 검토·모바일·원복 화면을 남긴다.

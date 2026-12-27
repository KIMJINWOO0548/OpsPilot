# Dev / Research Work Log

## 2026-12-27 — 승인자 첫 화면과 판단 근거

v1 승인함과 v2 코파일럿에서 요청 요약, 근거 문서와 위험도를 세 카드로 구분했다. 인용이 없으면 **근거 없음**을 표시한다. v1은 위험 등급을 제공하지 않아 등급 미산정과 서버의 승인 가능 여부를 함께 표시한다. v2는 서버의 등급과 권고, 현재 계정에 보이는 검토 이력, 실제 영향도 계산 시각과 등록 시각을 쓴다. 이 화면 변경으로 API나 승인 정책을 변경하지 않았다. [사용성 목표와 측정 방법](design/COPILOT_DECISION_EVIDENCE.md#첫-판단에-필요한-정보)

- `corepack pnpm build`와 웹 단위 검사 33건이 통과했다. 데스크톱에서 고정 바가 입력란 일부를 가리는 것을 발견해 별도 공간을 확보했다. 최종 CSS로 Vite를 다시 빌드했다. Impeccable의 `detect --json --changed` 결과는 빈 배열이었다.
- `python tests/browser/run_copilot.py --scenario trace`에서 세 카드와 API 시각, 승인 잠금, 반려 창 취소 후 입력 유지, 공백 사유 차단, 사유를 입력한 반려와 이력 표시를 확인했다. 데스크톱 스크롤 영역이 조치 바 위에서 끝나고 390px에서는 스크롤 전후 조치 바 위치가 유지됐다. 같은 합성 요청과 계정으로 이전 빌드와 비교했다.
- 같은 실행기의 `review`와 `continuity`에서 조건 변경과 재확인, 승인, 카나리 시작, 원복, 충돌 원문과 인계 후 이전 계정의 접근 거부를 확인했다. 최종 원복 화면의 실제 적용 시간은 약 30초였다. 앞선 실행의 약 31초, 영상 예시의 32초와 구별한다.
- v1 개별 Chrome 실행에서 최초 기동 제한 시간 초과가 있었다. `node scripts/check_temporal_handoff_browser.cjs`에 인용이 비어 있는 합성 응답과 1440·390px 하단 조치 검사를 포함해 통과했다. `py -3.13`은 설치 경로를 찾지 못해 기존 로컬 도구의 Python과 Playwright를 사용했다. `OPSPILOT_GUIDANCE_BROWSER=1`에서 `tests/test_guidance_browser.py` 4건이 통과했다.
- Stageshow의 승인 장면과 체크리스트, 조치 바를 갱신했다. 첫 로딩 지연과 모바일 자막 겹침을 수정하고 두 폭에서 장면 위치를 확인했다. 기존 영상과 같은 1080×648 해상도에서 872프레임을 렌더링했다. [Chrome 화면과 영상](PORTFOLIO_DEMO.md)은 각각 합성 자료를 사용한다. 10초 안에 실제 사용자가 정확히 판단하는지는 미측정이다.

## 2026-12-27 — 담당자 인계, 승인 조건과 원복 증빙

기준 커밋은 `2fab86e`다. 로컬 합성 v2와 오프라인 평가를 변경했다. v1의 실행 경로, 실제 시스템 권한, 외부 모델·자료와 배포 설정은 그대로 두었다. [구현과 검토 기준](design/COPILOT_REVIEW_CONTINUITY.md) · [실행 안내](DEPLOYMENT.md#원복-판정-확인) · [시연](PORTFOLIO_DEMO.md)

### 확인한 문제와 변경

- 인계 전 담당자와 계정 세대가 바뀐 담당자가 배정된 요청을 재계산해도 201을 받았다. 담당자가 확인한 항목이 무효화될 수 있어 사용자 승인 후 작성자와 현재 담당자로 제한했다. 계산 시작과 저장, 화면의 허용 조치에 적용했다. `python -m pytest -q tests/test_copilot_assigned_calculation.py`의 재현 2건이 변경 전 실패했고 변경 후 계산 중 인계를 포함해 3건이 통과했다. 미배정 요청은 기존 규칙을 따른다.
- 요청 목록에 권한을 반영한 검색·상태·내 담당 필터를 추가했다. 이전 사유와 승인 조건, 인계 후 승인 회수, 보류·반려 재개와 열람 범위 변경 후 재검토를 구분했다. Phase 2로 열어도 기존 실행에 연결된 검토를 덮어쓰지 않는다.
- 영향도에 대상별 최단 경로를 표시한다. 변경 전후가 같으면 보류하고 중요 의존 대상은 고위험으로 분류한다. 고위험 변경의 원복 조건 여섯 값이 달라지면 해당 확인만 다시 받는다. `0`과 임계치 사용 안 함을 구분한다.
- 충돌로 원복할 때 판정을 촉발한 관측과 당시 인용 버전을 연결했다. 원문과 원복 영수증을 받을 때 현재 권한을 검사한다. 다른 영수증의 정상 PDF가 잘못 연결된 경우 기존 캐시 응답 전에 거부한다. 관측을 검증할 수 없으면 해당 표본으로 판정하지 않는다. [위협 모델](safety/THREAT_MODEL.md)

### 복구와 이전 작업공간

- 서로 다른 임시 합성 DB에서 이전 정책 `ops-v2-local-2`의 적용 대기, 활성, 완료 상태를 만들어 새 Phase 3 API로 열었다. 적용 대기는 대상 버전 1을 유지하고 재검토로 전환됐다. 활성은 만료 후 원복됐고 완료는 그대로였다. 기존 영수증 3건의 JSON과 PDF 해시가 모두 같았고 PDF 재조회는 304였다. [교체 절차와 주의점](DEPLOYMENT.md#기존-합성-작업공간-갱신)
- 실제 시계로 원복 기준 3,600초를 설정하고 오류율·규정 충돌 조건을 껐다. `python -m opspilot_x.copilot.worker --db <임시 합성 DB> --once`로 설정을 30분에서 20분으로 바꾼 뒤 워커 없이 기한을 넘겼다. 별도 프로세스에서 다시 로그인해 조회했을 때 `CANARY_ACTIVE`와 `TTL_EXPIRED`가 함께 보였고 `rolledBackAt`은 비어 있었다. 적용 영수증 1건과 버전 2를 유지했다.
- 워커를 한 번 실행하자 버전 3, 30분으로 원복되고 `ROLLED_BACK`으로 전환됐다. 적용 01시 55분 35초, 만료 02시 55분 35초, 실제 원복 02시 55분 57초(KST)였다. 적용과 원복의 JSON·PDF를 각각 열고 원복 JSON 시각과 완료 시각을 대조했다. 지연에는 의도한 중단과 재시작 시간이 포함된다. 이 한 사례로 처리 시간이나 가용성을 보장할 수 없다.

최종 소스로 위 합성 DB 네 개를 읽기 전용으로 열어 `verify_operation_receipt`와 `receipt_report`로 적용·원복 영수증 총 6건을 대조했다. 이전에 발급한 3건의 공개 JSON과 PDF를 갱신 전에 남긴 체크섬과 비교했다. [검증 요약과 읽는 방법](design/COPILOT_REVIEW_CONTINUITY.md#복구-기록-읽기)에 권한이나 세션 정보, DB 파일은 포함하지 않았다.

추가 임시 파일에서는 순서를 거꾸로 적용했다. 이전 버전에서 모의 설정을 적용한 뒤 제어 시계로 기한을 넘겼다. 새 워커를 먼저 실행하자 원복이 저장된 뒤 `receipt_reports_v2.binding_digest` 열이 없어 SQLite 오류가 발생했다. 새 서버를 시작하고 원복 JSON 200, PDF 409를 확인했다. 다음 `worker_tick`은 대상 버전과 두 영수증을 그대로 두고 PDF만 발급했다. [복구 절차](DEPLOYMENT.md#기존-합성-작업공간-갱신)를 추가했다. 이 순서의 실행을 사전에 차단하는 기능은 미구현이다.

### 화면과 시연

- `corepack pnpm test` 웹 단위 33건, `npm run build` 앱 타입 검사와 Vite 빌드, 데모의 `tsc --project web/demo/tsconfig.json`, 변경한 모듈의 `node --check`가 통과했다. Node 24를 사용했다.
- `python tests/browser/run_copilot.py --scenario <trace|review|continuity>`로 별도 로컬 합성 API에서 Chrome 검증을 수행했다. 시점 정정, 영향 경로, 조건 수정 후 승인 잠금, 인계 전 세션의 403과 최신 담당자 재조회, 충돌 원문과 원복 증빙을 확인했다. 30초 기준으로 실행한 화면의 실제 적용 시간은 약 31초였다. [화면과 재현 방법](design/COPILOT_DECISION_EVIDENCE.md#브라우저-재현)
- 인터페이스 변경 전후를 같은 데이터와 화면 크기로 비교했다. 처음에는 이전 UI에서 확인 전에 잠겨 있던 필드를 편집하려다 대기 시간이 초과됐다. 동일한 편집 전 상태를 비교하고 잠금 여부는 별도로 확인했다. 시점 비교 자료 준비 중 테스트 클라이언트에서 로컬 제한으로 404가 발생해 테스트 설정에서만 로컬 요청을 명시했다. 실행 서버는 루프백 전용이다.
- `--scenario review --phase 1`에서는 승인 조작이 없었다. Phase 2에서는 승인 한 건이 저장됐고 카나리 버튼과 실행 테이블이 없었다. 처음 비교할 때 승인 뒤 메뉴명이 ‘승인 기록’으로 바뀌어 ‘승인 검토’를 기다리다가 실패했다. 올바른 메뉴로 이전 빌드와 새 빌드에 같은 기록을 열어 비교했다. 승인 시각과 시작 요청 기한을 분리하고 320~1440px의 여섯 폭에서 날짜·시간·KST가 한 줄에 있는지 확인했다. `continuity --phase 2`는 지원되지 않는 조합으로 종료 코드 2를 반환했다.
- 고위험 검토 화면의 [Lighthouse 접근성과 모바일 성능](design/COPILOT_DECISION_EVIDENCE.md#좁은-화면과-느린-연결)을 기록했다. 승인 전 화면에서 폭 320·768·844·1081·1280px의 Tab 순서를 따라가며 초점 중심이 다른 요소에 가리지 않는지 확인했다. Impeccable의 선택 표시 지적을 반영한 뒤 `detect --json --changed` 결과가 비어 있었다. 실제 터치 기기와 화면 낭독기, 전체 WCAG 적합성은 미검증이다.
- `node scripts/check_temporal_handoff_browser.cjs`는 기존 합성 API에 v2 기능 조회가 없어 먼저 실패했다. Phase 0의 404 응답과 한국어 승인함 버튼을 반영했다. 현재 빌드에서 1440·390px의 저장 시점 유지, 키보드 이동, 잘못된 감사 응답 2종과 다른 요청 ID 거부 후 복구를 확인했다. 이 검사는 API를 가로채는 v1 화면 검사다.
- Stageshow에서 60초 조건 확인, 30초로 편집, 재확인, 기한 도달과 실제 회수를 다른 장면으로 구성했다. 첫 리허설 중 데스크톱 진행이 멈춰 페이지 활성화와 진행 위치 진단을 추가했다. 최초 정지 원인은 확정하지 못했다. `node web/demo/render.mjs <새 폴더> --film`으로 MP4와 GIF, 두 폭의 미리보기를 만들고 FFprobe와 FFmpeg로 길이와 전체 디코딩을 확인했다. 36초 영상에서 원복 완료를 32초로 설정한 것은 합성 예시다.

### 평가와 검사

- 작업 시작 시 `python -m pytest -q`에서 387건 통과, 1건 실패, 4건 제외였다. `test_draft_process_restart.py`의 데스크톱 프로세스 시작 대기에서 `_queue.Empty`가 발생했다. 실패 사례는 코드와 제한 시간을 바꾸지 않고 단독으로 통과했다. 최초 실패 원인은 미확정이다.
- 구현 후 `python -m pytest -q --durations=10 -ra`에서 452건 통과, 선택형 Chrome 4건 제외, Starlette TestClient의 httpx 사용 중단 예고 1건이었다. 프로젝트 Python 3.12 환경에는 Playwright가 없어 기존 Python 3.13의 Playwright를 사용해 `OPSPILOT_GUIDANCE_BROWSER=1`로 `tests/test_guidance_browser.py`만 실행했다. 4건이 통과했고 이미 불러온 anyio의 pytest 재작성 경고 2건이 있었다. 전역 설치나 프로젝트 의존성 변경은 없었다.
- 이후 추가한 `test_late_confirmation_keeps_the_original_observation_deadline`을 단독 검증했다. 가상 시계로 적용 저장 뒤 확인이 승인 기한보다 늦어지는 경우를 재현했다. 재적용 없이 첫 효과를 확인하고 기존 관측 기한을 사용해 표본 부족으로 원복했다. 새 검증은 동일 프로세스에서 시각과 점유 기한을 바꾼다. 실행 중인 프로세스를 강제로 종료하지 않는다.
- [Hurl 계약 3개](design/COPILOT_DECISION_EVIDENCE.md#실제-http-계약)에 `hurl --test --jobs 1`로 요청 25개가 통과했다. 이전 담당자의 재계산 거부와 사유 비공개, 현재 담당자의 검색·인계 사유·재계산을 확인했다. 워커를 시작하지 않아 실행 대기 1건, 효과 영수증 0건이었다.
- `ruff check src tests scripts`와 변경 Python 파일의 `ruff format --check`를 실행했다. 새 회귀 검사의 긴 비교식 한 줄을 정리한 뒤 통과했다. 기존 작은따옴표 스타일 두 파일은 해당 스타일을 지정해 변경 구간만 검사했다.
- `python scripts/check_package.py`에서 필수 27개 경로를 확인했다. `python scripts/smoke_demo.py`의 승인 후 응답 유실과 조정, `python scripts/eval_smoke.py`의 합성 경로 8건이 통과했다.
- `python scripts/eval_compare.py evaluation/examples/contract_v1/experiment.json`의 기본 결과를 `--diagnostics --calibration-out <임시 파일>` 결과와 비교했다. 실행 시각과 추가 진단을 제외한 기존 결과가 같았다. [고정 입력 30개와 변경된 시점 쌍 5개](design/OBSERVATION_DIAGNOSTICS.md)는 계약 검사용이다. G0/G1의 실제 자료, 독립 라벨과 봉인 평가, 생산 환경 성능은 미검증이다.
- `score_predictions`와 `diagnose`에 [펌프 정정 사례의 인용 조합 세 가지](design/OBSERVATION_DIAGNOSTICS.md#정정-전후-문서를-함께-인용한-경우)를 넣었다. 조치가 같아도 새 문서 누락 여부에 따라 채점이 달라졌다. 두 버전을 함께 인용하면 채점은 통과하고 이전 근거 유지 진단은 증가했다. 실제 답변의 인용 목적은 별도 검토가 필요하다.

### 배포 후보 점검

- 임시 Git 인덱스의 파일만 사용해 `python -m pip wheel --no-build-isolation --no-deps --no-index`로 패키지를 만들었다. 원본 `src/`를 제외한 검증용 폴더에 이 휠을 풀었다. Python 모듈 34개와 합성 근거, 나눔고딕 파일·매핑·라이선스가 소스와 바이트 단위로 일치했다. `python -m pip check`와 필수 파일 검사 27개가 통과했다.
- 위 휠을 불러온 Python 3.12에서 `pytest.main(["-q", "-ra", "--tb=short"])`을 실행했다. 확인 지연 회귀 사례를 포함해 453건이 통과했고 선택형 Chrome 4건은 제외됐다. Starlette TestClient의 httpx 사용 중단 예고 1건이 남았다. 이 결과와 별도 브라우저 검증은 합산하지 않았다.
- 원복 판정·영수증 변경 8개 파일만 이전 정책 `ops-v2-local-2`에 적용한 별도 Git 사본을 확인했다. 충돌 인용, 관측 격리, 보고서 결합, 기한 초과와 늦은 확인에 대한 pytest 19건이 통과했다. anyio 재작성과 Starlette TestClient 경고가 각각 1건 있었다. 새 검토 정책 없이도 이 변경을 독립적으로 적용할 수 있는지 확인했다.
- [모바일 요청 순서와 정적 파일 전송 설계](design/COPILOT_DECISION_EVIDENCE.md#전송량을-줄이기-위한-후속-설계)에 Lighthouse의 기존 네트워크 기록과 최종 빌드 파일의 오프라인 압축 결과를 구분했다. 서버 압축이나 API 호출 순서는 변경하지 않았다.
- `gitleaks dir . --redact`가 4건을 탐지해 종료 코드 1이었다. 모두 기존 `main`과 동일한 평가·검증 JSON에서 `code_sha256` 또는 `source_sha256` 아래 `src/opspilot_x/api.py`의 체크섬이었다. 탐지 결과를 숨기는 예외나 필터를 저장소에 추가하지 않았다.
- `semgrep scan`은 외부 전송 없이 명령 실행, 동적 SQL, HTML 삽입, 브라우저 영구 저장에 대한 로컬 패턴을 검사했다. `actionlint`가 통과했다. `hadolint Dockerfile`은 기존 23행 HEALTHCHECK의 DL3025 경고로 실패했다. 컨테이너를 로컬에서 시작하거나 배포하지 않았다.
- `trivy fs`의 로컬 DB로 pnpm과 Flutter 잠금 파일을 검사했다. 두 파일에서 탐지는 없었다. Python은 `requirements-runtime.lock`의 동일 바이트 사본을 임시 `requirements.txt`로 검사했다. 기존 `opentelemetry-api==1.45.1`에서 중간 등급 1건을 탐지했다. [GHSA-mf5v-w3w3-f6cg](https://github.com/advisories/GHSA-mf5v-w3w3-f6cg)의 수정 버전은 1.45.2다. 해당 패키지는 FastAPI의 의존성이다. 이 앱에서의 실제 영향은 확인하지 않았다.

## 2026-12-14 — 운영 코파일럿 Stageshow 시연과 화면 문구

기준 커밋은 `69c6b7a`다. [시연 안내](PORTFOLIO_DEMO.md)에 서로 다른 두 요청을 담았다. 첫 요청에서는 점검 지침이 정정된 시점과 발효된 시점을 구분한다. 두 번째 요청에서는 독립 검토, 카나리 시작, 시간 만료와 원복 증빙을 보여 준다. 30초 대기는 영상에서만 압축했다. 기존 v1 웹 승인함의 장면과 GIF는 보존했다. 기본 실행이나 승인·권한 정책은 변경하지 않았다.

- 기본 Python에는 pytest와 FastAPI가 없어 저장소의 기존 `.venv`로 실행했다. `python -m pytest -q` 388개 통과, 선택 검사 4개 제외. Starlette TestClient의 httpx 사용 중단 예고가 남았다. `python scripts/smoke_demo.py`, `python scripts/eval_smoke.py`, `python scripts/check_package.py` 통과. 합성 스모크는 연구 성능 측정에 사용하지 않는다.
- 화면에서 ‘관측 창’을 ‘집계 구간’으로 바꾸자 기존 단위 검사 한 건이 이전 단어를 기대해 실패했다. 180초 기한과 표본·판정 부족 시 원복 조건을 모두 확인하도록 기대 문자열을 갱신했다. Node 24에서 웹 단위 28개, 앱과 데모 TypeScript 검사, Vite 빌드, `node --check web/demo/render.mjs`가 통과했다.
- 별도 합성 DB에서 `COPILOT_VERIFY_PHASE=3`으로 `node tests/browser/copilot_v2.mjs`를 실행했다. Playwright Core 1.48.2의 스크립트 평가가 CSP에 막혀 캐시의 Playwright 1.66.0-alpha-2026-12-10으로 다시 실행했다. 기존 CSP와 테스트를 유지해 고위험 승인 잠금, 별도 시작, 30초 경과 후 원복과 JSON·PDF 대조를 확인했다. 로그인, 조사, 인용 원문과 Esc 복귀, 320~1440px 범위를 확인하고 실제 Chrome 화면 7장을 갱신했다.
- [제작 명령](../web/demo/REHEARSAL.md)으로 390px과 1080px에서 장면 마크, 승인 잠금, 원문과 영수증, 레이아웃을 확인했다. 초기 리허설에서 시간선 끝점과 요청 목록의 넘침, 선택한 인용의 대비 문제를 발견해 수정했다. `film.mjs --gate`의 목록 간격과 원문 배치 지적을 반영했다. 390px과 1280px 정지 화면은 `--reduced --still --gate`를 통과했다. 실시간 리허설에서는 두 폭 모두 필수 배치 오류가 사라졌지만 프레임 수집 공백이 있어 모션 전체의 자동 판정은 보류했다.
- MP4와 GIF는 FFmpeg로 전체 디코딩하고 Chrome에서 MP4 재생 및 8개 장면 탐색을 확인했다. README, 시연 안내, 시점 비교 문서, 제작 안내의 로컬 링크를 대조했다. 과거 배포·작업·게이트 기록의 기존 누락 자료는 이번 갱신 범위 밖이다. 실제 운영 실행이나 G0/G1 연구 수용을 검증한 결과가 아니다.

## 2026-12-13 — 규정 대체 관계와 시점별 검토 화면

`main`의 `a28281e`에서 시작했다. 승인 SOP 두 개의 지침이 충돌할 때 사고 메모가 한쪽을 대체하면 다른 쪽이 권고됐다. 서로를 대체하는 SOP 두 개와 별도 지침 하나를 함께 넣어도 같은 일이 발생했다. 변경 전 신규 우선순위 테스트 6개 중 5개가 실패했다. 권한·관측·유효 시점 선필터 뒤 같은 유형의 대체 관계만 해석하고, 승인 SOP 순환은 지침 값이 같아도 보류하도록 변경했다. 이력과 모델의 인용 선택도 같은 규칙을 따른다.

[화면과 재현 절차](design/POLICY_TRACE.md)에서 검토 시각을 한 번 읽고 요청 당시, 지금 자료로 본 요청 당시, 현재 적용 지침을 대조한다. 시점별 지침이 센서 진단, 수동 점검, 현장 점검으로 바뀌는 합성 요청을 Chrome에서 열었다. 두 번째 원문 확인과 Esc 복귀, 승인 보류, 320·390·768·1024·1100·1280·1440px에서 가로 넘침이 없음을 확인했다. 모바일에는 목록과 승인 영역으로 바로 이동하는 메뉴를 추가했다. 검토 정책은 `ops-v2-local-2`로 변경했다. 구버전 정책의 최초 적용 차단과 확정 영수증 보존은 정책 변경을 모의해 검증했다.

- 시작 시 `python -m pytest -q`는 373개 통과, 4개 선택 검사 제외, Windows 데스크톱 재시작 `[None]` 1건이 준비 시간 초과로 실패했다. 같은 제한으로 해당 검사만 다시 실행해 통과했다. 기존 테스트와 시간 제한은 유지했다.
- `python -m pytest -q tests/test_eie_precedence.py tests/test_eie.py tests/test_hybrid.py tests/test_evidence_store.py tests/test_eval_precedence.py tests/test_copilot_policy_trace.py tests/test_copilot_risk.py` 56개 통과. `python scripts/eval_precedence.py` 합성 18건, 기존 직접 대체 규칙에서 오권고 4건, 변경 후 0건. `python scripts/smoke_demo.py`, `python scripts/eval_smoke.py` 통과. Starlette TestClient의 httpx 사용 중단 예고가 남는다.
- `ruff check src tests scripts`와 변경한 Python 파일 13개 `ruff format --check` 통과. Node 24.22.3에서 웹 단위 28개, `tsc --noEmit`, Vite 빌드 통과. 로그인 실패 후 재로그인, 근거 조사·비교·이력·충돌 잠금을 Chrome으로 확인했다. 로그인 화면의 Lighthouse 접근성은 한 번의 로컬 검사에서 100이었다. 다른 화면·성능 점수는 이 측정에 포함되지 않는다.
- `COPILOT_VERIFY_PHASE=3`과 격리된 로컬 워커에서 `node tests/browser/copilot_v2.mjs` 통과. 상태 필터, 검색 단축키, 시점별 인용과 초점 복귀, 체크리스트, 30초 원복 조건, 별도 시작과 JSON·PDF 영수증을 확인했다.
- 위 결과는 로컬 합성 과업에 한정된다. 공개 배포, 실제 운영 대상 실행, 외부 제품 간 과업 비교와 G0/G1 연구 수용을 포함하지 않는다.

## 2026-12-07 — 승인 검토와 원복 판정 근거 개선

기준은 `main`의 `032a9d1`이다. [기준 커밋의 GitHub Actions](https://github.com/KIMJINWOO0548/OpsPilot/actions/runs/47784376103)에서 Windows·Ubuntu·컨테이너 3개 작업이 모두 성공했다. 후속 작업은 로컬 브랜치에서 진행했다. [설계와 재현 절차](design/COPILOT_DECISION_EVIDENCE.md) · [고위험 검토 화면](portfolio/copilot-review.png) · [원복 결과와 인용](portfolio/copilot-rollback.png)

첫 검토에서 같은 대상에 변경을 중첩할 수 있었고, 규정만 관측할 때 정상 근거가 있어도 기한 초과로 원복됐다. 두 경우를 재현하고 같은 쓰기 트랜잭션에서 대상 잠금을 검사하도록 변경했다. 기존 실행의 재조회는 유지한다. 작업 표본과 EIE 판정을 분리했고 두 지표를 켠 경우에는 각각 제시간에 확인해야 한다. 이전 버전에서 이미 중첩된 효과는 수동 검토 대상으로 둔다. 만료된 권고에 기존 긍정 근거만 남는 사례를 수정했다. 서로 다른 규정 지침이 두 가지일 때 첫 두 문서가 같은 지침이더라도 양쪽을 열 수 있는지 확인하려고 기존 충돌 fixture에 같은 지침의 두 번째 문서를 추가했다.

두 번째 검토에서는 승인 뒤 현재 시점의 권고가 과거 승인 상태처럼 보였고, 실행 상태 조회로 열람하던 원문과 추가 목록 페이지가 사라졌다. 현재 재평가를 별도로 열게 하고 검토 버전과 승인·근거 범위가 유효하면 열람을 유지한다. 화면에서 확인한 JSON 파일의 SHA-256과 PDF가 달랐던 사례를 재현했다. 공개 영수증의 정규화된 JSON 바이트를 API, 다운로드, PDF 해시에 공통 사용한다. 소스·상태·원본 값과 공개용 영수증의 구분을 유지한다.

**재현과 결과**

- Node 24.22.1에서 `node --experimental-strip-types --test src/helpers.test.ts src/copilot.test.ts` 25개, `tsc --noEmit`, `vite build --configLoader runner` 통과. 새 조건 검증 및 요약 테스트는 7개다.
- 실제 Chrome과 새 루프백 합성 DB에서 `COPILOT_VERIFY_PHASE=3`으로 `node tests/browser/copilot_v2.mjs` 통과. 체크 상태가 서버 응답 뒤에 확정되므로 자동화는 클릭 후 POST 결과와 확인 상태를 모두 기다린다. 기한과 창의 교차 오류, 독립 승인, 별도 시작, 30초 TTL, 원문 유지, 실제 다운로드한 JSON 해시와 PDF·화면 대조, 페이지 이동 후 검색과 키보드 복귀를 확인했다.
- `hurl --test --jobs 1`로 두 v2 계약의 14개 HTTP 요청 통과. 동일 합성 DB의 최종 상태는 실행 2건 모두 원복, 적용·원복 영수증 각 2개, v1 작업 주문 0건이었다. 검증용 서버와 워커를 종료했다.
- 원문을 연 원복 화면에서 Chrome 320·390·768·1024·1100·1280·1440px의 문서 가로 넘침은 0px였다. Lighthouse 13.6 snapshot 자동 접근성 100/100. 브라우저 정리 단계에서 이미 종료된 하위 프로세스 등에 관한 경고가 있었다. 이 결과는 키보드 전체 경로와 보조기기 사용성 평가를 대체하지 않는다. 탐색 성능은 미측정이다.
- `ruff check src tests scripts`, 수정한 Python 파일의 `ruff format --check`, `git diff --check`, `python scripts/check_package.py`, `python scripts/eval_compare.py evaluation/examples/contract_v1/experiment.json`, 승인 복구 및 합성 8건 스모크 통과. 변경하지 않은 `tests/test_copilot_receipts.py`에는 기존 포맷 차이 한 곳이 있다.
- 최초 `python -m pytest -q`는 346 통과, 13 실패, 4 선택 검사 생략이었다. 실행 중 소스가 바뀌어 이 결과는 단일 버전의 기준으로 쓸 수 없다. 10건은 먼저 로드한 canary 모듈과 새 execution 모듈이 섞인 ImportError, 3건은 데스크톱 준비 대기 시간 초과였다. 분리 재실행 첫 회는 준비·종료 1건이 통과했고 초안 복구 두 사례는 20초 준비 제한을 넘겼다. 기존 제한을 수정하지 않았다.

- 최종 소스에서 `python -m pytest -q tests/test_copilot_*.py`에 해당하는 58개 검사를 새 프로세스에서 모두 통과했다. 데스크톱의 기한 미지정 사례도 개별 통과했다. 기한 지정 사례는 첫 단독 실행에서 준비 지연이 다시 발생했다. 별도 Python 프로세스에서 FastAPI와 Uvicorn을 불러오는 데 9.15초가 걸렸고, 이후 같은 20초 제한의 원본 검사도 통과했다. 전체 실행의 시간 변동은 남아 있다. 변경 파일 30개를 대상으로 한 `gitleaks dir .` 검사에서 검출된 비밀은 0건이다.

공식 외부 데이터, 독립 검토자와의 비교 실험, 실제 업무 시스템에 대한 효과는 검증하지 않았다. G0/G1 연구 수용은 미완료다.

## 2026-12-07 — 로컬 운영 코파일럿 v2

Phase 1에서 가산 SQLite 원장, 합성 대상 카탈로그, 등록·목록·상세·dry-run API, React 영향 패널을 추가했다. 설정·SQL 행·모의 권한에 현재 ACL과 두 시점을 적용해 건수와 변경 전후를 계산한다. 검증된 원문과 관측 비교에 같은 조회 경계를 적용한다. 원복 대상과 운영 계정은 분리되어 있다. [구현 설계서](superpowers/plans/2026-12-07-opspilot-copilot-v2.md)

`python -m pytest -q tests/test_copilot_api.py tests/test_copilot_impact.py`의 총 15건을 통과했다. `corepack pnpm test` 16건, `typecheck`와 `build`, Hurl 실제 HTTP 6개 요청을 통과했다. 실제 Chrome에서 등록, 영향도 계산, 원문 키보드 이동, 두 시점 비교, 새로고침 및 1440px·390px 너비에서 가로 넘침이 없는 것을 확인했다. 현행 독립 승인·응답 유실·영수증 복구 및 합성 평가 스모크도 통과했다. 운영 성능은 미측정이다.

Phase 2에서 위험 정책, 근거 최대 3개, 승인자 세션과 버전에 결합한 항목별 확인, 독립 승인·조건·인계를 연결했다. 위험 정책 8건과 승인 API 4건을 통과했다. 실제 Chrome에서 작성자의 승인 차단, 독립 승인자의 세 확인 항목, 한 항목이라도 누락되면 조건부 승인 버튼이 잠기는 동작, 승인 완료 후 Phase 2에서 실행 기능이 노출되지 않는 것을 확인했다.

Phase 3는 승인·시작·효과의 트랜잭션을 분리하고 별도 로컬 워커에서 카나리, TTL·임계치 원복, 응답 유실 조회, JSON·PDF 생성 및 복원 격리를 연결했다. 실제 Chrome에서 승인 직후 효과 0건, 별도 시작 요청 1건, 워커 적용과 활성 TTL 30초의 원복, 공개 JSON과 PDF 내려받기를 확인했다. 적용·원복 영수증은 각각 한 건이고 같은 과정에서 v1 작업 주문은 0건이었다. Hurl 영향도 및 실행 의도 두 계약의 실제 HTTP 14개 요청과 Node.js 24의 웹 단위 테스트 18건을 통과했다. 로컬 원복은 모의 환경에 한정하며, 회수한 권한을 재부여하는 복구는 보류한다.

Windows에서 카나리 순수 검사 5건과 워커·영수증 11건, 기존 실행 복구·PDF·백업 45건이 통과했다. 실제 새 Python 프로세스가 커밋한 영수증을 대조했고, 재시작·경합과 ACL을 회수한 PDF 조건부 요청이 새 효과나 열람으로 이어지지 않았다. 인증된 최종 Chrome 화면의 Lighthouse 13.6 스냅샷 자동 접근성은 100/100이었다. Lighthouse 탐색 모드는 Chrome 프로토콜 시간 초과로 성능 점수를 확보하지 못했다. 두 구현 커밋에서 Gitleaks가 검출한 비밀값은 0건이었다.

Windows 전체 4개 그룹은 356건 통과, 3건 실패, 4건 선택 검사를 건너뛰었다. 세 실패는 기존 데스크톱 테스트의 15~20초 자식 프로세스 준비 제한이었다. 기준 커밋 `8704622`를 별도 파일로 실행한 진단은 30.92초, v2 브랜치는 18.36초 후 준비 이벤트와 HTTP 200을 확인했다. 같은 검토 기한의 데스크톱 초안·재시작·복구는 준비 대기만 90초로 늘린 별도 진단에서 통과했다. 최종 브랜치에서 기존 테스트 제한을 그대로 둔 채 해당 세 테스트도 분리 재실행해 모두 통과했다. 처음에 자식 종료 코드 `3221356611`이 있었던 평가 임계치 사례 역시 최종 브랜치 단독 재실행에서 통과했다.

Phase 1 커밋 `5519a8a`의 Linux 전체 검사는 331건 통과, 4건 선택 검사를 건너뛰었다. 최종 소스의 Linux 전체 4개 그룹은 358건 통과, 1건 실패, 4건 선택 검사를 건너뛰었다. 분할 실행에서 기존 v1 중복 실행 테스트가 SQLite 잠금으로 실패했고, 같은 컨테이너에서 기준 커밋과 최종 브랜치의 해당 테스트를 각각 다시 실행해 통과했다. 최신 소스의 Docker Compose 빌드와 `/health`, Ruff, 소스 패키지 검사, 합성 평가·승인 복구 스모크, 평가 계약 예제도 통과했다. 이 결과는 로컬 CI 검증이며 새 커밋의 GitHub Actions 기록은 없다.

## 2026-12-02 — 웹 거버넌스 승인함 디자인 리팩터링

React 승인함에 220px 요청 목록, 48px 탑바, 가변 작업 영역, 340px 검증 패널을 적용했다. 승인 대기·충돌 잠금·영수증 필터와 기존 연체·기한 미지정 조회를 제공한다. 역할 메뉴에서 계정을 전환하면 서버 로그인으로 이동한다. 좁은 화면에서는 검증 패널을 작업 영역 아래에 배치한다. Pretendard와 JetBrains Mono는 라이선스와 함께 로컬 자산으로 제공한다.

고정된 업무 유효 시점에서 관측 시점별 인용 원문을 비교해 달라진 줄을 표시한다. 현재 근거에 충돌이 있으면 서버가 승인과 발급을 잠근다. 현재 권한으로 초안의 원문에 접근할 수 있는 경우에만 비교 시점을 제공한다. 승인 후 PDF 발급 시 서버가 같은 초안 해시와 검토 버전을 확인한다. 영수증 패널은 저장된 PDF의 ETag와 감사 이벤트의 SHA-256이 일치할 때 무결성 일치를 표시한다.

격리된 로컬 Chrome에서 작성자 승인 차단, 승인자 로그인, 충돌 상태의 쓰기 요청 0건, 두 시점의 빨강·초록 변경 줄, 원문 이동·복사, 인계·반려, 독립 승인 및 PDF 발급을 확인했다. 내려받은 PDF 바이트에서 계산한 SHA-256이 화면에 표시되고 복사된 해시와 일치했다.

`pnpm typecheck`, `pnpm test` 12건, `pnpm build`, Chromium 스크립트 2건, `OPSPILOT_GUIDANCE_BROWSER=1` Chrome 회귀 4건, `ruff check src tests scripts`, 승인·복구 스모크와 합성 평가 스모크를 통과했다. Impeccable 검사 지적은 0건이다. 390·632·946·1186·1600px에서 가로 넘침 0px, 1440×900px에서 사이드바·탑바·검증 패널은 각각 220·48·340px이었다.

기본 Python에 개발 의존성이 없어 기존 `.venv`를 사용했다. 변경 전 `python -m pytest -q`는 315건을 통과했다. 변경 후 같은 전체 테스트를 임시 DB를 사용하는 네 그룹으로 실행해 316건을 통과했다. 기본 설정에서 건너뛴 Chrome 검사 4건은 위의 별도 실행에서 통과했다.

인증된 합성 요청의 Lighthouse 13.6 성능 점수는 데스크톱 87, 모바일 96이었다. 자동 접근성 점수는 두 환경 모두 100이었다. 운영 부하와 연구 성능은 미측정이다. 빌드는 로컬 Node 26에서 실행돼 저장소의 Node 24 범위 경고가 있었다. `ruff format --check`에서 지적된 네 Python 파일은 작업 전 버전에도 포맷 차이가 있었다.

Chrome 158과 격리된 합성 API를 사용해 웹 승인함을 22.1초 GIF로 녹화했다. 인용 원문, 잠긴 충돌 요청의 변경 줄, 독립 승인 및 PDF 내보내기를 담았다. `ffprobe`로 1280×852와 221프레임을 확인했고 `ffmpeg`로 전체 프레임을 디코딩했다. 녹화 중 잠긴 요청의 쓰기는 0건이었고, 내려받은 PDF의 SHA-256은 화면의 영수증과 일치했다. README 상단은 웹 시연을, Windows 실행 안내는 포터블 앱 시연을 연결한다. [웹 시연](portfolio/opspilot-web-demo.gif)

후속으로 README의 녹화 GIF를 Stageshow의 편집 가능한 React 장면에서 만든 16초 GIF로 교체했다. 커서의 인용 클릭, 규정 변경 줄 펼치기, 승인과 영수증 발급을 스크립트로 구성했다. 장면은 검증에 사용한 합성 요청과 PDF 해시를 재현한다. 프레임 시계로 내보낸 GIF가 1100×640px, 192프레임임을 확인하고 전체 디코딩과 주요 장면의 가독성을 확인했다. 시연 타입 검사, 웹 빌드와 단위 테스트 12건, Impeccable 검사도 통과했다. [편집 및 리허설 기록](../web/demo/REHEARSAL.md) · [웹 시연](portfolio/opspilot-web-demo.gif)

## 2026-11-24 — Windows 승인 흐름 15초 시연

Windows x64 v0.1.0 포터블 앱에서 합성 요청 A-103 한 건의 SOP 원문을 확인하고 별도 계정으로 승인했다. 응답 유실을 시연한 뒤 앱을 종료·재실행해 같은 영수증으로 한글 PDF를 저장했다. 응답 유실 직후 DB에 저장된 PDF의 SHA-256과 재시작 후 내보낸 파일을 대조했다. PDF 렌더링과 텍스트 추출로 한글 조치명과 출처 위치를 확인했다. [실행 화면을 편집한 15초 GIF](portfolio/opspilot-windows-demo.gif)

`ffprobe`로 GIF 재생 시간 15초와 1280×844 해상도를 확인했다. 프로젝트의 필수 파일 검사, 승인·응답 유실 스모크, 합성 평가 스모크를 통과했다.

## 2026-11-24 — 승인 PDF의 한글 조치명과 출처 위치

새 승인 PDF는 나눔고딕 원본을 포함하고 글리프와 텍스트 추출용 문자 매핑을 함께 기록한다. 합성 작업공간에서 별도 작성자와 검토자가 승인했고, 응답 유실 후 앱 인스턴스를 다시 시작해 같은 영수증, PDF 바이트, ETag를 확인했다. 저장된 과거 승인 PDF는 영수증과 함께 보존된다.

`python -m pytest -q tests/test_pdf_renderer.py tests/test_pdf_execution.py` 6건과 Ruff, 필수 파일 검사 통과. 한글과 영문이 섞인 긴 위치 250개가 들어간 보고서로 1 MiB 상한과 마지막 인용을 확인했다. Poppler로 합성 PDF 1페이지를 렌더링해 조치명과 출처 위치를 확인했고, pypdf로 같은 한글 문구를 추출해 대조했다. [합성 승인 PDF](portfolio/approved-report-sample.pdf)

## 2026-11-23 — Windows 포트폴리오 후보와 병합 검토 후속

Flutter 승인함은 승인 시점의 인용 ID별로 원문을 읽고 버전과 본문 해시를 대조한다. 서버가 허용한 대체 검토자는 사유와 승인 버전을 제출해 인계받을 수 있다. SQLite 스타트업은 내부 작업공간 메타데이터와 외부 마커를 확인한다. 완료된 PDF와 감사 기록을 열 때는 승인 당시 인용을 사용하고 현재 문서 ACL과 저장된 해시를 재검사한다. Hybrid RAG 평가는 모델 임베딩 호출에 실제 전달되는 출처를 추적한다.

Python 대상 회귀, Dart API 계약, Windows x64 Release 빌드, Ruff, 필수 파일 확인, 승인·영수증 유실 스모크 및 합성 평가 스모크를 실행했다. 실제 포터블 앱에서 31건 중 승인 원문을 열고 별도 계정으로 승인과 인계를 확인했다. 같은 영수증으로 저장한 PDF를 종료 후 다시 열어 재저장했으며 두 파일의 SHA-256이 일치했다. 포터블 ZIP의 1,244개 파일 해시와 패키지 내 엔진 소스를 대조했다. [화면과 PDF](PORTFOLIO_DEMO.md) · [합성 40건 수치·분모](../evaluation/pilot40-results.ko.md)

Windows 전체 Python 실행의 실패와 오류는 테스트 스위트의 소켓 초기화 `WinError 10014`에서 발생했다. 재실행 결과는 로컬 릴리스 검증 로그에 남겼다. Flutter SDK 정적 분석의 Material 사용 중단 안내 3건과 PDF 한글 조치·출처 위치의 이스케이프 표기는 남아 있다. GitHub Actions와 조직 운영 환경은 이번 로컬 확인에 포함되지 않는다.

## 2026-11-20 — 승인 요청 기한과 교대 승인함

격리 작업 사본에서 초안 복구 요청에 선택 검토 기한을 연결하고 기존 DB에 nullable 필드를 추가했다. 연체 목록은 조회 시각보다 기한이 앞선 승인 대기만, 기한 미지정 목록은 null인 승인 대기만 표시한다. 목록과 건수의 대상은 현재 ACL에서 볼 수 있는 항목으로 한정했다. 규칙 변경에 따른 만료 상태와 인수·승인 정책은 기존 동작을 유지한다.

변경 전 표준 Windows 실행은 소켓 오류 10014를 기록했다. 초기화 재시도 래퍼로 집중 API 54개와 전체 258개가 통과했으며 전체의 브라우저 3개를 별도 실행해 모두 통과했다. Chrome과 합성 ASGI 앱을 연결해 키보드 필터·기한 미지정·권한 회수 후 지연 감사 폐기를 확인했다. `pnpm test` 9개, `pnpm build`, `scripts.smoke_demo`, `scripts/eval_smoke.py`의 합성 8개도 통과했다. 실제 데스크톱 백엔드 자식 재시작은 기한 유무를 나눠 확인했다. 첫 시도는 소켓 오류 10014로 한 경우가 실패했으며, 두 번째 별도 실행에서 두 경우 모두 통과했다. WPF 설치 앱 화면과 실제 교대 운영은 별도 검증 범위다.

## 2026-11-07 — 개발 안내와 필수 파일 검사

시작 안내를 `START_HERE.md`, 단계별 작업을 `docs/development/`에 정리하고 현재 서버 인증·근거 권한·mock 실행 범위와 연결했다. 기존 안전 계약·권한·승인·멱등성·합성 평가 원본은 유지한다. 개발 안내 누락을 검사하지 못하는 새 회귀 1건을 먼저 재현한 뒤 필수 경로를 갱신했다. 임시 사본에서 다른 작업 디렉터리로 검사를 실행하고 개발 안내 또는 `AGENTS.md` 누락을 거부하는 3건을 확인했다.

Linux / Python 3.12.14에서 `python -m pytest -q` **170 passed**(기존 Starlette/httpx 경고 1개), `ruff check src tests scripts`, mock smoke, 합성 8개 smoke, 저장 prediction 평가 예제, 필수 24파일 검사와 `pip check` 모두 exit 0. 앱·데이터·UI 구현은 변경하지 않았다. 새 Windows·컨테이너·프런트 검증은 해당 commit의 GitHub CI 결과로 구분하며 연구·배포 Gate 수용은 변경하지 않는다.

## 2026-11-02 — Windows smoke 출력 인코딩

후속 공개 CI에서 Linux·컨테이너와 Windows 전체 pytest는 통과했으나 Windows smoke의 성공 메시지 화살표가 cp1252 stdout에서 `UnicodeEncodeError`를 냈다. 같은 cp1252 환경의 임시 DB smoke로 실패를 재현한 뒤 출력 구분자만 ASCII로 바꾸고 재검증했다. API·승인·실행·검증 조건과 시스템 인코딩 설정은 변경하지 않았다.

## 2026-11-02 — 공개 CI의 평가 예제 바이트 보존

첫 공개 CI의 Linux pytest·mock smoke·웹 빌드·컨테이너 검사는 통과했으나 평가 CLI가 `SHA256 mismatch: manifest.json`으로 실패했다. Windows matrix는 그 실패로 취소됐으며 pip 결함으로 단정하지 않는다. 기존 Windows fixture는 CRLF 바이트로 해시가 고정돼 있었지만 Git 정규화 blob은 LF였다. LF 체크아웃 export에서 같은 실패를 재현하고 `.gitattributes`로 평가 예제의 원본 바이트를 보존했다. 예제20개 파일은 줄바꿈 외 내용 변경0이며, 수정한 새 LF 체크아웃 export의 평가 CLI가 통과했다. 검증 로직·해시·라벨을 완화하거나 재작성하지 않았다. 후속 GitHub Actions 결과는 해당 커밋의 CI를 따른다.

## 2026-11-02 — 현재 검토자의 문서 ACL

원본 제품/실제 DB를 보존한 격리 사본에서 제안 상세·승인·최초 실행의 작성자 ACL 재사용을 수정했다. 새 회귀3실패/5통과→8통과, 전체 pytest159→167통과. Ruff, mock smoke, 합성8개, eval_compare 계약 예제, 필수24파일 검사 통과. 일반 Windows 검사에서 과거10014는 재현되지 않았다. 샌드박스 임시폴더/소켓 실패는 별도 기록하며 보안 설정은 바꾸지 않았다. [실행 명령·증거·제약](safety/REVIEWER_EVIDENCE_ACL_2026-11-02.md). 처음에는 Git identity 부재로 tree를 보존했고, 후속 승인으로 확인된 기존 GitHub noreply 작성자를 저장소 로컬에만 사용해 기준선/수정 커밋을 분리한다. 사용자 공개 승인은 OpsPilot GitHub 소스에 한정되며 앱 배포는 하지 않는다.

| 날짜 | 작업 | 명령 및 결과 | 한계/다음 단계 |
|---|---|---|---|
| 2026-10-19 | AI 구현 킷 생성: 결정적 EIE+FastAPI+SQLite(mock), 합성 타임라인, 승인·멱등성, 브라우저 시연 | `pytest -q`: 23 passed; `smoke_demo.py`: E2E pass; `eval_smoke.py`: 합성 8/8 (외부 평가 아님) | 실제 학습모델/Hybrid RAG/기업인증/외부평가 없음 |
| 2026-10-19 | Windows 개발 환경·수정 전 기준선 | 기본 `python` 3명령 exit 1: WindowsApps 별칭. bundled Python에는 pytest/FastAPI/설치된 프로젝트가 없어 실패. bundled Python으로 `.venv` 생성 후 `-m pip install -e '.[dev]'`. `.venv/Scripts/python.exe -m pytest -q`: 23 passed/1 warning; `scripts/eval_smoke.py`: 합성 8/8, exit 0; `scripts/smoke_demo.py`: 흐름 PASS 뒤 임시 DB 정리 WinError32, exit 1 | 새 직접 의존성 추가 없음. `.git` 없는 압축 해제 디렉터리로 code commit 미확보 |
| 2026-10-19 | G0 R00 1차 출처 검증 | EnterpriseRAG-Bench, AgentDojo, LangGraph의 공식 설명·GitHub API commit·코드 LICENSE를 [기록](research/PRIOR_ART_REVIEW.md). 원문 arXiv v3와 대조해 AgentDojo의 잘못된 학회 표기를 수정 | 데이터 다운로드·baseline 실행 없음. 데이터 이용 권리·독창성·성능은 미검증. G0 부분 검토 |
| 2026-10-19 | G1 D01 manifest 경계 강화 | `tests/test_split_integrity.py`: 최초 새 테스트 4 failed/3 passed → 구현 후 9 passed. 독립 리뷰의 앞뒤 공백 우회는 회귀 테스트 1 failed로 재현 → 거부 추가 후 10 passed. 빈 입력/비객체/필드 타입/SHA256 형식·대소문자/각 출처 키 교차/CLI 실패·성공 검증 | 기존 가짜 hash fixture를 결정적 SHA256로 변경한 이유는 새 형식 계약을 검증하기 위함. 원문 일치·근접중복·실제 데이터·독립 라벨 미검증으로 G1 부분 유지 |
| 2026-10-19 | G2 Windows SQLite 연결 누수 해결 | `tests/test_api.py -q -k database_connections_close`: 2 failed → 공유 connection에 `closing`+기존 transaction context 적용 → 2 passed. 첫 수정 후 테스트의 다른 스레드 검사 오류를 확인하고 test-only `check_same_thread=False`로 연결 보유·검사를 일관되게 함. `scripts/smoke_demo.py`: 임시 DB 정리까지 exit 0 | 테스트를 제거하거나 정책·트랜잭션 조건을 완화하지 않음. 실제 인증/외부 exactly-once 보장은 없음 |
| 2026-10-19 | 플랫폼·디자인 작업 범위와 실제 화면 점검 | [ADR-001](decisions/ADR-001-PLATFORM-AND-DESIGN.md) 작성. Product Design으로 로컬 분석→초안→승인→응답 유실→복구 6단계 캡처·검토. [결과](design/LOCAL_DEMO_AUDIT.md). Figma 연결 확인, Canva 검색은 재인증 필요로 실패 | UI 재구축·이미지 생성·외부 디자인 업로드·배포 없음. Figma Code Layers 비활성. 접근성·작은 화면은 미검증 |
| 2026-10-19 | 전체 회귀·실패 원인 기록 | UTF-8 모드 전체 검사에서 CLI subprocess의 CP949/UTF-8 디코딩 불일치로 31 passed/1 failed. CLI 테스트의 자식 프로세스와 캡처를 UTF-8로 고정 후 전체 `-m pytest -q`: **32 passed, 1 warning**; `-X utf8 -m pytest tests/test_split_integrity.py -q`: 10 passed. mock E2E·합성 8/8·`ruff check src tests scripts`·`scripts/check_package.py`·`pip check` 성공 | Starlette/HTTPX deprecation warning 1개 유지. 의존성 잠금·Docker·실제 CI·실제 모델/벤치마크는 미검증. 성능/비용/점수 미측정. [검증 산출물](../verification/windows-2026-10-19.json) |

| 2026-10-20 | 중단 작업 복구·기준선 | 이전 중단이 남긴 `tests/test_evaluation_metrics.py`에 대응 모듈이 없어 `python -m pytest -q`는 collection error 1건. 기존 `python scripts/smoke_demo.py`, `python scripts/eval_smoke.py`는 exit 0(합성 8개 일치). 중단 전 32 tests 통과 기록과 구분 | 테스트를 지우지 않고 대응 구현을 완성. 명령의 python은 PowerShell 세션 PATH 앞에 기존 .venv/Scripts를 추가해 실행 |
| 2026-10-20 | R00/R01 공식 8종 검토 | [CSV](research/prior_art_matrix.csv) 8행에 commit·고정 LICENSE 원문/SPDX·코드 범위·문서 명령·AI-only 검토자·시각 기록. 8행·SHA 형식·필수필드 로컬 assertion 통과. [collision matrix](research/NOVELTY_COLLISION_MATRIX.md)로 B2/B3/B4 가설/R1~R5 재점검 | 코드 LICENSE를 data/weights 권리로 해석하지 않음. 명령 실행·모델 호출·데이터 다운로드 없음. G0 수용 보류 |
| 2026-10-20 | P0 평가 지표 단위 | `evaluation_metrics.py`/`test_evaluation_metrics.py`: module 부재 red → **41 passed**. bool/NaN/inf·중복·동점·비적격 제안·all-abstain·cluster pairing·순서/seed·undefined replicate 검증 | risk/coverage·부분 AURC·paired percentile CI 계산 코드만 구현. 실제 알고리즘 성능 미측정. 서로 다른 coverage 구간의 부분 AURC 비교 금지 |
| 2026-10-20 | D01 원문·시간·분할 경계 | `evaluation_data.py`+신규 테스트: 부재 red → 기존 split 검사 포함 22 passed. 공용 분할 함수를 `split_integrity.py`로 이동하고 기존 CLI의 check export 유지. 이후 잘못된 snapshot·split case ID 교차 5 failed를 재현 → 검증 추가 | SHA256·source/revision family·정규화/5-token 근접중복·ACL·두 시점·label 분리·path containment 검증. dev가 holdout label을 읽지 않는 정상 경로 확인. 근접중복은 O(n²) 휴리스틱, source family 의미·인용 entailment·권리는 사람 검토 필요 |
| 2026-10-20 | P0 저장 prediction 비교 CLI | `scripts/eval_compare.py` 초기 3 failed를 확인한 뒤 구현. action/gold 근거·조건/예산·case 완전 일치·dev calibration·matched coverage·제출 비용상한·output 덮어쓰기 차단. 비용상한 누락을 실패 테스트로 재현하고 복구. CLI와 데이터 focused 28 passed 기록 | B0/B2 슬롯은 모든 보류/정답 복사 입력 fixture. 실제 검색기/LLM/NLI/Hybrid 실행 아님. B1/B3/B4 미구현을 보고서에 명시 |
| 2026-10-20 | 독립 AI 코드 리뷰와 holdout 순서 보강 | reviewer가 calibration 미도달/NaN/잘못된 threshold 및 research commit 누락보다 먼저 loader가 호출됨을 P1로 지적. **5 failed** 회귀로 재현 → 엄격 Calibration 모델과 commit/조건/scorer 검증을 loader 앞에 이동 → CLI **11 passed**. 마지막으로 고정 threshold에서 holdout coverage가 0.5로 하락한 경우 primary 비교 허용 버그를 1 failed로 재현해 수정 | 실제 독립 holdout 자료를 열지 않았고 가상 파일/spy로 검증. CLI opt-in은 로컬 파일 관리자에 대한 보안 경계나 독립 평가자 인증이 아님 |
| 2026-10-20 | D02 라벨 예시와 실행 증빙 | [라벨 기준](evaluation/LABEL_GUIDELINE.md), [runbook](evaluation/EXPERIMENT_RUNBOOK.md), [ADR-002](decisions/ADR-002-EVALUATION-CONTRACT.md), [30개 작성자 합성 dev 예시](../evaluation/examples/contract_v1/README.md), CI Windows/Linux matrix·E2E·계약 CLI 단계 추가. [최종 계약 보고서](../verification/g1-contract-final-2026-10-20.json)의 scorer hash·abstain/비교 보류 flag assertion 통과 | 5개 합성 문서군/15개 원문에서 파생된 30변형이며 독립 30사례가 아님. 실제 사람 검토 0건. GitHub CI·Docker 미실행. [외부 자산 최소 범위 제안](research/DATA_ACQUISITION_PROPOSAL.md)만 작성 |
| 2026-10-20 | 전체 최종 검증 | `python -m pytest -q`: **101 passed, 1 warning**. `python scripts/smoke_demo.py`: E2E exit 0. `python scripts/eval_smoke.py`: 합성 8/8 exit 0(benchmark 아님). `python -m ruff check src tests scripts`, `python scripts/check_package.py`, `python -m pip check`: 통과. 신규 계약 CLI exit 0 | Starlette/HTTPX deprecation warning 1개. 새 의존성·API 과금·외부 업로드·데이터 다운로드 없음. `.git` 부재로 commit/실제 PR 없음. 실제 모델·외부 성능/비용·G0/G1 통과·최종 점수는 미측정/보류 |

### 2026-10-20 위험 재평가와 다음 작업

- R1 중복: 8종 검토와 B2/B3 collision 경계를 기록했으나 실제 대조군이 없어 미해소. 효과 없으면 복잡도를 버리는 조건 유지.
- R2 범위: 한 업무 문제의 데이터/평가 경로만 확장. UI·새 ML·멀티에이전트 제품 기능은 추가하지 않음. 코딩 작업의 AI 하위 에이전트는 제품 런타임과 구별.
- R3 누수: 실행 전 source/hash/group/ID/근접중복 guard와 holdout 순서 수정. 실제 독립 출처·검토·봉인 holdout은 미확보.
- R4 보류 편법: no-proposal risk=null, coverage=0·target 미도달·누출은 별도 기록. 목표 미달/서로 다른 실제 coverage에서 primary risk 비교 보류.
- R5 부적합: T0와 T2 contract/research를 구별하고 모든 계약 출력의 성능 주장 허용값은 false. 실제 외부 데이터 평가 없음.

다음은 원천별 데이터 권리 확인과 승인할 최소 slice의 확정, 독립 라벨 검토자·holdout 확보다. 이 근거가 준비된 뒤 가장 단순한 실제 lexical B0 및 서버 유도 identity/Auth를 순차 구현한다. 현재 폴더에는 .git이 없어 계획의 PR 단위를 로컬 코드/검증 기록으로 남겼고 commit을 만든 것처럼 보고하지 않았다.

**매 PR마다 추가할 항목:** 기술 가설 / 관련 issue / 변경 이유 / 코드 파일 / 수행 테스트 / 실패 추적 / benchmark manifest / 위험 영향 / next step.

## 2026-10-20~22 · 인증된 포트폴리오 콘솔 단위

사용자의 최신 “실제 배포를 전제로 프로그램/UI 구현” 지시에 따라 ADR-003과 구현 계획을 먼저 작성했다. 기존 UI 후행 순서의 변경이며 G0/G1 연구 완료를 의미하지 않는다. `.git`이 없으므로 아래 단위는 로컬 변경·검증 단위이며 commit/PR을 만든 것이 아니다.

| 단위 | 변경 파일·실제 결과 | 실패/검증과 위험 |
|---|---|---|
| A03 인증/API | `auth.py`, `api.py`, `scripts/manage_users.py`, `tests/conftest.py`, `test_api.py`, `test_auth.py`, `smoke_demo.py`. PBKDF2 600k·salt, session hash/expiry/logout·HttpOnly/SameSite·CSRF·시도 제한, DB principal, 객체 scope·목록·감사, 계정 명시 생성 | 초기 auth 동작을 구현 전 red로 실행하지 못했고 연결 모듈 부재 ImportError만 관측했다. 이 단위를 엄격한 TDD 완료로 주장하지 않는다. 기존 actor JSON 테스트는 명시적 실제 로그인으로 전환했고 정책을 낮추지 않았다. 회귀 18개와 전체 검사로 현재 동작을 검증했다. 계정 회수/비밀번호 변경·OIDC·분산 제한 미완료 |
| 근거 저장소 | `evidence_store.py`, `test_evidence_store.py`. immutable snapshot/체크섬, SQL tenant/team/role·known cutoff 전처리, 단순 lexical overlap, 두 시점 상태·관계 표시 | 모듈 부재 red → 첫 5 tests pass. 다른 asset이 supersedes하는 오류 1 failed → 동일 asset/claim으로 제한. hidden/future 관계 ID가 응답에 노출되는 오류 1 failed → 허용/관측 동일 scope 관계만 반환. 최종 7 tests pass. ranking 감시 테스트의 완전 일치 비교를 부분 문자열 검사로 강화. BM25/외부 B0 실험은 아님 |
| 안전 리뷰 수정 | `api.py`, `test_auth.py`. 시나리오 자산 ACL, write 객체 scope 404, query 1000자 422, 저장 action 재검증 | 독립 AI 리뷰가 action만 DB 변조해 approve/execute 200·잘못된 work order를 만들 수 있음을 재현. 실패 테스트 후 승인/실행에서 EXPIRED/409·write 0으로 수정. foreign write 403/404 존재 oracle도 red → scope 검사 선적용으로 수정. DB 전체 관리자 변조 방어·비밀키 전자서명까지 구현했다고 주장하지 않음 |
| UI01 | `web/package.json`, `pnpm-lock.yaml`, `tsconfig.json`, `vite.config.ts`, `index.html`, `src/{main.tsx,styles.css,helpers.ts,helpers.test.ts,vite-env.d.ts}`. 로그인·조사·타임라인·승인함·실제 API/cookie/CSRF, 한국어 상태·접힌 JSON·로딩/오류/빈 상태 | 원 승인자 실행/복구 helper 1 failed → 조건 보강. 과거 분석에서 활성 초안 버튼을 발견해 helper 미export red → 읽기 전용 guard·설명 추가. 현재 정상 입력은 버튼 활성 유지. **4 frontend tests**, typecheck/build exit 0. API 브라우저 핵심 경로와 작은 화면 DOM 검사, [QA](design/CONSOLE_QA.md). 모바일 캡처 축척 이상·정식 접근성 검증은 한계 |
| DEP01 | `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `.gitignore`, `requirements-runtime.lock`, `RUN_WINDOWS.ps1`, `RUN_MAC_LINUX.sh`, `.github/workflows/ci.yml`, `scripts/check_package.py` | non-root·read-only root·data volume·healthcheck·loopback, UI build/Python runtime 단위. static 경로를 OPSPILOT_WEB_DIR로 분리해 noneditable 설치 대응. Compose config exit 0. Docker Desktop daemon은 unable to start로 실제 build/run 못함. CI 설정을 실제 실행으로 계산하지 않음 |
| 문서·제출 설명 | README, ADR-003·계획, DEPLOYMENT, EIE_CONTRACT, THREAT_MODEL, THIRD_PARTY_NOTES, GATE_STATUS, TASK_BOARD, SCORECARD, PORTFOLIO_DEMO, QA·화면·검증 JSON | 구현/미구현·hash vs 서명·합성 vs 외부 평가 구분. 프런트 의존성은 20일 설치했고 이후 사용자 규칙 갱신 뒤 신규 설치/외부 업로드/유료 호출/외부 데이터 다운로드/공개 배포 없음. 실제 촬영 영상 없음 |

### 실행 증거와 실패 경과

- 시작 시 전체 baseline은 100 passed / 1 setup error(WinError 10014)였다. 21일 전체 재실행은 **111 passed / 2 setup errors**. Python asyncio/socketpair 생성에서 앱 없는 최소 코드와 설치된 Python 3.12.10에서도 같은 OS 오류를 관측했다. 실패 로그는 `verification/console-pytest-2026-10-21.log`, auth 진단은 `verification/auth-retry-2026-10-21.log`, `auth-primed-2026-10-21.log`다.
- 22일 `.venv/Scripts/python.exe -m pytest -q --tb=short`를 PTY에서 실행해 **114 passed, 1 Starlette/HTTPX deprecation warning, 55.86s**, exit 0. skip·정책 우회·stdlib patch·전역 Winsock 변경 없음. 터미널 방식이 근본 해결이라는 결론은 내리지 않는다.
- `python scripts/smoke_demo.py`: 실제 로컬 계정 로그인→분석→초안→독립 승인→mock 유실→복구, exit 0. `python scripts/eval_smoke.py`: **합성 8/8**, exit 0, 외부 benchmark 아님.
- `pnpm test`: **4 passed**. `pnpm build`: `tsc --noEmit`과 Vite 빌드 exit 0, JS gzip 약 77 kB. 사용자 지연/P95나 성능 개선율은 미측정이다.
- `python -m ruff check src tests scripts`, `python -m pip check`, `python scripts/check_package.py`: 모두 exit 0, 필수 20개 누락 0. `docker compose config -q`: exit 0. daemon 조회 실패를 Compose 구문 검사의 성공과 혼동하지 않는다.
- 21일 브라우저에서 engineer 초안·승인 잠금 → reviewer 승인 → 응답 유실 → 영수증 복구/SUCCEEDED·감사 4건 확인. 22일 최신 빌드에서 로그인, A-105 충돌 차단, A-104 과거 v1/읽기 전용, A-103 현재 v2/초안 활성 재확인. 기본 uvicorn 명령도 22일 PTY에서 loopback으로 시작했다.
- [최종 코드 hash·검증 기록](../verification/console-final-2026-10-22.json), [브라우저 기록](design/CONSOLE_QA.md). 실제 외부 모델 성능·연구 독창성·채용 점수는 미측정/보류다.

### R1~R5 및 다음 우선 작업

- R1 중복: 실제 B2/B3/B4 비교가 없어 미해소다. UI와 auth 구현이 연구의 신규성 근거는 아니다.
- R2 범위: 사용자 요청에 따라 인증 콘솔·배포 경로만 확장했다. 관련 없는 ML·런타임 멀티에이전트·노드 편집기는 추가하지 않았다.
- R3 누수: DB 검색 후보와 관계 metadata에서 scope·관측 시점 누출을 차단했다. 실자료·source family 의미·독립 holdout은 미확보다.
- R4 보류 편법: 정상 A-103 조치 초안은 유지하고 충돌/과거 경계만 잠갔다. 정상 업무 coverage의 실제 외부 수치는 측정하지 않았다.
- R5 벤치 부적합: 합성 smoke·작성자 예시·local UI QA를 외부 benchmark와 구별한다. B0~B4 입력 파일은 실제 모델 실험이 아니다.

다음 순서: (1) 정상 Docker/Linux 환경에서 이미지 build/run·CI와 Windows socket 원인 재확인, (2) 계정 회수/세션 폐기·HTTPS/proxy·백업 복원·감사 보존, (3) 사용자 승인 범위가 확정된 실제 자료·독립 라벨/holdout 확보 후 동일 예산 lexical B0와 시간 비교군부터 측정, (4) 별도 mock 프로세스/outbox 장애 검증. 외부 포트 공개·실업무 write·API 과금은 실행하지 않았다.

## 2026-10-22 후속 · 계정 회수와 새 경로 복원

[ADR-004](decisions/ADR-004-ACCOUNT-RECOVERY.md)로 범위와 race/복원 경계를 먼저 확정했다. 기존 `.local` 계정의 암호·활성 상태를 변경하거나 실제 운영 DB를 교체하지 않았다. 새 패키지·외부 연결·공개 배포는 없다.

- 계정 단위: `auth.py`, `scripts/manage_users.py`, `tests/test_account_lifecycle.py`. 기능 부재 **5 failed** → disabled/session_version migration·회수 트랜잭션·발행 직전 재검증 → 5 passed. CLI action 테스트 **2 failed/1 passed** → create 호환·disable/revoke CLI. 테스트 추가 위치 오류로 1 failed/8 passed를 관측하고 해당 부정 입력 블록을 원래 테스트로 되돌렸다. 최종 **11 focused passed**: 기존 token 차단·다른 계정 보존·폐기 후 정상 새 로그인·hash 계산 도중 회수/폐기·legacy migration 반복·CLI create 호환·비밀번호 prompt 금지·API 401 경계.
- 백업 단위: `database_backup.py`, `scripts/backup_db.py`, `tests/test_database_backup.py`. 모듈 부재 red → **8 passed**. 원본 read-only SQLite backup API, integrity_check·필수 table 검증, 임시 파일 실패 cleanup, 같은/기존 목적지 거부, os.link로 overwrite 없는 게시. restore는 복원본의 저장 session을 삭제한다. 동시 쓰기 snapshot 실험·암호화·보존 정책·실운영 DB 교체는 하지 않았다.
- 배포 연결: Docker에 backup CLI를 포함하고 `check_package.py`를 24개 필수 파일로 확장했다. DEPLOYMENT·THREAT_MODEL·GATE_STATUS·TASK_BOARD·SCORECARD·README를 현재 상태에 동기화했다. 백업 이후 계정 회수/암호 변경이 snapshot 복원으로 되돌아가는 한계를 명시했다. 계정 회수/복구는 아직 OIDC/전체 수명주기·운영 재해 복구 SLA의 증거가 아니다.

### 현재 코드 검증 · 이전 114 green과 구별

1. `python -m pytest -q --tb=short` 전체: **122 passed / 2 failed / 9 errors**, 모두 테스트 루프 생성의 WinError 10014. 앱 없는 `asyncio.new_event_loop()` 반복에서도 통과·10014가 섞이는 최소 재현을 확인했다. 기본 라이브러리 패치·socket 예외 무시·skip을 추가하지 않았다.
2. artifact 저장을 포함한 마지막 전체 실행 `python -m pytest -q --tb=line --color=no --junitxml=verification/recovery-pytest-2026-10-22.xml`: **127 passed / 1 failed / 5 errors / 0 skipped**, exit 1. XML assertion으로 각 failure/error에 10014가 포함되는 것을 확인했다. [전체 로그](../verification/recovery-pytest-2026-10-22.log), [현재 검증](../verification/recovery-final-2026-10-22.json). **현재 전체 통과·작업 수용 완료로 표시하지 않는다.**
3. 신규 focused 계정 **11 passed**, backup **8 passed**, Ruff·pip check·필수 파일24개(누락0)·Compose config exit0. 합성 eval smoke **8/8** exit0(benchmark 아님). `smoke_demo.py` 최신 실행은 같은 asyncio/socketpair 오류로 exit1. 묶음 shell의 마지막 exit0을 smoke 성공으로 계산하지 않았고 [별도 실패 로그](../verification/recovery-smoke-2026-10-22.log)를 보존했다.
4. 소유하던 구 uvicorn 프로세스를 종료하고 **새 auth 코드로 기본 uvicorn 명령을 loopback에서 재시작**했다. 별도 동기 HTTP client 2개로 로그인→분석→초안→작성자 승인403→독립 승인→mock 유실→영수증 복구→재시도 동일 영수증→감사 조회→logout/replay401을 실제 서버에서 확인했다. [실제 HTTP 기록](../verification/recovery-live-http-2026-10-22.json). 이 결과가 in-process smoke/전체 pytest 실패를 대체하는 green은 아니다.

### 위험과 다음 작업

R1/R3/R4/R5 연구 제약은 그대로다. R2 범위는 계정·복구라는 배포 경계로 제한했다. 새로운 설계 문제: 복원은 권한/암호 상태도 과거 snapshot으로 되돌리므로 세션 폐기만으로 계정 회수 목록까지 복구되는 것은 아니다. 이미 시작된 요청의 강제 취소도 보장하지 않는다.

다음은 Windows socket/정상 Linux Docker 환경에서 **현재 133개 전체 재검증**과 이미지 build/run·CI다. 이 안전 게이트가 남아 있으므로 새 모델/RAG 확장으로 넘어가지 않는다. 이후 HTTPS/proxy·감사 보존·계정 암호 변경/재활성화·복원 전환 절차를 수용하고, 실제 자료 승인이 확보되면 lexical B0부터 측정한다. 현재 외부 성능/95점·기업 운영 배포 준비 완료는 보류다.

추가 호스트 진단: `wsl --status`를 UTF-16LE로 읽어 **exit50 / WSL 미설치**를 확인했다. Docker settings의 WSL engine은 true, Desktop status는 starting이다. 필수 backend 요소 누락을 [공식 문서](https://docs.docker.com/desktop/features/wsl/)와 대조했다. 설치 후보는 Microsoft `wsl --install --no-distribution`이며 관리자 권한/재부팅이 필요한 OS 변경이므로 최신 AGENTS 규칙에 따라 사용자 승인을 요청했다. 승인 대기 중에는 설치·전역 설정·재부팅을 하지 않았다. WSL 미설치가 Python10014의 원인이라는 주장은 하지 않는다.

## 2026-10-22 후속 · 승인된 WSL2 설치

사용자가 “WSL2 설치를 승인합니다 — 재부팅은 제가 진행”으로 범위를 확정했다. 최초 비관리자 실행은 exit1로 설치되지 않았고, 관리자 권한으로 `wsl --install --no-distribution`을 실행해 **exit0**을 확인했다. WSL `--version`/`--status`/`--list`를 실제 호출해 WSL 3.0.3.0, 기본 버전2, 최초 별도 배포판 없음이 확인됐다. 이후 Docker Desktop이 생성한 `docker-desktop`에서 `uname -r`이 **6.18.54.1-microsoft-standard-WSL2**를 반환했고 Running/VERSION2였다. 별도 Ubuntu 설치·자동 재부팅·공개 배포는 하지 않았다.

`docker desktop restart --timeout 60`은 init 응답 대기로 시간 초과(exit1), `docker version --format '{{json .Server}}'`은 API500(exit1)이었다. WSL 설치 성공을 컨테이너 성공으로 계산하지 않는다. 확인한 CBS/Windows Update 재부팅 대기 key는 false였다. 사용자가 예정한 재부팅 이후 WSL·Docker 응답·build/run·현재 전체133개 재검증을 이어간다. [구조화 설치 기록](../verification/wsl-install-2026-10-22.json), [현재 코드 검증](../verification/recovery-final-2026-10-22.json)에 이전 실패와 새 호스트 상태를 구분했다.

이번 단위는 호스트 설치·상태 문서만 변경했다. 앱 로직·의존성 명세·계정·기존 DB는 수정하지 않았고, 앱 테스트를 반복해 기존 127 pass/1 failure/5 errors를 지우지 않았다. R1/R3/R4/R5 연구 제약은 그대로이며 R2 범위는 컨테이너 선행조건으로 제한했다. Docker 내부 init 대기 원인은 아직 확정하지 않았고 WSL과 WinError10014의 인과관계도 미입증이다. 도구는 PowerShell/Windows Installer·Python subprocess와 문서 위치 확인용 읽기 전용 탐색 에이전트를 사용했다.

문서 갱신 후 `python scripts/check_package.py`는 필수24개 누락0(exit0), `docker compose config -q`도 exit0이었다. 두 JSON의 설치 exit0·자동 재부팅 false·기존 pytest 실패 보존 assertion을 통과했다. Compose 구문 통과를 엔진 실행으로 계산하지 않는다.

## 2026-10-22 후속 · Docker 실제 복구와 Linux 전체 검증

사용자가 실패·오류를 실제로 수정하라고 요청해 Superpowers 원인 추적·검증 흐름과 Ponytail의 최소 변경 원칙을 적용했다. 목적은 테스트 삭제/예외 무시 없이 기존 앱의 배포 실행 경로를 복구하는 것이다. 앱 정책·인증/ACL·DB 내용·의존성 명세는 바꾸지 않았다. 이전 에이전트 세션이 종료된 뒤 실제 파일 로그를 회수해 상태를 다시 확인했다.

1. 시작 검사: `.venv/Scripts/python.exe -m pytest -q --tb=short --junitxml=verification/runtime-baseline-pytest-2026-10-22.xml` → **126 passed / 7 errors / 0 skipped**, exit1. 각 error가10014인 것을 XML assertion으로 확인했다. `smoke_demo.py`도10014로exit1, `eval_smoke.py`는합성8/8 exit0. 이전127/1/5를 최신 결과로 재사용하지 않았다.
2. 소켓 진단: 앱 없는 Python·정확한 타입의 native Winsock listen에서도IPv4 10014, 별도IPv6 비교25/25 성공. Winsock catalog는Microsoft mswsock.dll뿐, Python로드 모듈도Windows/Python뿐이었다. 자식프로세스의 `__COMPAT_LAYER` 제거 비교도실패해 호환성 변수·작은 backlog를 해결책으로 사용하지 않았다. 보안 예외/stdlib patch/skip/Winsock reset을 넣지 않았다. 메모리 압박도 관측했으나10014 원인으로 단정하지 않았다. 최하위 OS/driver 원인은 미확정이며 사용자 직접 재부팅 후 재검증을 요청했다.
3. Docker 복구: version 조회의 pipe 부재/timeout, Desktop start/stop timeout을 확인했다. Docker용 배포판만 `wsl --terminate docker-desktop`로 종료(exit0, unregister/디스크삭제 아님)하고 `docker desktop restart --timeout 60`으로 재시작(exit0)하자 **Desktop4.95.0 / Engine29.8.2**가 응답했다. 이 절차로 복구됐다는 관측이며 내부 정지 원인까지 확정한 것은 아니다. Windows 재부팅은 하지 않았다.
4. 실제 `docker compose build --progress plain` →exit0, `docker compose up --no-build -d --wait --wait-timeout 90` →exit0/Healthy. Node24·Python3.12 공식 base와 기존 lock/pyproject 의존성만 사용했다. 실제 inspect로 UID10001·read-only root·ALL cap drop·no-new-privileges·127.0.0.1:8000 바인딩을 확인했다. 현재 서비스는 기본 계정 없이 시작하며 계정 생성은 운영자 CLI 절차다. 공개포트·유료 API·외부자료·새기술을 추가하지 않았다.
5. 첫 Linux 검증은 read-only 컨테이너의 `/data` volume을 마운트하지 않아 import 때 DB 경로 오류였다. [최초 실패 로그](../verification/linux-container-initial-2026-10-22.log)를 보존하고 **검증용** `OPSPILOT_DB=/tmp/import-default.sqlite3`를 지정했다. 서비스 정책을 바꾸지 않았다. pytest9.1.1/httpx0.28.1은 pyproject dev 범위로 임시 `/tmp/verification-deps`에 설치했으며 서비스 이미지는 그대로다.
6. Linux Python3.12.15에서 전체 **133 passed / 0 failed / 0 errors / 0 skipped / dependency warning1개, 68.88s**, exit0. `smoke_demo.py` 실제 로컬 세션→분석→승인→유실→복구 exit0. 합성 `eval_smoke.py`8/8 exit0. 경고는 Starlette/HTTPX deprecation이며 새 패키지를 임의 추가해 없애지 않았다. [전체 로그](../verification/linux-container-2026-10-22.log), [XML](../verification/linux-pytest-2026-10-22.xml), [명령 exit 기록](../verification/linux-commands-2026-10-22.json).
7. 설치 이미지 자체도 `--network none`·UID10001·read-only root·임시 DB로 실행해 **실제 HTTP** 가상계정2개 로그인→분석→초안→위조actor를 보낸 작성자 승인403→독립 승인→mock 유실→receipt복구→같은receipt재시도→감사→logout후cookie재생401을 통과했다. 테스트컨테이너·임시DB는 종료 시 정리됐고 서비스 volume/기존계정은 수정하지 않았다. 별도로 실제 Compose의 health·HTML/JS/CSS200·미인증401을 확인했다. [이미지 E2E](../verification/container-image-e2e-2026-10-22.json), [서비스 HTTP/설정](../verification/container-http-2026-10-22.json). 이번 브라우저 상호작용은 도구가 없어 미실행이다.

변경 파일은 README·DEPLOYMENT·GATE_STATUS·TASK_BOARD·SCORECARD·WORK_LOG와 검증 로그/XML/JSON·재현 runner2개다. runner는 처음 `.local`에서 실행했고 자격증명 없는 동일 코드를 `verification/`으로 옮겨 재현 입력으로 보존했다. [현재 코드 hash·상태](../verification/runtime-final-2026-10-22.json)는 Windows 실패·최초 harness 실패를 삭제하지 않고 Linux 통과와 구분한다. `.git`이 없어 commit/PR은 만들지 않았다.

R1 중복·R3 실자료누수·R4 정상업무coverage·R5 외부benchmark 적합성은 여전히 연구 미해소다. R2는 기존 배포경로 복구로 제한했다. 발견한 설계/운영 문제: API module import가 기본 DB를 초기화하므로 검증프로세스도 쓰기 가능한 **별도** DB 경로가 필요하다. 이번에는 명시적 환경설정으로 격리했으며 startup/lifespan 재구조화는 하지 않았다. 다음은 사용자 재부팅 후 Windows 원인 재확인, HTTPS/proxy·감사/복원 전환 수용과 실제 GitHub CI, 승인된 실제 자료의 lexical B0 평가 순서다. 로컬 Docker 수용이 기업 운영/공개 배포·외부 성능·95점 완료를 뜻하지 않는다.

최종 확인: Ruff는 src/tests/scripts와 runner 2개까지 통과했고 필수24개 누락0·Compose 구문도 통과했다. 다만 이어진 Compose 조회에서 Docker pipe가 사라졌고 Desktop 프로세스 종료를 관측했다. 일반 `Start-Process Docker Desktop.exe -WindowStyle Hidden` 재실행 뒤 **같은 컨테이너**가 자동 Healthy로 돌아왔다. 종료 원인·장기 지속성은 미확정이며 Application crash event도 조회 범위에서 발견하지 못했다. 성공 snapshot을 계속 실행 보장으로 표현하지 않도록 읽기 전용 근거 검토의 지적을 문서/JSON에 반영했다.

브라우저 도구가 다시 노출된 뒤8000 접근을 시도했지만 시작 중 REFUSED·호스트 회복 뒤 FAILED가 나와 이번 UI 상호작용을 끝내지 못했다. HTTP 검증을 브라우저 성공으로 대체하지 않았고 우회 브라우저도 사용하지 않았다. Docker 복구 후 Windows 소켓 최소 probe를 한 번 더 실행했다: IPv4 listen60/60, socketpair55/60·10014 오류5개. [원시 진단](../verification/windows-socket-post-recovery-2026-10-22.json), [최종 상태](../verification/runtime-final-2026-10-22.json). Windows 오류 해결 판정은 계속 보류다.

## 2026-10-23 · 재부팅 보고 후 검사와 컨테이너 Chrome 검증

사용자가 재부팅 완료를 알렸다. Superpowers 원인 추적·검증, Ponytail 최소 변경, Auto Model Router의 모델 선택을 적용했다. Router가 선택한 Luna/medium 읽기 전용 진단 에이전트로 Windows 모듈/레지스트리와 XML 실패 분류를 확인했다. 앱 기능·테스트·의존성은 수정하지 않았으며 이전 Linux/빌드 입력36개 SHA256이 동일함을 assertion으로 검사했다. 코드 변경 단위가 아니므로 새 실패 테스트를 만들지 않고 필수 baseline과 실제 UI 경계를 검증했다.

1. `.venv/Scripts/python.exe -m pytest -q --tb=short --junitxml=verification/reboot-windows-pytest-2026-10-23.xml` → **133개 중120 passed / 2 failures / 11 errors / 0 skipped**,174.76s, exit1. XML의 실패·오류13건 모두10014를 포함함을 assertion과 별도 읽기 검토로 확인했다. `scripts/smoke_demo.py`는 루프 생성10014로exit1, `scripts/eval_smoke.py`는합성8/8 exit0. [명령/exit](../verification/reboot-windows-commands-2026-10-23.json), [pytest XML](../verification/reboot-windows-pytest-2026-10-23.xml). 테스트를 제거·skip·예외 무시하지 않았다.
2. 앱 없는 socketpair probe: IPv4 **33/60 성공·27건10014**, IPv6 **60/60 성공**. [진단](../verification/reboot-socket-2026-10-23.json). Windows/Python 모듈29개에서 verifier/compat 관련 이름은 없었고 Python IFEO/SilentProcessExit key도 없었다. 시스템 FTH Enabled=1은 Python 적용 증거가 아니며 원인은 미확정이다. 커널 LastBoot가10/21로 관측돼 사용자가 수행한 재시작 범위를 질문했으나 이 기록 시점에는 답이 없다. 재부팅 완료 보고를 부정하거나 해결로 계산하지 않았고 자동 재부팅·전역 설정·Winsock reset은 실행하지 않았다.
3. Desktop/pipe가 없는 상태에서 표준 `Docker Desktop.exe`를 hidden 실행했다. 정상 시작 대기 뒤 **기존 컨테이너3f3909ddfc71**가 Healthy로 복구됐다. UID10001:10001·read-only·cap drop·no-new-privileges·127.0.0.1:8000과health200을 재확인했다. 서비스 재생성·volume/기존 계정 변경은 없었다. 이전10/22 Linux133개·두 스모크는 날짜를 유지하고 이번 새 실행으로 재사용하지 않았다.
4. CUA Chrome에서 서비스8000 로그인 화면을 확인했다. 동일 이미지의 별도 `opspilot-browser-verify-20261023` 컨테이너를 loopback18010·non-root·read-only·tmpfs DB로 띄워 테스트 전용 engineer/reviewer 계정으로 로그인→현재A-103·타임라인→초안→작성자 승인 비활성→독립 승인→mock 응답 유실→영수증 복구/실행 완료·감사4건을 확인했다. engineer로A-105 충돌과A-104 과거9/20 v1·읽기 전용의 초안 차단도 확인했다. 실제 UI는8개 경로이며 pytest 수나 외부 평가에 합산하지 않는다. [화면/QA](design/CONSOLE_QA.md).
5. 승인/복구 및 충돌/과거 확인에서 콘솔warn/error0건을 관측했다. 원래 탭의 제어 연결이 끊겨 새 Chrome 탭으로 계속했다. 날짜 fill이 React state에 반영되지 않아 AX setValue로 표시 날짜를 확인했고 fullPage screenshot 시간 초과는 viewport 캡처로 대체했다. 성공하지 않은 첫 과거 분석/캡처를 성공으로 기록하지 않았다. 테스트 컨테이너 ID를 확인한 뒤 종료·자동 제거했고 Docker 목록에서 부재를 확인했다. 서비스8000 로그인 화면은 남겼다.

변경: README·DEPLOYMENT·GATE_STATUS·TASK_BOARD·CONSOLE_QA·SCORECARD·WORK_LOG, 새 검증 JSON/XML/log와 JPEG3개. [최신 상태·hash·정리 증거](../verification/reboot-final-2026-10-23.json). `.git`이 없어 commit/PR은 없으며 공개 배포·외부 업로드·모델/데이터 다운로드·유료 호출은 하지 않았다. 실제 사용 도구는 PowerShell/Python/Docker CLI·CUA Chrome·모델 선택용 Router와 읽기 전용 하위 에이전트다.

위험 재검토: R1 중복 연구·R3 누수·R4 과도한 보류·R5 benchmark 부적합은 실원본/독립 라벨/B0~B4 실험 부재로 그대로다. R2 범위는 기존 런타임·UI 검증에 한정했다. 새로 확인한 동작 오류는 없으나 **Windows native socket 원인, 재시작 범위, Desktop 종료 원인·장기 안정성**은 미해결이다. 다음은 해당 OS 경계 해소·실제 CI/HTTPS 수용이며, G0 자산 권리/다운로드 범위·G1 독립 검토를 확보한 뒤 실제 lexical B0부터 측정한다. 외부 배포·연구 수용·95점은 계속 보류다.

마지막 정적 확인: `python scripts/check_package.py` exit0(필수24개 누락0), 보고서의 Windows 수치/exit·Linux 날짜·임시 컨테이너 제거·미배포 상태 assertion 통과, 앱 입력36개 hash 일치, 문서7개의 로컬 링크 누락0이었다. 별도 읽기 전용 검토도 같은 수치·117개 링크를 확인했다. UI/앱 코드는 바뀌지 않아 Linux 전체 테스트·frontend build를 문서 변경 뒤 반복 실행하지 않았다.

## 2026-11-02 · UI02 현재 근거 검토 상태와 승인함 동기화

공개 OpsPilot의 `caa8902`를 별도 클라우드 폴더에 복제하고 기능 브랜치에서 작업했다. DocFlowLab·원본 PC·사용자 DB는 수정하지 않았다. 개발·디자인·독립 QA·최종 코드 검토 역할을 나눴다. 기존 G0/G1은 외부자료 권리/독립 라벨이 미확보여서 연구 완료를 선언하지 않으며, 이번 단위는 이미 구현된 승인 흐름의 확인 가능한 결함으로 제한했다. 새 라이브러리·실제 쓰기 도구·실계정·외부자료·과금은 추가하지 않았다.

문제: 검토자 ACL 회수·근거 변경 시 API는 변경 요청을 거부했지만 UI가 빈 근거를 원본에서 확인하라고 안내하며 승인/최초 실행을 활성화했다. 현재 principal·저장 action/fingerprint·최신 근거를 확인하는 `evidence_reviewable`과 명시적 잠금/재조사 안내를 연결했다. 숨겨진 문서의 사유·메타데이터는 노출하지 않는다. GET으로 제안 상태를 변경하지 않으며, 원 승인자의 기존 영수증 복구를 유지한다. 오류/새로고침 뒤 목록·상세를 함께 갱신하고 조회 실패 시 이전 조작을 제거한다.

검증: 초기 pytest 미설치 후 기존 lock으로 venv를 구성했다. pnpm 기본 캐시가 쓰기 불가여서 `/tmp`의 XDG/store 경로로 설치했고 잠금 파일은 바꾸지 않았다. baseline `pytest -q`167개·두 스모크 통과. 새 API 회귀10실패/프런트1실패 → API10통과/프런트5통과. 최종 `pytest -q`169통과(기존 경고1), Ruff·`pnpm build`·`smoke_demo.py`·`eval_smoke.py`합성8/8·`eval_compare.py`계약예제·`check_package.py`필수24개·`pip check`·`git diff --check` 통과. 정답 fixture 계약/스모크는 연구 성능이 아니다.

실제 Chromium은 정상 승인 가능, 권한 회수 후 승인/최초 실행 잠금, 복구 유지,409 뒤 건수 동기화, 재조회 실패 뒤 이전 버튼 제거를 확인했다. 실행 응답과 상세 GET을 함께 유실시켜도 GET 재선택으로 복구하며 실행POST1회·작업1건을 유지했다.390px 문서 넘침과 관측 JS 예외가 없었다. 최종 문구 조정 뒤 디자인 화면을 재캡처했고 임시 서버3개는 종료했다. [증거·화면·재현 경로](design/REVIEW_READINESS_2026-11-02.md).

현재 준비 상태는 조회 순간의 안내이며 서버 변경 검증이 최종 권한이다. Windows WPF·설치기·운영 전체 안전성·G0/G1 연구 수용은 검증하지 않았다. GitHub에는 기존 승인된 connector 권한으로 기능 브랜치를 게시하고 정확한 remote revision/CI를 별도로 확인한다. main merge·release·visibility 변경은 하지 않는다.

게시 결과: 기능 브랜치 생성 API가403 `Resource not accessible by integration`으로 거부됐다. 원격 브랜치 부재·main `caa8902` 유지 확인. 허용되지 않은 쓰기를 우회/재시도하지 않았고 push·PR·새CI는 실행되지 않았다. 구현 커밋 `72978b0`과 후속 거부 기록 커밋을 로컬에 보존하고 binary patch·Git bundle·소스ZIP을 생성했다. [정확한 요청·결과](../verification/proposal-review-publication-2026-11-02.json). 기존 연동의 쓰기 접근이 해소되면 보존한 기능 브랜치를 정상 게시해야 한다.

## 2026-11-06 승인 입력 맥락 확인

- 공개 LangChain HITL의 실행 전 인자 검토 패턴을 [좁은 범위](../replica/recon.md)로 분석했다. 기존 승인함에서 누락되던 초안의 claim_key/effective_at/known_as_of를 현재 근거 권한 검증 뒤 review_context로 반환하고 KST로 표시한다.
- 독립 승인·fingerprint·기존 근거 ACL·실행/복구는 유지한다. 권한 회수 시 review_context=null이며 조회는 상태·감사·mock 원장을 쓰지 않는다.
- RED: 신규 2개 테스트 모두 review_context KeyError, exit 1(호스트 실행). 구현 후 전체 검증 및 제한은 replica/verification.md에 기록한다. 초기 sandbox TEMP 생성 오류와 TestClient 정지는 검증 성공으로 계산하지 않았다.
- 형제 temporal-decision-comparison 브랜치는 ancestor가 아니며 병합하지 않았다. 기존 proposal-review-readiness 기준을 보존했다.

최종 호스트 확인: 전체 pytest 171 passed(기존 경고 1), smoke E2E PASS, eval_smoke 합성8/8, 모두 exit 0. TypeScript noEmit exit 0. 브라우저 시각/WPF/운영 수용은 별도이며 미실행이다.
## 2026-11-02 · A05 관측 시점별 판정 변화 비교

사용자가 버그/UI뿐 아니라 프로젝트의 실제 핵심 기능 발전을 요청해 기존5bd503f를 보존한 `feat/temporal-decision-comparison`을 만들었다. 개발·디자인·독립 QA가 기존 API/실제 A-104 흐름을 각각 확인했다. 실행 사전 점검은 기존 준비 상태·mock 실행과 중복되고 설비 영향 모델이 없으며, 요청별 감사 이력도 이미 있어 새 기능으로 포장하지 않았다. Product Design get-context 브리프와 후보 검토로 고정 유효 시점·두 관측 시점의 판정 비교를 선정하고 [ADR-005](decisions/ADR-005-TEMPORAL-COMPARISON.md)에 이유·수용 조건을 먼저 기록했다. 제공된 skill context preflight 스크립트 리소스는 읽기 불가라 저장 컨텍스트를 사용한 것으로 표시하지 않았다.

구현: 비교 입력/응답 타입·순서/timezone 검증, 읽기 전용 비교 API, 상태/조치/인용 전체 metadata의 결정적 차이 계산을 추가했다. 두 조회를 같은 query_only SQLite 트랜잭션으로 묶고 각 cutoff의 SQL ACL/known 선필터를 유지한다. 타임라인에는 두 결과·인용 변화·A104 예시·현재ACL 안내와 오류/빈/로딩 상태를 연결했다. 비교 결과를 초안 생성/승인에 연결하지 않는다. 새 라이브러리·계정 권한·외부 자료·실제 명령·배포·과금은 없다.

검증: baseline169개·두 스모크·frontend5개 통과. 초기 새15개404 RED → endpoint/동일snapshot/metadata/order 포함 최종21개 GREEN. 중간 전체185개 이후 추가5개 테스트를 포함해 최종 전체190개(34.21s, 기존 Starlette/httpx 경고1)·frontend5개·TypeScript/build·Ruff·mock E2E·합성8/8·평가계약예제·필수파일24개·pip check·diff 검사 통과. 합성/fixture 결과는 연구 성능이 아니다.

독립 Chromium12개 검사에서 과거 판단과 사후 정정, 변경 없음/충돌/비인가 빈 결과, 오류/재시도·결과 초기화,390px를 확인했다. 비교 전후 제안/작업/감사 전체 행 불변과 기존 UNKNOWN 영수증 동일ID 복구·작업1건을 검증했다. 두 읽기 사이 ACL 회수는 같은 snapshot을 유지하고 다음 요청에 반영했다. 디자인 화면의 의도적503 콘솔1건과 페이지 예외0을 구별했다. 별도 코드 검토도 차단 결함 없이 비교21·기존 ACL/근거17·frontend5를 재실행했다. [화면·재현·검증 파일](design/TEMPORAL_COMPARISON_2026-11-02.md).

현재ACL 기반 합성 비교이며 과거 사용자 권한 이력·실제 설비 영향·외부 벤치마크·G0/G1 연구 수용은 아니다. Windows WPF/설치기는 미검증이다. 임시8765/18213 서버는 종료했다. GitHub create_branch403은 미해결로 이번 원격 쓰기/다른 인증/재시도/CI/배포는 전혀 시도하지 않았다. 이전 브랜치5bd503f와 복구 패키지는 보존하고 새 기능 커밋·별도 패치/번들/ZIP을 준비한다.

## 2026-11-06 phase2 temporal review integration
Preserved sibling temporal comparison and phase1 review_context/readiness through normal merge. Added exact saved-clock comparison and fresh-current-analysis handoffs. [Audit/tests/gaps](../replica/depth-review.md). Frontend6 and noEmit passed; host full-suite193 passed. No production or research gate advancement.

Phase2 host verification completed:193pytest PASS, smoke PASS, synthetic8/8, frontend6 and noEmit PASS. Broader gates unchanged; see replica/depth-review.md.

Phase2 Chromium156 verification completed: native keyboard flow,1440/390px document overflow0, no page exceptions. Synthetic API interception; backend tests separate. Evidence and remaining professional accessibility/production gaps: replica/depth-review.md.

## 2026-11-09 · 영수증 누락 재실행 차단 (독립 증분)

공식 원격 기준 `1427ff11f01edd486e7e39d62e5a088530015882`에서 별도
`improve/execution-recovery-20261109`를 만들었다. 접근 제한 보존본 `b4c3d65`나
Space 자료를 읽거나 복원·대체하지 않았다. 기존 사용자 작업·기준 이력·UI를 보존했다.

UNKNOWN/SUCCEEDED가 영수증을 잃은 상태에서 execute가 새 모의 작업을 만드는 경로와,
reconcile 응답은 UNKNOWN인데 저장 상태는 SUCCEEDED인 불일치를 수정했다.
영수증이 없는 APPROVED만 최초 실행하며 불명 상태에서는 새 작업을 만들지 않는다.
SUCCEEDED→UNKNOWN 전환과 감사는 같은 트랜잭션이고 반복 UNKNOWN은 새 감사를 쓰지 않는다.
현재 세션·객체 범위·원 승인자·기존 영수증의 ACL 회수 후 복구 계약은 유지한다.

실행: Python 3.12.14의 별도 venv에 기존 runtime pins와 dev 도구를 설치했다.
수정 전 `pytest -q` 193 PASS와 `scripts/smoke_demo.py`, `scripts/eval_smoke.py`가 통과했다.
새 8개는 4 FAIL/4 PASS RED 후 8 PASS였다. 전체 201 PASS, mock E2E PASS,
합성8/8, Ruff PASS, 필수24파일 누락0이다. 기존 Starlette/httpx 경고1은 유지한다.
원래 승인자 거부·INSERT 전/commit 전 전체 rollback·혼합 동시 재시도·원 영수증 복구를
임시 DB에서 검사했고, 검토 후 감사 개수 단언도 추가했다.

실외부 서비스·별도 process crash·outbox·stale 예약·수동 해제 API·Windows·Docker·
브라우저·운영 수용은 이번에 검증하지 않았다. 불명 상태에 대한 timeout/자동 재실행은 없다.
[정확한 처리 경계](safety/EXECUTION_RECOVERY_2026-11-09.md)와 새 검증 JSON을 따른다.
G2 방어 개선으로 G0/G1 연구 수용이나 G5 전체 완료를 선언하지 않는다.


## 2026-11-16 Windows backup publication

See [verified scope and remaining regression blocker](safety/WINDOWS_BACKUP_PUBLICATION_20261116.md).
Atomic no-overwrite publication now uses Windows rename rather than hardlink;
focused backup/recovery 17 PASS, synthetic E2E PASS, full 201 PASS / 1 desktop-runner failure.

Follow-up: correct editable installation restored isolated desktop execution22/22;
complete normal-runner regression202/202 passed in172.29s with one deprecation warning.
Earlier Windows10014 initialization errors remain documented separately.

## 2026-11-16: Recovery receipt integrity
- Original requirement: approval target/evidence binding, duplicate execution prevention, unknown-state reconciliation.
- Reproduced defect: execute/reconcile accepted a receipt whose action differed from the approved proposal; reconcile accepted a changed idempotency key (3 failing regressions before the fix).
- Fix: require matching proposal ID, derived operation key, approved action and nonblank receipt ID. Inconsistent evidence leaves UNKNOWN_RECONCILE without issuing another mock write or modifying the receipt. APPROVED reconciliation remains rejected.
- Tests use owned temporary SQLite databases. User database and main are untouched. No external service integration, production crash recovery, or cryptographic receipt authenticity claim. An attacker controlling both proposal and receipt remains outside this check.
- Validation: focused and full suite results recorded in docs/safety/RECEIPT_INTEGRITY_20261116.md.

## 2026-11-16 · OP1/OP2/OP7 초안·인계 후속

- 감자 PC의 원본 장부와 바탕화면 패키지·기존 Git 개선본·원격을 대조했다. 원격의 기존 개선 브랜치와 로컬 기준은 `dd4bc206`이었다. 원본과 기존 작업공간의 미추적 파일, main, 설치기·패키징을 작업 범위에서 제외했다.
- [ADR-005](decisions/ADR-005-DRAFT-HANDOVER.md): 초안 요청키/입력 해시와 실행 키를 분리하고, 기존 콘솔을 서버 미완료 요청에 연결했다. 활성 승인자 인계·버전 경쟁·재승인·취소·원 영수증만 복구를 구현했다. 감사 실패는 상태 변경과 함께 롤백한다. 오래된 복원본은 계정과 실행 가능 상태를 격리한다.
- 실패 먼저 확인: API 수용 8건 실패, 승인 직전 계정 회수에도 승인 200, 복원 격리 9건 실패. 독립 검토로 브라우저 저장소의 다중 창 경쟁과, 정리한 미사용 키가 다시 실행 가능한 초안을 생성하던 경계를 발견했다. 저장 요청을 서버 직렬화로 옮기고 후자를 실패 테스트(201→409)로 막았다.
- 집중 검증: 별도 API 수용 17건, 복원 18건, 권한 재검증·서로 다른 로컬 포트·실제 데스크톱 API 재시작을 검증했다. 일부 별도 재실행에서는 Windows의 간헐적 WinError 10014가 재현되어 실행 로그를 보존했다. 기존 기준 자체도 최신 재실행 219 통과/1 오류였다. Chrome에서 기존 화면의 요청 유실·새 프로세스/포트에서 재시도·인계/취소·재조정을 확인했다. 이 브라우저 증거를 새 설치 패키지 검증으로 간주하지 않는다.
- [원본 기준 대응표](safety/DRAFT_HANDOVER_ACCEPTANCE_20261116.md). G0/G1 수용, 실제 외부 업무, 운영 계정, 새로운 디자인, 설치기 배포는 범위 밖이다. R2는 기존 승인·복구 경계로 제한했고 R1/R3/R4/R5에 대한 새 연구 성능 추론은 하지 않았다.

## 2026-11-20 격리 Windows 검증
- c92b0cd를 보존했다. dd4bc20은 조상 커밋이다. 기존 초안 재시도, 실제 프로세스 재시작, 권한 있는 승인자 인계, 영수증 복구를 다시 검증했다.
- 새 승인 시 기존 audit_details에 정확한 인용 ID·버전·체크섬을 승인 트랜잭션 안에서 저장한다. 감사 화면에서 이후 개정 뒤에도 승인 당시 원문을 연다. 현재 tenant/team/role ACL과 원문 체크섬을 확인하고, 회수된 자료의 내용·참조 메타데이터를 노출하지 않는다. 과거 참조가 없는 승인은 조회 불가로 표시하며 이력을 만들지 않는다. DB 스키마 변경은 없다.
- 독립 회귀는 approved_documents 누락으로 실패한 뒤 수정 후 통과했다. 인계·원문 집중 검사 19개 통과, TypeScript·빌드 통과. 실제 Chromium에서 원문 열기·권한 회수 후 숨김·모바일 가로 넘침 없음 확인(합성 API 응답을 가로채는 UI 검사, 백엔드는 별도 검사).
- 최종 전체 검사 250 통과·1 실패: 자식 Desktop 프로세스 초기화 WinError 10014. 해당 실제 재시작 검사는 1회 복구 재실행에서 통과했다. 수정 전 래퍼 전체 검사는 250 통과. 소켓 초기화만 재시도하는 기존 래퍼를 사용했으며 호스트 오류를 해결했다고 주장하지 않는다. 프런트 helper 8개·스모크·합성 평가 통과.
- 격리 작업공간 outputs/opspilot에 모든 실행 로그를 보관했다. 프로덕션·설치기·원격 CI·연구 수용은 미검증이다.

## 2026-11-20 승인함 응답 오류 복구

- HTTP 200으로 HTML을 받은 승인함에서 감사 목록 렌더링이 중단되는 현상을 Chromium에서 재현했다. JSON 해석 실패와 잘못된 작업 목록·감사 기록을 조회 오류로 표시하고, 상세 응답의 요청 ID를 확인한 후 화면에 반영한다.
- `node node_modules/typescript/bin/tsc --noEmit`, `node node_modules/vite/bin/vite.js build --configLoader runner`, `node --experimental-strip-types --test src/helpers.test.ts` 통과. 격리 합성 API와 Chrome에서 HTML 및 `items: null` 응답을 주입해 오류 안내와 재조회 복구를 확인했다. 수정 후 브라우저 예외 0회. 실행 로그는 격리 작업공간 `outputs/opspilot/response-integrity-*.log`에 있다.
- Python 전체 249개 통과, 2개 실패. 실패는 모두 자식 프로세스의 Windows WinError 10014였다. 별도 재실행에서 상태 확인·정상 종료는 통과했고 데스크톱 재시작은 같은 오류로 막혔다. `-I`로 실행된 자식이 기존 가상환경의 등록 소스를 사용한 점을 로그에 남겼다. 수정본 API·Chrome 통합 검증은 별도로 통과했다.

## 2026-11-20 · OP2 승인함의 권한별 행동

기존 승인·인수·대조 명령에 읽기 전용 안내를 연결했다. 증거를 열람할 수 없는 요청은 상세·목록·감사 JSON에서 민감한 정보를 제거한다. 동일 버전 동시 인수와 세션 회수, 키보드로 영수증 대조, 역순 상세·로그아웃을 합성 자료로 검사했다. 변경 전 상태, 실제 실패·통과 로그와 검증 한계는 격리 작업공간의 `outputs/opspilot/implementation-result.md`에 있다.

- 추가 Chrome 회귀에서 ACL 회수 전의 감사·목록 응답과 회수 후 상세 응답의 도착 순서를 교차했다. 상세에서 회수를 확인한 즉시 해당 목록을 제한하고, 뒤늦게 전달된 예전 원문을 제외하며 권한 복구 후 새 조회로 표시하는 것을 확인했다.

## 2026-11-20 · Windows 설치본 첫 실행과 승인 복구

- WPF가 자식 런타임에 쓰는 첫 JSON 줄을 BOM 없는 UTF-8로 인코딩한다. 원래 설정에서 첫 바이트 검사가 실패했고 수정 뒤 통과했다. `scripts/build_desktop.py`는 Windows 패키지 생성 전에 같은 자식 프로세스 검사를 실행한다.
- 시작 오류 화면에 막힌 이유와 다음 행동을 각각 표시한다. 감자 PC에서 구성 파일 누락과 한 차례 발생한 Windows 소켓 오류 10014의 실제 안내를 확인했다. 소켓 오류가 발생한 실행은 앱의 다시 시도로 로그인 화면까지 진행했다.
- 잠금 파일의 Python·웹 의존성과 고정 .NET 런타임으로 설치 프로그램과 ZIP을 빌드했다. `SetupEngine.Install`이 격리 경로에 1,593개 파일의 해시를 검증하고 설치했다. `OpsPilot.Setup.Checks` 11개, 로컬 소스를 설치한 Python 데스크톱 검사 26개와 `pnpm test` 9개를 통과했다.
- 설치한 WPF에서 서버에 저장된 뒤 초안 생성 HTTP 201 응답을 화면에서 받지 못하도록 시험했다. 앱을 종료하고 다시 실행해 동일 초안을 복구했고, 최초 승인·계정 회수 후 권한 있는 담당자 인계·새 승인·영수증 복구를 확인했다. 재시작 뒤 같은 요청과 감사 이력, mock 작업 1건을 확인했다. 저장 위치와 로그는 격리 작업공간의 `outputs/release-followthrough/opspilot-result.md`에 기록했다.
- 사용자 기본 설치 폴더·레지스트리·시작 메뉴를 쓰는 설치기 마법사는 실행 범위에서 제외했다. Windows 소켓 오류의 환경 원인과 일반 배포 수용은 남아 있다.
- 고정 Python 런타임 전체 검사 253개 통과, 9개 실패, 3개 건너뜀. 8개 실패는 Windows 소켓 오류 10014였고, 새 가상환경에 소스를 등록하기 전에 시작한 격리 자식 프로세스 검사는 첫 응답을 받지 못했다. 소스 등록 후 Python 데스크톱 대상 검사 26개와 두 스모크는 통과했다. 별도 반복에서 일부 자식 프로세스 준비 시간 초과가 남았다.

## 2026-11-21 · 승인함 작업 화면과 Windows 아이콘

- 승인 대기를 목록 위에 배치하고 승인 대기만 보는 필터를 추가했다. 선택한 요청의 근거 ID·출처·버전, 승인·인계·상태 조회와 처리 안내를 상세 화면 안에 배치했다. 현재 필터에서 처리된 요청을 다시 찾을 수 있도록 조회를 이어가며, 상세 조회 실패 시 이전 근거와 행동을 숨기고 다시 조회할 수 있게 했다.
- 목록에서 방향키로 요청 이동, Enter로 선택, 처리 후 상세의 상태 안내로 포커스 이동을 확인했다. API 권한 검사, 현재 ACL 필터, 승인 시점 근거 이력, mock 영수증 조회 방식은 기존 경로를 사용한다.
- `pnpm build`와 웹 단위 검사 9개, `OPSPILOT_GUIDANCE_BROWSER=1 python -m pytest -q tests/test_guidance_browser.py` 4개 통과. 감자에서 기존 WPF 설치 구성에 최종 웹 자산을 연결해 초안 유실 복구·독립 승인·인계·재승인·영수증과 재시작을 확인했다. 125%의 1186×783 화면에서 근거와 승인 버튼이 모두 보였으며, 실제 창을 줄인 946×603 화면은 목록과 상세가 한 열로 배열됐다.
- 제품의 원본 다중 해상도 아이콘을 데스크톱과 설치기의 실행 파일, 실행창, 시작 메뉴 바로가기에 연결했다. 실제 실행 결과와 저장 위치는 격리 작업공간의 `outputs/desktop-workflows/opspilot-result.md`에 기록한다.
- 최종 앱·설치기의 9개 PE 아이콘 프레임을 원본과 바이트 단위로 대조했다. 실제 앱, 설치창, 작업표시줄에서 같은 제품 아이콘을 확인했고 최종 ZIP 1,593개 파일과 설치기에 내장된 ZIP 해시를 일치시켰다. 설치창은 기본 위치에 등록하는 버튼을 누르기 전까지 확인했다.
- 웹 메뉴가 위로 이동하는 폭에서 승인함이 다시 두 열이 되는 문제를 바로잡았다. 최종 WPF에서 실제 125%에 더해 WebView2 760×590·150% 모의 배율의 한 열과 가로 넘침 없음을 확인했다.

## 2026-11-21 · 같은 요청의 근거 비교와 검토 복귀

- 승인함에서 조치 제목·자산·짧은 요청 ID를 같은 행에서 읽는다. 현재 선택한 행과 다음 조치를 구분하고, 초안 비교에서 키보드로 같은 요청에 돌아와 상태와 근거를 다시 조회한다.
- 웹 타입 검사·빌드·단위 검사 9개와 Chrome 승인함 회귀 4개를 확인했다. Windows 소켓 오류 10014로 한 차례 시작하지 못한 ACL 회귀는 별도 재실행에서 통과했다. 변경 전 전체 Python 검사는 248개 통과, 9개 실패, 5개 오류, 4개 건너뜀으로 기록했다. 모의 흐름과 합성 평가 스모크 8건은 통과했다.
- 실제 WPF 125%에서 격리된 합성 요청 두 건을 구별하고 같은 요청으로 복귀했다. 상태 조회 오류 후 근거와 버튼을 숨겼고, 정상 조회로 복구했다. 담당 인계·재승인·응답 유실·영수증 조회를 거쳐 재시작 후 같은 영수증과 모의 작업 한 건을 확인했다. 실제 946×674 창에서 승인함이 한 열로 정리됐다.

## 2026-11-21 · Windows 작업 제목 표시줄

- 기본 Windows 제목 표시줄의 제목을 로그인, 근거 조사, 타임라인, 승인함, 초안 근거 비교에 맞춘다. 소유한 작업대 루트의 고정 화면 제목만 OS에 표시한다.
- Windows 11에서는 창 활성 상태에 따라 제목 표시줄 색을 구분하고 고대비 모드에서는 시스템 색을 사용한다. 실제 WPF 125%에서 합성 승인과 인계·복구·재시작을 다시 확인했고, Chrome 승인함 회귀 4개와 데스크톱 정책 검사를 실행했다.

## 2026-11-21 — 승인함 병렬 검토 작업대 (격리 후보)
- `656d46c`에서 별도 로컬 clone으로 시작. 큐, 고정 근거·유효/관측 시점, 현재 관측 비교, 권한·행동·영수증 레일을 실제 React/API에 연결했다. WPF 캡션/아이콘, Python 정책·ACL·SQLite는 변경하지 않았다.
- 현재 관측 비교는 기존 읽기 전용 API를 호출한다. 선택·세션·상세 세대가 바뀌면 결과를 폐기하며 오류 시 상세를 다시 조회한다. 비교는 승인 권한을 부여하지 않는다. 원문 전체 비교는 기존 타임라인/승인 당시 문서 경로를 유지한다.
- 웹 TypeScript/production build, helper 9, Chrome+실제 ASGI 승인함 4, 별도 inline 성공/조회 실패/ACL·버전 갱신/390–1600px 넘침 검사가 통과했다. 전체 Python 기본 실행은 Windows 소켓 관련 254통과/4실패/4오류/4skip. 기존 프로세스 한정 socketpair 보정 재검사는 261통과/1오류/4skip이고 1오류는 소스 패키지 fixture가 생성된 Setup bin을 복사하다 WinError112 디스크 부족으로 실패했다. 정책 실패로 바꾸거나 숨기지 않았다. 두 스모크 통과.
- 정확한 최종 ZIP과 setup 내 ZIP 해시는 일치한다. SetupEngine 격리 설치는 디스크 부족으로 미완료. 실제 WPF 최초 전/후·동일 요청 복귀·오류 숨김은 확인, 후속 기동/CDP 실패는 보존했다. 최종 native 결과와 경로는 workspace `outputs/desktop-redesign/opspilot/actual/README.ko.md`에 기록한다.
- 로컬 G2/G6 개선이며 G0/G1 연구 수용, 공개 배포, 실업무 쓰기, 기업 인증·부하·독립 보안 검증을 완료하지 않는다.

최종 추가: 정확한 최종 portable을 사용한 실제 WPF 합성 승인/인계/영수증/재시작 경로 통과. viewport1186×783 및946×674, DPR1.25, CSS 콘텐츠150% 검사. OS 주입 키 실패는 별도 기록하고 WebView 키보드 검증으로 구분. 디스크 실패한 소스 fixture는 commit 소스 전용 archive에서 동일1개 재검사 통과. 최종 설치기 embeddedZIP 일치, 설치 완료는 디스크 오류로 미수용. workspace actual/README.ko.md와 native-final-workflow.log 참조.

## 2026-11-23 — OpsPilot-X AI 우선 포트폴리오

- 원본 로컬 `2d42e63`을 별도 clone에 보존한 상태로 시작했다. 기본 브랜치 원격 HEAD는 `656d46c`였다.
- Hybrid RAG와 실제 로컬 Qwen을 인증된 읽기 전용 조사 API에 연결했다. A-103의 당시/현재 조치와 정확한 인용을 확인했다. 권한 밖과 충돌 입력에서는 모델 호출과 작업 생성 모두 0건이었다.
- 개발 24건과 홀드아웃 16건을 같은 생성 모델로 비교했다. 권한 위반 응답 6/8→0/8, 유효·관측·대체 버전 오류 8/14→0/14, 충돌 차단 0/6→6/6, 올바른 근거 초안 15/23→19/23이었다. 적격 사례 4건은 검토 필요로 보류했다. [평가 명령과 분모](../evaluation/pilot40.ko.md).
- 승인 PDF, 감사 이벤트, 영수증을 동일 SQLite 트랜잭션에 저장한다. 중복 호출·응답 유실·재시작·손상 파일·권한 밖 조회 검사를 통과했다. 실제 승인본은 Poppler 및 PyMuPDF에서 열렸다. 90초 발표용 순서와 자동 실행 데이터는 workspace `outputs/opspilot-ai-first/demo90`에 있다.
- Flutter Windows x64 빌드와 포터블 ZIP의 CRC 검사를 통과했다. 같은 번들의 Win32 창에서 작성자 AI 조회·요청 등록, 검토자 독립 승인, 유실 시연, 앱 종료·재실행, 같은 영수증 확인과 PDF 저장을 실행했다. 실제 Windows 125%에서 외곽 920×640 화면을 확인했다. 별도 Dart 계약도 실제 패키지 백엔드와 모델에서 통과했다.
- `pytest -q` 기준선 236 통과·13 실패·13 오류·4 건너뜀을 기록했다. 새 대상 검사 26건은 최초 실행 25건과 WinError 10014 재실행 1건으로 확인했다. 기존 실행 복구 스모크와 평가 스모크 8건은 통과했다. 전체 회귀와 실행 중 환경 오류는 workspace 검증 보고서에 따로 남긴다.
- 최종 전체 회귀 재실행은 264 통과·20 실패·4 오류·4 건너뜀이다. 실패·오류 24건 모두 Windows 소켓 오류 10014를 기록했다. GUI에서는 첫 재기동의 로컬 서비스 시작 오류를 화면에서 재시작해 같은 영수증의 PDF를 수령했다. 구현은 로컬 `bee6b7d`에 기록했다.

## 2026-11-23 — 새 합성 자료로 업무 흐름과 가용성 재검증

- 배포본과 구현 리비전 `312c606`을 기준으로 별도의 합성 프로필을 사용했다. 재현 명령, 자료와 결과는 workspace `outputs/opspilot-synthetic-trial/README.ko.md`에 남겼다.
- 가상 조직 2개와 계정 6개·규정 6건으로 실제 Windows 백엔드의 동시 등록·승인·PDF 실행, 조직 경계, 문서 개정 후 복구, 근거·계정 권한 회수를 두 차례 검사했다. 각 세트 6개 그룹을 통과했다.
- 앱 백엔드 40회 기동에서 첫 헬스는 35/40회, WinError 10014 뒤 한 번 재시도해 40/40회 헬스를 확인했다. 독립 Python 소켓은 56/60회 통과했다. 기존 로그인 세션 유지 시험과 같은 계정 반복 재로그인은 별도 집계했다.
- 별도의 합성 자료 88건·질문 18개에서 정책과 권한·시점 검사는 18/18 통과했다. 초안 적격 13건 중 6건이 원문 인용을 반환했고 7건을 보류했다. 긴 한글 규정에서 Flutter 보류를 재현한 뒤 규칙 확인, 작성자 등록, 별도 검토자 원문 열람·승인, 영수증과 같은 해시의 PDF 저장까지 확인했다.
- 전체 `pytest -q --tb=line`은 258 통과·20 실패·10 오류·4 건너뜀이었다. 실패와 오류 30건은 WinError 10014였다. 승인 복구 스모크와 기존 평가 스모크 8건은 통과했다. 이번 판정의 범위는 감자 PC의 합성 자료와 로컬 인증 세션이다.

## 2026-11-23 — 관리형 Windows 배포 후보 RC2

- Windows 전용 백엔드는 준비 전 WinError 10014에서 전용 리스너와 이벤트 루프를 다시 열어 최대 3회 기동한다. 실제 Back-end 반복 기동 20회와 정상 종료·같은 영수증과 PDF 복구가 통과했다. 최종 RC2 추출본에서도 실제 10014가 한 번 발생했고 같은 프로세스에서 재시도해 준비 완료됐다.
- 로그인 성공 트랜잭션이 해당 시도의 실패 한도 예약만 환불한다. 같은 계정 정상 로그인 20회, 계정·IP 실패 한도와 동시 실패 제한, 계정 회수를 검사했다.
- 전체 EIE 판정과 ACL·두 시점 선필터를 유지했다. 검색은 현재 유효한 승인 근거의 구절을 원문에서 선택하고 검증한다. 이전과 같은 조치 인용 사례 6/13에서 13/13, 18건의 정책과 범위 전수 일치, 조사 쓰기 0건을 재현했다. 65개 자료의 별도 사례에서도 승인 SOP 인용을 받았다.
- 독립 운영 프로필·원문 반입·역할 계정과 백업·복원 CLI를 추가했다. 작성자가 정확한 근거 원문을 읽고 검토 항목을 선택할 수 있다. 새 작업공간의 원문·영수증·PDF 보존, 기존 계정·세션 격리와 덮어쓰기 차단을 실제 추출본에서 검증했다.
- 최종 ZIP을 푼 뒤 해시 1,244건 일치. 실제 OS 125%·920×640에서 키보드로 독립 승인하고 PDF를 저장해 영수증 해시에 대조했다. Windows x64 빌드, 대상 테스트 37건, 승인·복구 스모크와 합성 평가 스모크 8건은 통과했다.
- 전체 Windows 회귀는 296건 통과·9건 실패·3건 오류·4건 건너뜀이었다. 실패와 오류 12건은 Windows 소켓 오류 10014였고, 실패 목록 재실행에서 11건, 이어 단독 시험에서 1건이 통과했다. 운영 수용은 한 PC의 합성 로컬 작업공간과 흐름으로 제한한다. 자료, 실행 결과, ZIP 및 관리 안내는 workspace `outputs/opspilot-release-hardening/README.ko.md`에 기록했다.

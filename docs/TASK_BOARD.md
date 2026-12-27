# 작업 명세 · 구현 순서 및 완료 기준

2026-12-27 [인계 후 검토와 원복 증빙](design/COPILOT_REVIEW_CONTINUITY.md)

- [x] v1·v2 승인 화면의 요약·문서·위험도 카드, 인용 누락 표시, 감사 로그와 하단 승인·반려 검증
- [ ] [첫 판단 과업](design/COPILOT_DECISION_EVIDENCE.md#첫-판단에-필요한-정보)으로 실제 검토자의 소요 시간과 오답을 함께 측정한다.
- [x] 검색·상태·내 담당 필터, 인계 사유와 회수된 승인 확인, 보류·반려 재검토, 배정된 요청의 재계산 권한 검사
- [x] 영향 경로와 무변경 보류, 고위험 원복 조건의 최종 확인, 기한과 완료 시각 구분
- [x] 충돌 관측의 인용과 원문 권한 재검사, PDF와 영수증의 결합 검사, 이전 합성 작업공간 3개와 워커 재시작 검증
- [x] [Stageshow와 실제 화면](PORTFOLIO_DEMO.md), v1 시점 비교, v2 검토·인계·시점 비교의 Chrome 재현 경로 갱신
- [x] [관측 시점별 제출 진단](design/OBSERVATION_DIAGNOSTICS.md)과 기존 채점 결과 대조
- [ ] 기존 Python 의존성 보안 패치와 컨테이너 상태 검사 경고를 [배포 전 검증](WORK_LOG.md#배포-후보-점검)한다. 구버전 DB에 새 워커를 먼저 연결하지 않도록 실행 전 검사 방안을 검토한다.
- [ ] 목록 조회에서 시점과 권한이 같은 행의 중복 검사 비용을 줄일지 검토한다. 이전 페이지의 권한 회수와 계정 세대 변경을 계속 탐지해야 한다.
- [ ] [모바일 전송량](design/COPILOT_DECISION_EVIDENCE.md#전송량을-줄이기-위한-후속-설계)을 줄일 때 정적 파일 압축과 글꼴 변경의 효과를 따로 측정한다. 세션과 기능 확인 이후에만 요청 상세를 연다.
- [ ] G0/G1의 실제 자료 사용 범위, 독립 검토, 훈련·검색 분리와 봉인 평가를 확인한다.

2026-12-14 [코파일럿 시연과 화면 문구](PORTFOLIO_DEMO.md)

- [x] Stageshow 시점 비교·승인·실행·원복 장면 구성, MP4와 GIF 생성, 데스크톱·모바일 정지 화면 검증
- [x] 화면의 관측 시점·승인 전 필수 확인·최대 적용 시간·집계 구간 문구와 실행 안내 동기화
- [x] 실제 로컬 콘솔 미리보기 7장 갱신, 조건부 승인과 원복 증빙 확인, v1 시연 보존

2026-12-13 [규정의 정정과 발효를 나눠 읽는 검토 화면](design/POLICY_TRACE.md)

- [x] 승인 SOP와 관측 자료의 권위 구분, 순환 참조 시 권고 잠금, 합성 대조 18건
- [x] 세 판정의 근거 원문 조회와 권한 회수, 정책 갱신 전후의 실행·영수증 검증
- [x] 로그인·근거 조사·코파일럿 개편, 키보드 검색·모바일 이동·조건별 원복 시간 표시
- [ ] 독립 사용자 과업 평가 및 실제 B2·B3·B4 비교

2026-12-07  [코파일럿의 승인 조건과 실행 증거](design/COPILOT_DECISION_EVIDENCE.md)

- [x] 동일 대상의 중첩 진입과 원복 충돌 차단, 규정 관측과 작업 오류율 분리
- [x] 차단 근거 우선 표시, 승인 검토와 현재 재평가 분리, 요청 검색과 키보드 복귀
- [x] 구간별 근거를 고정하고 실제 내려받은 JSON·PDF의 대조 경로 검증
- [ ] 공통 과업의 외부 제품 실측과 독립 사용자 평가, G0/G1 연구 수용 검증

2026-12-02 웹 승인함에 3단 검토 공간과 충돌 잠금 필터, 원문 줄 비교, 승인 후 PDF 영수증 발급을 연결했다. [검증 기록](WORK_LOG.md)

2026-11-24 승인 PDF에 글꼴을 포함해 한글 조치명과 출처 위치를 표시한다. 새 합성 PDF, 렌더링·텍스트 추출, 응답 유실 후 동일 영수증 검증을 기록했다. [검증 상태](GATE_STATUS.md)

2026-11-23 `main` 후보에서 Ruff 검사, Flutter 승인 원문·인계, 관리형 DB 초기화, 완료된 PDF·감사 자료 재열기, 임베딩 출처 계측 문제를 수정했다. Windows 배포 후보의 재시작 후 PDF 재저장과 합성 정책 40건을 검증했다.

2026-11-23 관리형 Windows 로컬 후보에서 새 작업공간 등록, 정상 로그인·Windows 부팅 재시도, 긴 한국어 원문 인용, 독립 승인 PDF, 백업·복원 및 이전 계정 격리를 확인했다. 조직 네트워크·공용 인증 및 운영 부하의 수용은 별도 단계다. [운영 안내](../desktop/portfolio/README.ko.md).

2026-11-23 포트폴리오 검증 순서. 로컬 Hybrid RAG와 Qwen → 합성 40건 비교 → 승인 PDF와 영수증 복구 → Flutter Windows 번들. 합성 자동 테스트와 90초 시연 데이터가 이번 산출물이다. 공식 연구와 조직 사용성 검증 상태는 아래 표를 참조한다. [ADR-006](decisions/ADR-006-LOCAL-HYBRID-DRAFTS.md) · [합성 평가](../evaluation/pilot40.ko.md).

개발 안내·패키지 검사(2026-11-07): [시작 안내](../START_HERE.md)와 단계별 문서 경로를 통합하고 필수 안내 누락 검사 3건을 추가했다. 전체 Linux 170 tests 통과이며 아래 연구·배포 수용 상태는 그대로 유지한다. [작업 기록](WORK_LOG.md).

**분류:** ✅ 코드/테스트 존재(스코프 제한), ◐ 부분, ⬜ 미구현. 각 칸은 실제 테스트 로그 후에만 변경.

2026-11-16 원본 장부 OP1·OP2·OP7은 아래 프로젝트 내부 OP01·OP02와 다른 ID다. [초안·인계 수용표](safety/DRAFT_HANDOVER_ACCEPTANCE_20261116.md)에 제품/API와 검증 경계를 기록한다.

| ID | Gate | 작업 | 의존성 | 현재 상태 | Done 정의 |
|---|---|---|---|---|---|
| CP1 | G2/G6 | 코파일럿 읽기 전용 영향도 | A03, A05 | ✅ 합성 로컬 검증 | 등록된 세 변경의 범위·전후 차이, 현재 ACL과 두 시점, 승인 전 대상 쓰기 0건, 웹 재조회. [검증 기록](WORK_LOG.md) |
| CP2 | G2/G6 | 코파일럿 위험 권고와 독립 승인 | CP1, A04 | ✅ 합성 로컬 검증 | 최대 3개 근거, 고위험 확인·권한·규정 차단과 버전 재검증, 화면과 직접 HTTP 회귀. [검증 기록](WORK_LOG.md) |
| CP3 | G2/G5 | 코파일럿 카나리 원복과 감사 영수증 | CP2 | ✅ 합성 로컬 검증 | 별도 시작, TTL/임계치 원복, 로컬 재시작과 JSON·PDF 재조회, 복원 미확정 상태 격리. [검증 기록](WORK_LOG.md) |
| OP4 | G2 | 연체·기한 미지정 승인함 | A04, UI02 | ✅ 합성 로컬 검증 | 기존 초안 요청과 DB를 보존하고 현재 권한에서 보이는 승인 대기만 집계한다. 기한 경계·ACL 회수·Chrome 키보드·인수 회귀 확인. |
| OP03 | G2/G5 | 영수증 누락 시 재실행 차단 | A02,A04 | ✅ 로컬 모의 방어 경계 | UNKNOWN/SUCCEEDED 영수증 누락·앱 재생성·혼합 동시 재시도에서 새 작업 0건, 원 영수증 복구·원 승인자·알려진 rollback 유지. 신규8/전체201. [한계](safety/EXECUTION_RECOVERY_2026-11-09.md); 수동 해제·실외부/outbox 미구현 |
| A05 | G2/G6 | 관측 시점별 판정 변화 비교 | A03,E01 | ✅ 합성 로컬 기능 | 같은 유효 시점·두 known cutoff의 상태/조치/허용 인용 차이, 같은 읽기DB snapshot·ACL·작업/감사 불변. 새21·Linux190·Chromium12검사. [수용](design/TEMPORAL_COMPARISON_2026-11-02.md) |
| UI02 | G2/G6 | 현재 근거 검토 상태와 승인함 동기화 | A04,UI01 | ✅ 합성 로컬 범위 | 근거 검토 불가 시 승인·최초 실행 잠금, 복구 유지, 실패 후 상세/목록 동기화. Linux169·frontend5·Chromium 검사. [근거](design/REVIEW_READINESS_2026-11-02.md) |
| A04 | G2/G5 | 현재 검토자 문서 ACL 재검증 | A03 | ✅ 격리 사본 | 인용·승인·최초 실행 결함3개 RED→GREEN. 삭제·시점 만료·독립 승인·영수증 복구 포함 새8개/전체167개 통과. [기록](safety/REVIEWER_EVIDENCE_ACL_2026-11-02.md) |
| R00 | G0 | 연구/코드/라이선스 비교표 재검증 | 없음 | ◐ | 8종 공식 commit·코드 LICENSE·범위 기록; 데이터/weights 권리·명령 실행/재현 미확인 |
| R01 | G0 | 독창성 가설/실패 조건 사전 등록 | R00 | ◐ | collision matrix와 R1~R5·단순화 조건 기록; 실제 B2/B3 대조로 novelty 검증은 미완료 |
| D01 | G1 | 데이터 사양+출처+split manifest | R01 | ◐ | 평가 실행에 원문 hash·group/ID split·근접중복·holdout guard 연결; 30개 합성 예시만 있고 독립 정답/실자료 미확보 |
| D02 | G1 | 보안·시간·정답 label guideline | D01 | ◐ | 8개 edge case·2인 검토/조정 기준 문서화; 실제 독립 검토자·검토 결과 미확보 |
| E01 | G2 | 실행 가능한 EIE 타입/temporal 룰 | D01 | ✅ | `pytest tests/test_eie.py` 통과. 단 baseline 스캐폴딩임 |
| A01 | G2 | 로컬 API+합성 데이터+브라우저 | E01 | ✅ | `/health`, `/analysis`, `/proposals`, 승인, mock 실행 E2E |
| A02 | G2 | 로컬 mock 승인·receipt·중복 방지 | A01 | ✅ | 20 동시 호출 1 unique receipt, 응답 유실 복구 유지; 정상·권한 거부 시 DB 연결 종료 검증 |
| A03 | G2 | API 실제 identity/Auth 추가 | A01 | ◐ Linux 검증 | 서버 계정·PBKDF2·opaque session/CSRF·expiry/logout·시도 제한, JSON actor 무효·scope 404, 비활성화·세션 회수/로그인 race·legacy migration. Linux 전체133개·설치 이미지 HTTP 통과. Windows 소켓·OIDC·암호 변경은 후속 |
| DB01 | G3 | Postgres bitemporal+immutable evidence ledger | D01,E01 | ⬜ | migration, RLS, 시점 경계/역행/수정/체크섬, UTC 테스트 |
| DB02 | G3 | SQL view/read tools + source capture | DB01 | ⬜ | 고정 SQL allowlist, per-tenant 접속, injection/timeout 검증 |
| RAG01 | G3 | BM25/lexical baseline B0 + retrieval API | D01 | ◐ | SQLite ACL/known 선필터 + 단순 lexical overlap API 구현. 합성 문서만 사용, B0 검색 품질/지연·외부 성능 미측정 |
| RAG02 | G3 | Dense/hybrid B1, temporal B2 | RAG01,DB01 | ⬜ | 같은 토큰/문서/top-k 예산, Recall/latency/cost 기록 |
| E02 | G3 | Claim/NLI 충분성 B3 | RAG02 | ⬜ | span 정답, SUPPORT/REFUTE/NEI, 비용·실패 유형 분석 |
| E03 | G3 | B4 EIE evidence/action policy | E02,DB01 | ⬜ | B3 vs B4 paired 결과, ablation, score calibration |
| EV01 | G4 | T1 공식 외부 벤치 재현 | RAG02 | ⬜ | 라이선스/commit/hardware/공식 500 평가와 metadata 별도 |
| EV02 | G4 | T2 dev/holdout + 독립 검토 | D02,E03 | ⬜ | 300 목표, source-group split, blind review, 누수 검사 |
| EV03 | G4 | bootstrap/risk-coverage/cost | EV02 | ◐ | G1 준비 도구로 집계·dev calibration·paired cluster CI만 구현; primary KPI/실제 비용·알고리즘 효과 미측정 |
| OP01 | G5 | Outbox/remote mock 분리 | DB01,A03 | ⬜ | 다른 프로세스 장애/재시작·응답유실/receipt reconciliation |
| OP02 | G5 | Fault injection, ACL, audit/secret masking | OP01 | ◐ | 로컬 auth·ACL·actor 위조·저장 action tamper·scope oracle 회귀. 외부 장애 matrix·감사 불변 저장·로그 마스킹 검증은 미완료 |
| UI01 | G6 | React/TS Investigation & Timeline & Approval | A03,E03 | ◐ 제품 경로 | 로그인·3화면·실제 승인/복구·충돌/과거 차단을10/23 컨테이너 Chrome에서 확인. 기존 helper4개/build·모바일 폭 검사. 연구 E03·정식 접근성·3분 영상 미완료 |
| DEP01 | G6 | 같은 origin UI/API 배포 패키지 | A03,UI01 | ◐ 로컬 수용 | Docker 엔진 복구·이미지 build/run Healthy·UI 자산200·비인증401·non-root/read-only/loopback 실제 검사, Linux133 tests·설치 이미지 mock HTTP 통과. GitHub CI·HTTPS/외부 배포 미검증 |
| DEP02 | G5 | 일관된 SQLite 백업·새 경로 복원 | A03 | ◐ 운영 수용 전 | 읽기 전용 backup API·integrity/table 확인·overwrite 거부·복원 세션 폐기 8 tests 통과. 암호화·보존·운영 장애/동시 쓰기 실험 미완료 |
| PERF01 | G6 | 단계별 부하·P95·토큰/비용 | OP02,EV03 | ⬜ | 1k→10k→50k docs 단계별 결과, 운영 안전성 근거 |
| EXT01 | G7 | 제삼자 독립 재실행 | EV03,OP02 | ⬜ | reviewer artifacts/실행환경/의견/수정 이력 |
| PORT01 | G8 | 기술 보고서, 3분 데모, 질의 대비 | EXT01 | ⬜ | 공개 코드, G0~G7 검증 + 한계 보고 + 직무 매핑 |

### 작업 단위 PR 템플릿
```
ID: RAG02
가설: 외부 데이터에서 Hybrid RAG가 B0를 개선할 수 있는가?
수정: ...
실패 테스트: ...
성공 테스트/실험 명령: ...
환경/버전/비용: ...
대조군 결과: 미측정 / 실측 링크
보안·라이선스 확인: ...
새로운 한계와 실패 사례: ...
ADR 및 WORK_LOG 업데이트: ...
```

### 다음 우선 작업 3건
1. `R00/D01` [자산별 권리·최소 slice 제안](research/DATA_ACQUISITION_PROPOSAL.md)의 정확한 원천/버전/사용 범위를 확인한다. 다운로드·유료 호출은 실행 전 사용자 승인 범위를 특정한다.
2. `D02` [30개 작성자 합성 예시](../evaluation/examples/contract_v1/README.md)에 대한 독립 검토자 2인·이견 조정·실제 봉인 holdout을 확보한다. [CLI](evaluation/EXPERIMENT_RUNBOOK.md) 통과만으로 G1 수용을 선언하지 않는다.
3. `DEP01/A03/OP02`: Docker build/run·10/22 Linux133개와10/23 Chrome 검증은 완료했다. 재부팅 완료 보고 후에도 Windows120 pass/2 failures/11 errors(10014), 커널 LastBoot10/21로 관측됐다. 재시작 범위와 OS 소켓 원인을 확인한 뒤 동일 probe→전체 pytest→smoke로 검증한다. 이어 HTTPS/proxy·감사 보존·계정 수명주기·복원 전환을 검증하고, GitHub CI는 실제 실행 증거를 별도로 확보한다. 사용자 자료 승인이 확보되면 `RAG01`의 실제 lexical B0부터 고정 예산에서 측정한다. 저장 prediction B0/B2는 입력 fixture이며 외부 공개는 별도 릴리스 검토 후다.

2026-10-19: Python API 유지·G6 React/TypeScript 방향은 [ADR-001](decisions/ADR-001-PLATFORM-AND-DESIGN.md)에 기록했다. 전체 32 tests, mock E2E 및 합성 스모크·Ruff·패키지 필수 파일 검사가 통과했다. G0/G1은 부분 상태를 유지한다.

2026-10-20: G1 데이터·저장 prediction 평가의 실행 경로와 CI의 Windows/Linux 계약 검사 단계를 추가했다. 실제 GitHub Actions·외부 데이터·B0~B4 실행 실험은 하지 않았다. G0/G1 연구 수용은 계속 미완료다.

2026-10-22: [ADR-003](decisions/ADR-003-SECURE-CONSOLE.md)에 따라 사용자가 요청한 인증 콘솔을 구현했다. 전체 114 tests·frontend 4 tests/build·mock E2E 통과. [검증 기록](../verification/console-final-2026-10-22.json), [QA](design/CONSOLE_QA.md), [배포 안내](DEPLOYMENT.md) 참조. Windows의 간헐적 socket 오류와 Docker daemon 시작 실패는 해결된 것으로 표시하지 않는다.

2026-10-22 계정 회수 직후: [ADR-004](decisions/ADR-004-ACCOUNT-RECOVERY.md) 계정 회수·복원을 구현했다. 계정11·backup8 tests 및 실제 HTTP mock E2E 통과. 당시 Windows 전체는127 pass/1 failure/5 errors(10014)였다. [당시 검증](../verification/recovery-final-2026-10-22.json). 이전114 green을 후속 코드의 결과로 재사용하지 않는다.

2026-10-22 런타임 복구: Docker 시작 오류를 WSL 배포판 정지·Desktop 재시작으로 복구했다. 실제 build/up·Healthy·non-root/read-only/loopback 확인, Linux **133 passed / 0 skipped**, 두 스모크·설치 이미지의 실제 HTTP mock E2E 통과. Windows 새 baseline은126 pass/7 errors로 별도 보존했다. [현재 상태](../verification/runtime-final-2026-10-22.json). 앱 정책/테스트를 약화하거나 소켓 오류를 숨기는 패치는 하지 않았다.

추가 남은 항목: Desktop이 다시 종료돼 앱 재실행으로 동일 컨테이너가 복구됐다. 장기 지속성/종료 원인·브라우저 연결 오류를 운영 수용 전에 확인한다. Windows socketpair는 복구 후 재검사도55/60 성공으로 오류가 남아 사용자 재부팅 뒤 확인해야 한다.

2026-10-23 후속: 브라우저 연결은 Chrome에서 복구해 같은 이미지의 임시 DB로 로그인·현재 분석·타임라인·작성자 승인 잠금·독립 승인·mock 유실/복구·엔지니어의 충돌/과거 차단을 확인했다. 임시 컨테이너를 제거하고 서비스8000 로그인 화면을 열었다. Windows 새 실패와 재부팅 시각 불일치는 [최신 기록](../verification/reboot-final-2026-10-23.json)에 보존했다. 앱·테스트·의존성 코드는 변경하지 않았으며 앞선 Linux/빌드 결과와 입력 hash가 동일하다. G0/G1·95점·공개 배포 수용은 보류다.

2026-11-06 후속: 저장된 승인 입력 맥락 표시 구현(API 투영, 기존 승인함, 권한 회수 회귀). 검증 기록은 replica/verification.md. 형제 시점 비교 브랜치 병합은 범위 밖이며 연구/운영 게이트 상태를 변경하지 않는다.

2026-11-06 phase2: temporal sibling and current review context combined; explicit draft-comparison/current-analysis handoffs added. See replica/depth-review.md. G0/G1/production gates remain open; host193 tests and both smokes passed.

Phase2 host verification completed:193pytest PASS, smoke PASS, synthetic8/8, frontend6 and noEmit PASS. Broader gates unchanged; see replica/depth-review.md.

Phase2 Chromium156 verification completed: native keyboard flow,1440/390px document overflow0, no page exceptions. Synthetic API interception; backend tests separate. Evidence and remaining professional accessibility/production gaps: replica/depth-review.md.

## 2026-11-16: Recovery receipt integrity
- Original requirement: approval target/evidence binding, duplicate execution prevention, unknown-state reconciliation.
- Reproduced defect: execute/reconcile accepted a receipt whose action differed from the approved proposal; reconcile accepted a changed idempotency key (3 failing regressions before the fix).
- Fix: require matching proposal ID, derived operation key, approved action and nonblank receipt ID. Inconsistent evidence leaves UNKNOWN_RECONCILE without issuing another mock write or modifying the receipt. APPROVED reconciliation remains rejected.
- Tests use owned temporary SQLite databases. User database and main are untouched. No external service integration, production crash recovery, or cryptographic receipt authenticity claim. An attacker controlling both proposal and receipt remains outside this check.
- Validation: focused and full suite results recorded in docs/safety/RECEIPT_INTEGRITY_20261116.md.

2026-11-20 격리 QA: 승인 당시 문서 열기와 현재 ACL 필터를 구현했다. 검증 결과와 Windows 자식 프로세스 초기화 한계는 WORK_LOG.md에 기록했다. 프로덕션·연구 게이트는 미완료다.

2026-11-20 후속 작업에서 승인함의 응답 오류 복구를 구현하고 Chrome으로 검증했다. WORK_LOG.md 참조.

- [x] OP2 승인함에서 차단 사유와 서버가 허용한 행동 표시. API 회귀, 브라우저 키보드 대조·지연 응답, 타입 검사와 빌드를 격리 작업 사본에서 확인했다.
- [x] 격리 Windows 설치본에서 시작 JSON BOM 회귀, 초안 응답 유실 복구, 승인·인계·영수증 조회, 재시작 후 상태 확인. Windows 소켓 오류의 환경 원인과 사용자 기본 경로 설치는 별도 검증 항목으로 남는다.
- [x] 승인 대기 목록에서 선별한 요청의 근거·버전, 승인과 인계 상태를 같은 화면에 표시하고 실제 WPF에서 작은 창·키보드·재시작을 확인했다.

- [x] 2026-11-21 격리 후보: 승인함 병렬 작업대 및 읽기 전용 현재 관측 비교. 선택·권한·오류 갱신 시 비교 폐기, 실제 API 브라우저 4개 검증. 설치/최종 Windows 검증의 개별 한계는 WORK_LOG.md와 workspace 산출물 참조. 운영/연구 게이트는 미완료.

# Gate 상태표 (2026-12-27 갱신)

**승인 화면 검증.** v1 승인함과 v2 코파일럿의 세 카드와 하단 조치, 인용이 비어 있는 합성 요청의 배지, v2 반려·승인·인계를 Chrome에서 확인했다. [첫 판단 10초](design/COPILOT_DECISION_EVIDENCE.md#첫-판단에-필요한-정보)는 사용성 목표이며 독립 사용자의 판단 시간과 오답은 미측정이다.

**2026-12-27 운영 코파일럿 검토와 원복.** 로컬 합성 환경에서 [검토 인계와 승인 조건](design/COPILOT_REVIEW_CONTINUITY.md), 충돌 인용의 권한 회수, 실제 시계로 1시간 중단한 워커의 복구와 구버전 DB 갱신을 확인했다. [시연과 실제 화면](PORTFOLIO_DEMO.md) · [검증 기록](WORK_LOG.md)

**G1은 부분 구현이다.** [관측 시점별 진단](design/OBSERVATION_DIAGNOSTICS.md)으로 합성 제출의 보류·권한·시점 오류를 구분한다. 비교 CLI의 저장 입력은 평가 경로 확인용이다. 실제 출처 확보, 독립 라벨 검토, 봉인 평가와 비교 실험은 남아 있다. G2 데모는 G0/G1 연구 수용이나 운영 환경 검증을 의미하지 않는다.

**배포 검토는 보류한다.** [로컬 패키지 점검](WORK_LOG.md#배포-후보-점검)에서 Python 453건이 통과했다. 선택형 Chrome 4건은 별도 환경에서 통과했다. 기존 Python 의존성의 보안 공지 1건과 Dockerfile 경고가 남아 있다. 이전 합성 DB는 [새 Phase 3 API를 먼저 실행](DEPLOYMENT.md#기존-합성-작업공간-갱신)해야 한다.

**2026-12-14 운영 코파일럿 시연.** [Stageshow 애니메이션과 실제 콘솔 화면](PORTFOLIO_DEMO.md)을 갱신했다. 규정 정정으로 보류를 권고한 사례와 별도 임시 권한 요청을 구분했다. 로컬 합성 Chrome 검증에서 고위험 승인 잠금, 별도 카나리 시작, 30초 만료 후 원복과 JSON·PDF 증빙을 확인했다. [제작 절차](../web/demo/REHEARSAL.md) · [검증 기록](WORK_LOG.md). G0/G1 연구 수용과 실운영 검증은 미완료다.

**2026-12-13 규정 대체 관계와 검토 화면.** 사고 메모의 승인 SOP 대체, 자기 참조와 순환이 권고에 미치는 영향을 합성 반례로 검사했다. 요청 당시·재관측·현재 적용의 판정과 원문을 구분하고 로그인·근거 조사·코파일럿의 데스크톱 및 모바일 구성을 개편했다. [판정 비교와 화면](design/POLICY_TRACE.md) · [검증 기록](WORK_LOG.md). G0/G1의 외부 자료와 독립 평가, 운영 수용은 미완료다.

**2026-12-07 승인 조건과 원복 판정 검증.** 로컬 합성 v2에서 동일 대상의 중첩 시작을 막고, EIE 판정과 작업 표본을 구분했다. Chrome에서 고위험 승인 전 잠금, 별도 시작, 30초 TTL, 원문 유지, 원복 영수증의 JSON 해시와 PDF 대조, 모바일 목록 복귀를 확인했다. [검토 과업](design/COPILOT_DECISION_EVIDENCE.md) · [검사 기록](WORK_LOG.md). 기존 G0/G1과 외부 실행 수용은 미완료다.

**2026-12-07 로컬 코파일럿 Phase 1.** 명시적으로 초기화한 합성 작업공간에서 세 가지 변경 유형의 읽기 전용 영향도, 원문·시점 비교, 기록 재조회 경로를 검증했다. 기존 v1과 독립된 API로 기본 실행에서는 노출되지 않는다. [검증 기록](WORK_LOG.md) · [구현 설계서](superpowers/plans/2026-12-07-opspilot-copilot-v2.md)

**2026-12-07 로컬 코파일럿 Phase 2.** 규정 판정, 위험 권고, 고위험 확인, 독립 승인·인계·회수를 합성 HTTP 및 Chrome으로 확인했다. 승인과 최초 적용은 분리했다. [검증 기록](WORK_LOG.md)

**2026-12-07 로컬 코파일럿 Phase 3.** 격리 워커의 모의 적용·TTL/임계치 원복과 JSON·PDF 영수증을 검증했다. Chrome에서 독립 승인, 별도 시작, 적용·원복, 영수증 조회를 재현했다. [검증 기록](WORK_LOG.md)

**2026-12-02 웹 승인함.** 3단 검토 공간에서 현재 규정의 충돌 잠금, 고정 시점 원문, 변경 줄, 독립 승인 PDF를 확인할 수 있다. 승인과 발급 과정에서 서버가 초안 해시와 검토 버전을 검증한다. G0/G1 연구 수용은 미완료다. [검증 기록](WORK_LOG.md)

**2026-11-24 승인 PDF.** 나눔고딕을 새 승인 보고서에 포함해 한글 조치명과 출처 위치를 표시합니다. 합성 승인 API에서 응답 유실과 앱 재시작 후 같은 영수증과 PDF를 확인했고, PDF 렌더링과 텍스트 추출을 별도로 검증했습니다. [새 합성 PDF](portfolio/approved-report-sample.pdf) · [검증 기록](WORK_LOG.md)

**Windows x64 포트폴리오 배포 후보.** 실제 앱에서 근거 31건 가운데 승인 인용을 직접 열고, 권한 있는 검토자가 사유를 남겨 인계받은 뒤 같은 영수증으로 PDF를 저장했습니다. 새 실행에서도 같은 영수증과 PDF가 유지됐습니다. 관리형 DB 초기화와 완료 감사 자료 재열기 회귀를 수정했습니다. [작업 로그](WORK_LOG.md) · [시연](PORTFOLIO_DEMO.md) · [합성 정책 40건 결과](../evaluation/pilot40-results.ko.md)

여러 사용자가 공유하는 조직 서버와 외부 연구 평가는 별도 검증 범위입니다.

**2026-11-23 Windows 관리형 로컬 배포 후보 RC2.** 준비 전 Windows 소켓 오류 재시도, 정상 로그인 예약 환불, 긴 한국어 승인 SOP의 원문 인용을 검증했다. 빈 폴더에 계정·근거를 반입하고 실제 Flutter에서 승인 PDF를 저장했으며 새 작업공간으로 복원했다. 같은 합성 사례의 인용 초안은 6/13에서 13/13이었다. 공용 서버·SSO·공식 연구 게이트는 현재 검증 범위 밖이다. [작업공간 운영 안내](../desktop/portfolio/README.ko.md) · [작업 로그](WORK_LOG.md).

**2026-11-23 AI 우선 포트폴리오.** 로컬 Qwen 생성 모델·임베딩과 Hybrid RAG를 연결했다. 개발 24건, 홀드아웃 16건에서 권한 위반 응답 0/8, 시점 오류 0/14, 충돌 차단 6/6을 기록했다. 적격 23건 중 19건이 검증된 초안을 받았다. 승인 PDF는 응답 유실 후 같은 바이트와 영수증을 복구했다. 이 결과는 기존 공식 연구 게이트의 판정과 별도로 기록한다. [합성 실험](../evaluation/pilot40.ko.md) · [작업 로그](WORK_LOG.md).

**2026-11-07 문서·패키지 검사:** 개발 안내와 단계별 문서 경로를 정리했다. Linux 전체 170 tests와 Ruff·두 스모크·평가 예제·필수파일 검사를 통과했다. 런타임 및 연구 Gate 상태는 변경하지 않는다. [작업 기록](WORK_LOG.md).

> 이 표에서 `작동`은 로컬 제한 범위에만 적용됩니다. 95점 달성 증거가 아닙니다.

**2026-11-20 연체 승인함:** 합성 로컬 콘솔에서 검토 요청 기한을 초안 복구와 연결했다. 연체·기한 미지정 목록은 현재 문서 ACL에서 볼 수 있는 대기 요청만 반환한다. 전체 Windows 검사 258개와 별도 Chrome 3개, 웹 단위 9개, 빌드·로컬 스모크가 통과했다. 기한 유무 두 경우의 실제 데스크톱 백엔드 자식 프로세스 재시작도 두 번째 실행에서 통과했다. 첫 실행의 소켓 오류 10014와 설치 앱·실제 교대 운영 검증은 별도로 남는다.

**2026-11-16 후속:** 초안 요청키 보존, 검토 담당 인계·재승인, 승인 취소와 오래된 복원 격리를 구현했다. [원본 장부 OP1·OP2·OP7 대응과 검증](safety/DRAFT_HANDOVER_ACCEPTANCE_20261116.md). 새 설치기와 외부 실행·연구 수용은 별도다.

**2026-11-09 독립 후속:** 영수증 없는 UNKNOWN/SUCCEEDED의 새 모의 작업 생성을
차단하고 저장 상태와 응답을 UNKNOWN으로 맞췄다. 기준 193개, 신규 8개, 전체 201개와
두 스모크·Ruff를 통과했다. [처리 전 장애·수동 해제·외부 시험의 경계](safety/EXECUTION_RECOVERY_2026-11-09.md)를
명시한다. 접근 제한 보존본의 복구·대체가 아니며 G0/G1 연구·G5 외부 신뢰성 게이트는 미완료다.

**2026-11-02 핵심 기능:** 고정 유효 시점에서 두 관측 시점의 판정·조치·인용을 비교하는 읽기 전용 API/UI를 추가했다. 동일 DB snapshot·각 시점 SQL ACL 선필터·작업/감사 불변을 새21개·전체Linux190개·Chromium 독립12개에서 검증했다. [기능·수용 기록](design/TEMPORAL_COMPARISON_2026-11-02.md). G0/G1 연구 수용·Windows WPF/설치기·원격CI는 이 결과로 완료하지 않는다. 기존 GitHub403은 재시도하지 않았다.

**2026-11-02 클라우드 후속:** 현재 권한·근거로 초안을 검토할 수 있는지를 API/승인함에 연결했다. 승인·최초 실행 잠금과 영수증 복구 유지, 실패 후 목록/상세 동기화를 Linux169개·frontend5개와 실제 Chromium에서 확인했다. [화면·검증](design/REVIEW_READINESS_2026-11-02.md). Windows WPF/설치기·G0/G1 연구 수용은 이번에 검증하지 않았다. 아래 과거 수치의 날짜를 유지한다.

**2026-11-02 격리 사본:** A04/OP02의 검토자 문서 ACL 결함을 재현·수정했다. 새8개/전체167개 Windows pytest, Ruff·mock E2E·합성8개·평가 계약 예제·필수파일 검사 통과. 과거10014는 일반 Windows 검사에서 재현되지 않았고 샌드박스 소켓 제한과 구별한다. WPF/설치기·출시·GitHub CI·연구 게이트는 미검증이다. [증거/한계](safety/REVIEWER_EVIDENCE_ACL_2026-11-02.md). 아래 표와 이전 기록은10월23일 이력이다.

| Gate | 상태 | 확인 가능한 결과 | 부족한 것 |
|---|---|---|---|
| G0 선행연구 | 부분 검토 | [8종 고정 commit·코드 LICENSE·재현 범위](research/prior_art_matrix.csv), [B2/B3/B4 가설 경계](research/NOVELTY_COLLISION_MATRIX.md) | 데이터/가중치 자산 이용 권리, 실제 baseline 재현, 독창성 가설의 실험 검증 |
| G1 평가 계약 | **실행 코드 보강 / 연구 수용 미완료** | 원문·라벨 SHA256, source/revision family·case ID split 검증, 근접중복·시점·ACL, dev/holdout 라벨 분리, [30개 작성자 합성 예시](../evaluation/examples/contract_v1/README.md), [평가 CLI](evaluation/EXPERIMENT_RUNBOOK.md) | 실자료, 독립 검토자와 검토된 30 사례, 실제 봉인 holdout, 실제 B0/B1/B2 실행 |
| G2 로컬 E2E | **Linux 전체 통과 / Windows 환경 오류 잔존** | 10/22 Linux133 tests·두 스모크, 서버 계정/session·CSRF·회수, DB principal, SQL ACL/관측 선필터, 설치 이미지 HTTP와10/23 Chrome의 mock 승인·유실·복구 | Windows120 pass/2 failures/11 errors 해소·재검증, OIDC/SSO·암호 변경, 실제 LLM, Postgres 전환 |
| G3 EIE 연구 | 미착수 | 결정적 임시 time/conflict filter 코어 | B2/B3/B4 공정 대조, NLI 결합, claim/evidence span alignment |
| G4 실험 | 연구 미착수 / 집계 도구 준비 | 저장 prediction용 risk/coverage·부분 AURC·source-cluster paired CI와 dev calibration 구현; 실제 모델 비교 없음 | T1/T2/T3 실자료, B0~B4 동일 조건 실행, ablation, 독립 검토, 실측 비용/지연 |
| G5 안정성 | 부분 구현 | 계정 hash/session/CSRF·시도 제한·회수 race 방어, scope 404·actor 위조 차단, 저장 action 변조 차단, mock 멱등성·응답 유실, 검증된 새 파일 백업/복원·세션 폐기 | OIDC, RLS, Postgres outbox, 별도 프로세스 crash/restart, 감사 불변 저장소·암호 변경/재활성화, 침투 테스트 |
| G6 제품화 | **로컬 컨테이너·Chrome 검증 / 외부 배포 미완료** | 로그인·조사·타임라인·승인함, [화면/QA](design/CONSOLE_QA.md), TypeScript/build·실제 non-root/read-only/loopback·Healthy·설치 이미지 HTTP/Chrome 검사 | GitHub CI 실실행, HTTPS/proxy, 접근성 정식 검사, 추적·운영 관측, 부하 테스트 |
| G7 외부 검증 | 미착수 | 없음 | 외부 재실행, 독립 평가, 실제 OSS 기여/대회 |
| G8 포트폴리오 | 부분 구성 | 실행 README·배포 안내·ADR·실패 사례·브라우저 캡처·자동 검증 기록 | 실제 외부 실험, 독립 검토, 기술 보고서·3분 영상·최종 제출본 |

- 성과는 실제 테스트 로그·공개 산출물로 검증한다.
- 편의상 순서가 앞서 구현된 축소 데모가 있다고 해서 선행 게이트가 통과된 것으로 표시하지 않는다.
- 사용자 승인 없는 유료 서비스·데이터 수집·실서비스 연결은 금지한다.
- 이번 검증은 Windows 11 / Python 3.12.14 로컬 환경이다. G2 작동과 합성 8개 일치 검사는 G0/G1 통과나 연구 성능이 아니다. [검증 기록](../verification/windows-2026-10-19.json), [플랫폼 결정](decisions/ADR-001-PLATFORM-AND-DESIGN.md) 참조.
- 2026-10-20 추가: [ADR-002](decisions/ADR-002-EVALUATION-CONTRACT.md)에 따라 G1 검사·평가를 연결했다. [계약 CLI 기록](../verification/g1-contract-final-2026-10-20.json)은 모든 보류/정답 복사 입력의 배선 검증이며 성능표로 사용할 수 없다. `.git` 부재로 code commit은 미확보이고 CI 설정 추가를 실제 GitHub 실행으로 간주하지 않는다.
- 계정 회수 직후 Windows 실행은133개 중127 passed/1 failed/5 errors였고, 후속 Windows baseline은126 passed/7 errors였다. 모두10014가 포함된 루프 생성 오류다. [이전 Windows 기록](../verification/recovery-final-2026-10-22.json)과 아래의 새 Linux 결과를 구별한다. focused 계정11개·backup8개와 실제 HTTP mock E2E는 통과했다. Windows in-process smoke는 실패했으며 Windows 오류 해결로 표시하지 않는다.
- 프런트 helper 4개·typecheck/build는 직전 UI 단위에서 통과했고 이후 UI 변경은 없다. 합성 8개·Ruff·pip/package 검사(24개 파일)와 Compose 구문 검사는 통과했다. 검사 수를 연구 성능·외부 검증·게이트 점수로 환산하지 않는다.
- 사용자의 배포 지향 UI 요구를 [ADR-003](decisions/ADR-003-SECURE-CONSOLE.md)에 반영했다. 이 순서 확장은 G0/G1 수용을 대체하지 않는다. 최초 daemon 실패 뒤 실제 이미지 build/run 검증까지 진행했으며 공개 배포는 하지 않았다.
- WSL 설치 직후에는 Docker 재시작 시간 초과/API500이었다. 이후 `wsl --terminate docker-desktop` → Desktop 재시작으로 엔진29.8.2 응답·이미지 build·Compose Healthy를 확인했다. 현재 Linux 전체 **133 passed / 0 skipped**, 두 스모크와 설치 이미지의 실제 HTTP mock E2E 통과다. Windows는 새 baseline **126 passed / 7 errors**(모두10014)로 재부팅 후 검증이 남는다. [현재 검증](../verification/runtime-final-2026-10-22.json), [설치 당시 기록](../verification/wsl-install-2026-10-22.json). GitHub CI·외부 배포·G0/G1 연구 수용은 완료하지 않았다.
- 최종 확인 중 Desktop 종료/pipe 소실을 추가 관측했다. 앱 재실행 뒤 같은 컨테이너 Healthy를 다시 확인했으나 종료 원인·장기 지속성은 미확정이다. 브라우저 연결 오류로 이번 화면 상호작용은 차단됐다. Docker 복구 뒤 Windows socketpair probe도55/60 성공·5건10014로 미해결임을 재확인했다.
- **10월 23일 최신 검사:** 사용자 재부팅 완료 보고 후 Windows133개는120 pass/2 failures/11 errors, smoke exit1, 합성 eval8/8 exit0이었다. 13건 모두10014를 포함한다. 커널 LastBoot는10월21일로 남아 재시작 범위 확인 중이며 원인 해결로 표시하지 않는다. 표준 Desktop 실행 뒤 동일 서비스 Healthy를 확인했고, 같은 이미지·임시 DB의 실제 Chrome에서 정상 승인/복구·충돌/과거 초안 차단을 검증했다. 테스트 컨테이너는 제거했다. [최신 기록](../verification/reboot-final-2026-10-23.json). 이전 브라우저 차단은 이 Chrome 경로에서 해소됐으며 장기 안정성·연구 수용·공개 배포는 계속 미완료다.

2026-11-06: 승인함의 저장 주장·유효/관측 시점 표시를 추가했다. 현재 근거 검토가 가능한 호출자에게만 읽기 투영한다. [참조 범위](../replica/recon.md), 검증은 replica/verification.md. G0/G1 연구·운영 수용 게이트는 이번 변경으로 완료되지 않는다.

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

2026-11-20 후속 QA에서 승인함의 잘못된 서버 응답이 오류 안내로 표시되고 정상 재조회로 복구되는 것을 Chrome에서 확인했다. WORK_LOG.md 참조.

## 2026-11-20 · OP2 승인함 권한 안내

승인함 상세에서 현재 계정·근거·영수증에 따른 허용 행동을 반환한다. 합성 API와 브라우저에서 제한된 응답, 대조, 권한 회수, 선택·로그아웃 후의 지연 응답을 검사했다. 설치된 데스크톱 검증과 G0/G1 연구 결과는 별도다.

2026-11-20 Windows 설치본은 BOM 없는 시작 JSON과 시작 실패 안내를 반영했다. 격리 설치본의 WPF에서 초안 복구·인계·재승인·실행 영수증을 확인했다. 한 차례 발생한 Windows 소켓 오류 10014는 앱 재시도로 복구했으며, 시스템 수준 원인과 일반 배포 수용은 미완료다. WORK_LOG.md 참조.

2026-11-21 기존 WPF 설치 구성에서 승인함의 목록·근거·승인과 인계 결과가 이어지는 화면을 검증했다. 동일 웹 빌드의 키보드·권한·이전 응답 회귀도 통과했다. 사용자 설치 환경과 일반 배포 검증은 별도다. WORK_LOG.md 참조.

2026-11-21 격리 후보: 승인함 병렬 큐·근거·권한/영수증 레일과 기존 API를 이용한 작업대 내 관측 비교를 구현했다. 검증·디스크/Windows 환경 한계는 WORK_LOG.md와 workspace outputs/desktop-redesign/opspilot/actual에 기록한다. G0/G1·공개 배포·운영 수용 상태는 변경하지 않는다.

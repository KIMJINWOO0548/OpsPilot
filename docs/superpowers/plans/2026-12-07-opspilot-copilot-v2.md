# OpsPilot-X 코파일럿 v2 구현 설계서

> 구현 담당 에이전트는 `superpowers:subagent-driven-development` 또는 `superpowers:executing-plans`를 사용한다. 체크박스는 구현 시점의 작업 단위다.

**목표** 운영자가 변경을 검토하고 독립적으로 승인한 뒤, 격리된 모의 카나리의 적용·원복 증빙을 같은 요청에서 확인할 수 있게 한다.

**구조** FastAPI 앱 안에 `/api/v2` 라우터와 가산 SQLite 스키마를 추가한다. 승인과 최초 대상 변경을 분리하고, 로컬 워커는 DB에 기록된 의도만 처리한다. React 콘솔은 v2의 판단과 작업 가능 여부를 서버에서 받아 표시한다.

**기술** Python 3.12, FastAPI/Pydantic, 표준 `sqlite3`, React/TypeScript/Vite, pytest, GitHub Actions. 새 프레임워크나 모델 런타임 의존성은 추가하지 않는다.

**명세 및 기준** [OpsPilot 코파일럿 v2 설계](../../OPSPILOT_COPILOT_V2_DESIGN.md) · `main@8704622393375c774c52d4406af8463268322478` · 2026-12-07 · 구현 전 계획.

## 공통 제약

- 대상은 서버가 명시적으로 초기화한 격리된 로컬 합성 작업공간이다. 합성 권한과 설정은 `v2_mock_*`에만 둔다. 기존 로그인용 계정·팀·ACL은 변경 대상이 될 수 없다.
- 현재 세션과 소속 범위를 SQL 후보 생성 전에 검사한다. `effective_at`과 `known_as_of`는 UTC로 처리하며 유효 구간은 `[valid_from, valid_to)`로 비교한다. 이미 생성된 근거 pin도 현재 ACL에 재검증한다.
- 승인 전 대상 변경·모의 작업 주문은 0건이다. 승인 후에도 별도 시작을 제출하고 최초 대상 변경 직전에 자격·근거·만료를 검사한다. 모델이나 사용자 텍스트를 SQL·권한·설정 실행 입력으로 전달하지 않는다.
- v1 API·저장 데이터·기존 EIE 네 상태·PDF 검증은 그대로 회귀 검사한다. 작업과 권한 경계를 침범하는 변경은 그 Phase에서 막는다. 합성 결과는 운영 성능이나 G0/G1 연구 완료로 보고하지 않는다.
- 단계는 서버의 `OPSPILOT_V2_PHASE=0|1|2|3`으로 제한한다. 기본값은 `0`이다. v2 초기화·측면 작업·워커 실행은 단계뿐 아니라 승인된 합성 작업공간 경계도 확인한다. 비활성 라우트는 `404`로 응답한다. 설정을 내릴 때 새 시작은 중단하고, 남아 있는 활성 실행의 제한 원복과 조정은 워커 종료 전에 끝낸다.

## 우선 검토할 실패 경로

| 입력 또는 장애 | 기대 동작과 담당 작업 |
| --- | --- |
| 간접 의존이 ACL 밖 자료를 경유하고 나중에 기록된 정정까지 존재 | 자료 존재가 건수·digest·잠금에 나타나지 않고 이전 관측 답이 유지된다. P1.2 |
| 권한 회수·검토 인계가 체크리스트 제출 직후 또는 워커 커밋 직전에 발생 | 오래된 확인과 적용이 거부된다. 이미 적용됐다면 승인된 복구 범위만 검토한다. P2.2, P3.1 |
| 요청 변경 또는 로그아웃 뒤 이전 상세·인용 응답이 늦게 도착 | 폐기한 응답은 화면과 열린 인용을 갱신할 수 없다. P1.3, P2.2 |
| 경합 워커가 응답을 잃고 복원된 DB에서 오래된 리스가 살아남음 | 새 쓰기 전에 영수증을 대조하고 이전 워커의 쓰기를 거부한다. P3.1–P3.3 |
| 원복 대상 값은 예전과 같지만 다른 요청이 최신 revision을 만들었거나 PDF가 실패 | 원복은 보류하고 렌더링 재시도로 대상 효과를 만들지 않는다. P3.2–P3.3 |

## 파일 접점

아래 신규 경로는 구현 시 만든다. 현재 저장소 접점은 링크로 연결했다.

| 경로 | 역할 |
| --- | --- |
| `src/opspilot_x/api.py` | `create_app`에서 v2 라우터·마이그레이션을 연결한다. 기존 `principal`, `live_actor`, `clock`, `connection` 경계를 주입한다. [현재 앱 팩터리](../../../src/opspilot_x/api.py#L176) |
| `src/opspilot_x/copilot/{types,store,api}.py` 및 `__init__.py` | v2 타입·명시적 출력 모델, SQLite 스키마/쿼리, FastAPI 라우터. `store`는 호출자가 전달한 연결을 사용하고 스스로 업무 transaction을 커밋하지 않는다. |
| `src/opspilot_x/copilot/{impact,review,canary,worker,receipts}.py` | 가상 변화 계산, 정책·심사, 상태 전이와 원복, 로컬 워커 진입점, 감사 영수증을 책임별로 둔다. 기존 코드의 인증·EIE·PDF 경계를 재사용한다. [근거 저장소](../../../src/opspilot_x/evidence_store.py#L54) · [EIE](../../../src/opspilot_x/eie.py#L39) · [PDF](../../../src/opspilot_x/pdf_report.py#L169) |
| `src/opspilot_x/auth.py`, `database_backup.py` | P3에서 서버 내부 세션 참조 및 v2 복원 격리를 연결한다. [인증 저장소](../../../src/opspilot_x/auth.py) · [백업과 복원](../../../src/opspilot_x/database_backup.py) |
| `web/src/copilot-api.ts`, `copilot-workspace.tsx`, `copilot.test.ts` | v2 계약, 영향·심사·실행 화면, 요청 경합 테스트. `main.tsx`에 진입점만 연결하고 `web/package.json`의 테스트 대상에 새 파일을 등록한다. [앱](../../../web/src/main.tsx) · [기존 승인함](../../../web/src/review-workspace.tsx) · [웹 스크립트](../../../web/package.json) |
| `tests/test_copilot_{api,impact,review,worker,receipts}.py`, `tests/copilot_fixtures.py` | 실 API, SQLite 스냅샷, 가상 시계, 인증 계정, 장애·재시작 및 기존 계약을 검증한다. |

## 공통 데이터와 HTTP 계약

`ChangeSpec`은 `kind`, `operationId`, `targetRef`, `assetId`, `params`, `claimKeys`, `reason`을 갖는 판별 유니온이다. 클라이언트는 actor·tenant·team·EIE 판정·임계치의 시스템 기본값을 지정할 수 없다. 모의 연산은 `CONFIG/set_alert_interval {minutes}`, `SQL/set_fixture_service_tier {tier}`, `PERMISSION/set_fixture_role_read {roleRef, allowed}` 세 가지로 시작한다. 각 선택 필드와 조건은 등록 연산의 코드와 타입으로 고정한다. `effectiveAt`과 `knownAsOf`는 요청 본문에 UTC offset과 함께 받으며 서버 내부의 `AnalyzeRequest`에서 기존 필드명으로 변환한다. 날짜 범위 밖의 값과 스키마 위반은 `422`로 응답한다.

| 단계와 엔드포인트 | 입력과 성공·충돌 계약 |
| --- | --- |
| P1 `GET /api/v2/capabilities` | 현재 세션에 `phase`, `version`, `enabledActions`를 반환한다. `phase=0`에서는 외부 v2 표면이 없고 React는 v1만 표시한다. |
| P1 `POST /api/v2/change-requests` | `ChangeSpec`과 두 시점을 받아 `201`과 새 요청을 반환한다. 같은 작성자의 동일 멱등 키·본문은 최초 생성 결과를 재사용한다. |
| P1 `GET /api/v2/change-requests[/{id}]` | 현재 사용자 범위의 목록·상세를 반환한다. 목록은 `(createdAt, id)` 안정 정렬과 커서를 사용한다. 타 범위·없는 ID는 동일 형태 `404`다. |
| P1 `POST /api/v2/change-requests/{id}/dry-runs` | `{requestRevision}`과 멱등 키를 받아 `201` 및 `DryRunResult`를 반환한다. 입력이 같은 재요청은 결과를 재조회하고 바뀐 revision은 `409`다. |
| P1 `GET /api/v2/change-requests/{id}/sources/{pinId}` · `GET /api/v2/change-requests/{id}/comparison?knownAsOf=<K2>` | URL의 핀은 해당 요청·공개 가능한 심사 건에 속해야 한다. 두 관측 비교는 승인 시각과 별개로 같은 읽기 transaction에서 계산하고 서버 현재 이후의 `K2`는 `422`로 거부한다. |
| P2 `POST /api/v2/change-requests/{id}/{checklist,decision}` | 모든 입력에 `{requestRevision, reviewVersion, simulationId, simulationDigest}`를 받는다. 체크리스트는 서버가 정한 `checklistDefinitionId`와 `itemId`, 결정은 `action`·사유·해당 시 `conditions`를 받는다. 유효한 체크와 결정은 `200`, 오래된 심사나 안전 가드 실패는 `409`다. |
| P2 `POST /api/v2/change-requests/{id}/{handover,cancel,reopen}` | 위 심사 버전·digest와 사유를 받는다. 인계는 `assigneeRef`가 필요하다. 상태 또는 최신 심사 결합이 맞지 않으면 `409`다. |
| P3 `POST /api/v2/change-requests/{id}/executions` | `{approvalId, reviewVersion, approvalDigest}`와 멱등 키를 받아 최초 `202` 및 `executionId`를 반환한다. 같은 승인 번들은 키를 바꿔도 실행 ID가 하나다. 변경된 본문에 기존 키를 쓰면 `409`다. |
| P3 `GET /api/v2/executions/{id}` · `GET /api/v2/executions/{id}/receipts/{receiptId}[/pdf]` | 현재 권한으로 상태와 확정 증빙을 반환한다. PDF에는 저장 바이트의 SHA-256 기반 `ETag`를 붙이고 `Cache-Control: no-store`를 유지한다. PDF 생성 중 상세는 `reportStatus`를 반환하며 아직 생성되지 않은 PDF는 `409 REPORT_NOT_READY`로 응답한다. |

모든 쓰기는 기존 CSRF와 세션 검사를 적용한다. v2 요청의 멱등 키는 쓰기 경로·조직·팀·행위자·객체 범위에 결합한다. `Idempotency-Key` 헤더를 필수로 하고, 성공 상태와 자원 참조를 저장한 뒤 현재 자격으로 결과를 다시 투영한다. 대상별 업무 작업 키는 행위자와 무관한 별도 키다. v2 오류는 `{detail: {code, message}}`로 통일하되 프레임워크 입력 검증, 인증 미들웨어와 v1 형식은 보존한다. 세션 없음은 `401`, 객체가 보이지만 행위 자격·CSRF가 없으면 `403`, 가드·revision·입력 결합·멱등 충돌은 `409`다.

`requestRevision`은 요청 사양 버전이고 v2 최초 버전은 `1`이다. 초안 편집 API는 초기 범위에 포함하지 않는다. 사양 변경은 새 요청으로 등록한다. `reviewVersion`은 현재 심사를 식별하며, 새 시뮬레이션을 채택하거나 인계·재개·결정할 때 증가한다. 같은 버전의 체크리스트 항목 확인은 버전을 올리지 않는다. 결정은 심사에 사용한 버전과 결정 후 버전을 모두 저장한다. 워커는 결정 후 버전과 승인 번들에 대해 최초 변경 자격을 확인한다.

새 요청은 `REVIEW_PENDING`과 `reviewVersion=1`로 등록한다. 본인과 같은 팀의 적격 검토자만 읽는다. 인계된 요청의 승인·체크는 현재 담당자가 수행한다. 사유가 있는 반려·보류는 `REJECTED`·`DEFERRED`가 된다. 독립 검토자는 이 상태를 최신 심사 결합으로 다시 열 수 있다. 작성자 취소는 `CANCELED`이며 같은 요청을 재개하지 않는다. 인계·취소는 먼저 확정된 효과나 미확정 시도가 없는 경우에만 허용한다. 승인 후 허용되는 취소·인계는 미사용 승인을 폐기하고 대기 의도를 같은 transaction에서 취소한다. 인계와 최종 결정의 경합은 동일한 `reviewVersion`에서 하나만 성공한다.

SQLite 초기화는 Phase별 가산 migration으로 분리한다. `change_requests_v2`, `dry_runs_v2`, `request_idempotency_v2`가 P1의 원장이다. `v2_mock_*`는 별도 합성 인벤토리·의존 edge·실행 이력과 타입별 목표 사본으로 구성한다. 인벤토리/edge/이력은 조직·팀과 유효/기록 시점, 출처 revision을 갖는다. P2의 `review_attestations_v2`, `approvals_v2`는 변경 불가 심사 근거를 담는다. P3의 `executions_v2`, `execution_events_v2`, `outbox_v2`, `operation_receipts_v2`, `receipt_reports_v2`는 실행/방향별 고유 키를 가진다. 복합 FK 또는 조회 조건에 scope를 포함하고, 후보 scope·관측 시각·대상과 outbox의 `(status, next_attempt_at)`을 인덱싱한다. 제약과 migration을 빈 DB와 기존 v1 DB 양쪽에서 검사한다.

## Phase 1 · 승인 전 영향도

### P1.1 합성 작업공간과 요청 등록

**파일** `api.py`, `copilot/{__init__,types,store,api}.py`, `tests/test_copilot_api.py`, `tests/copilot_fixtures.py`.

**인터페이스** `mount_copilot(app, *, connection, principal, live_actor, clock, phase) -> None`, `initialize_copilot(db: sqlite3.Connection, phase: int) -> None`. `create_change_request(db, actor: Actor, spec: ChangeSpec, clocks: Clocks) -> ChangeRequest`는 등록, 범위 조회, 멱등 효과를 호출자 transaction에 묶는다.

- [ ] `test_copilot_routes_default_off`, `test_additive_migration_preserves_v1`, `test_create_request_idempotency_and_cross_scope_list`를 작성한다. Phase 0은 `404`, 마이그레이션 두 번은 같은 v1 저장 결과, 다른 팀의 목록·상세는 비노출, 동일 키·다른 입력은 `409`를 단언한다. `test_reject_unregistered_operation_and_actor_override`는 비등록 연산·위조 필드를 물리적 대상 효과 없이 거절한다.
- [ ] `python -m pytest -q tests/test_copilot_api.py`에서 v2 라우트·스키마가 없어 실패하는 것을 확인한다.
- [ ] `CONFIG`의 서버 세션 재검증과 등록 경로부터 연결하고, 같은 작성자와 scope에서만 생성 키를 재사용한다. 다른 두 연산은 P1.2에서 열 때까지 거부한다. 합성 fixtures는 명시적 초기화로만 적재한다. 로컬 허용 경계는 요청 `Host` 헤더에 의존하지 않는다.
- [ ] 같은 명령의 통과를 확인한 뒤 `feat: add local copilot request boundary` 단위로 기록한다.

### P1.2 snapshot·EIE·영향 계산

**파일** `copilot/{impact,store,api,types}.py`, `tests/test_copilot_impact.py`.

**인터페이스** `load_impact_snapshot(db, actor: Actor, spec: ChangeSpec, clocks: Clocks, limits: ImpactLimits) -> ImpactSnapshot`, `compute_dry_run(snapshot: ImpactSnapshot, spec: ChangeSpec, limits: ImpactLimits) -> DryRunResult`. 저장 단계는 `publish_dry_run(db, actor, request, snapshot, result) -> DryRunResult`다.

- [ ] `test_registered_changes_count_without_target_writes`에서 설정 1건과 의존 작업 2건, 순환의 1회 집계, 모의 SQL 행과 권한 조합의 별도 단위, 대상·v1 작업 원장의 변경 0건을 단언한다. `test_temporal_replay_excludes_late_records`는 `recorded_at == K` 포함, 후속 정정 제외, `valid_to == T` 제외를 검증한다.
- [ ] `test_hidden_inventory_does_not_change_output_or_digest`, `test_budget_returns_hold_with_unknown_count`로 숨은 중간 노드·이력·근거가 결과를 바꾸지 않고, `maxNodes=2`에서 알려지지 않은 영향은 `value=null`로 남는지 검사한다. `test_recalculation_does_not_publish_after_revocation_or_revision_change`와 `test_reader_with_different_projection_must_refresh`로 stale snapshot과 다른 권한의 조회를 검사한다.
- [ ] `python -m pytest -q tests/test_copilot_impact.py`에서 결과·가드가 없어 실패하는 것을 확인한다.
- [ ] `PRAGMA query_only=ON`인 읽기 연결에서 현재 주체와 자원 ACL을 같은 transaction으로 확인하고, SQL이 허용한 후보를 메모리로 올린다. `authorized_evidence(..., connection=db)`와 `evaluate(..., seed=...)`를 사용한다. 근거가 없으면 `seed=[]`를 사용하며, 모의 가정은 확인된 EIE 결과에 적용할 별도 조건으로 두고 실제 SOP로 평가하지 않는다. 고정 업무 시점 비교는 `compare_snapshots`를 사용한다. 기존 저장 집계의 범위가 현재 독립 검토자의 범위와 동일함을 입증하지 못하면 집계·diff·인용·digest를 숨기고 `REVIEW_REFRESH_REQUIRED`로 잠근다. [비교 함수](../../../src/opspilot_x/comparison.py#L12)
- [ ] 읽기 transaction 밖에서 `CONFIG` 전후 값을 먼저 계산한다. 이어 `SQL`과 `PERMISSION`의 등록 연산별 가상 전후를 같은 제한 그래프에 연결한다. 합성 기본 예산은 노드 128개, edge 256개, 깊이 4단계, 가정 8개, 계산 500ms다. 예산은 합성 검증 입력이며 지연 목표를 뜻하지 않는다. 원문과 민감한 값은 범위 검사 및 마스킹을 거친다. 결과 메타데이터를 쓰기 직전에 `BEGIN IMMEDIATE`에서 현재 권한·요청·사용한 scope revision을 다시 확인한다. digest에는 결과의 순서·타입을 고정하고 생성 ID·시간과 전역 카운터를 제외한다. `coverage=PARTIAL|UNKNOWN`은 `HOLD`로 전파한다.
- [ ] `python -m pytest -q tests/test_copilot_impact.py tests/test_analysis_compare.py tests/test_evidence_store.py tests/test_proposal_evidence_acl.py`를 통과시키고 `feat: compute scoped copilot impact snapshots` 단위로 기록한다.

### P1.3 React 영향 패널

**파일** `web/src/{main.tsx,copilot-api.ts,copilot-workspace.tsx,copilot.test.ts}`, `web/package.json`.

**인터페이스** `loadCopilotDetail(id: string, signal: AbortSignal): Promise<CopilotDetail>`와 `CopilotWorkspace`를 추가한다. 네트워크 처리에 기존 동일 출처·CSRF 세션 계약을 사용한다.

- [ ] `test("ignores detail and citation results after selection or session changes")`, `test("renders unknown impact with unit and no numeric zero")`를 추가한다. 탭 진입, 등록, 새 dry-run, 근거 확인, 새로고침·재접속의 브라우저 수용 절차를 쓴다.
- [ ] `corepack pnpm@11.25.0 --dir web test`에서 새 동작이 없어 실패하고 해당 파일이 실제로 실행되는지 확인한다.
- [ ] v2 전용 목록과 상세에 시점, `EXACT_IN_SNAPSHOT`·`ESTIMATE`·`UNKNOWN`, 단위별 건수, 가상 diff, 잠금 사유를 표시한다. 로그아웃·팀 변경·객체 이동 때 기존 요청을 취소하고 세션·선택·응답 revision이 모두 일치할 때만 반영한다. 권한 관련 오류는 열려 있는 근거를 닫는다. 원문 버튼은 키보드로 이동·닫기가 가능해야 한다.
- [ ] `corepack pnpm@11.25.0 --dir web test`, `corepack pnpm@11.25.0 --dir web build`와 실제 React 브라우저 경로를 확인한 뒤 `feat: surface copilot dry run in review workspace` 단위로 기록한다.

**Phase 1 통과** `DR-01`~`DR-03`, `RX-02` 및 `local-contract-and-g2-ci`. 같은 합성 snapshot의 두 계산은 동일 digest이며, 대상·v1 작업 쓰기는 0건이다.

## Phase 2 · 위험 권고와 독립 승인

### P2.1 결정적 정책과 심사 요약

**파일** `copilot/{review,types,api}.py`, `tests/test_copilot_review.py`.

**인터페이스** `assess_risk(impact: DryRunResult, current_eie: Analysis, policy: ReviewPolicy) -> RiskAssessment`. 반환은 `riskLevel`, `recommendation`, `keyEvidence`, `reasonCodes`, `requiredConditions`, `reviewGate`, `policyVersion`이다.

과거 시점은 조사에 허용한다. 승인용 시뮬레이션 채택에는 기존 v1 등록과 같은 `0 ≤ now − T,K ≤ 3600초`를 적용한다. 합성 정책에서 `validUntil`은 계산으로부터 15분, 입력 시점 각각의 1시간 창 종료, 알려진 근거 만료 중 이른 시각이다. 승인·최초 적용에서는 `now < validUntil`과 현재 `(now, now)`의 EIE 상태·권고 대상·인용 ID/버전/checksum을 같은 연결에서 다시 검사한다. 사양에 고정된 과거 시점이 해당 창을 이미 벗어났으면 현재 시점의 새 요청으로 다시 시작하고 이전 결과는 조사 기록으로 남긴다. [기존 시점 가드](../../../src/opspilot_x/api.py#L665) · [현재 근거 비교](../../../src/opspilot_x/api.py#L328)

- [ ] `test_policy_precedence_and_evidence_limit`는 `SUPPORTED`의 좁은 직접 영향 `Low`, 간접 작업 2건 `Medium`, 등록된 중요 자산 `High`, 현재 `CONFLICT`·미확인 범위 `High/HOLD`를 검사한다. 가능한 근거 5건 중 우선순위와 안정적인 정렬 기준으로 3건 이하를 고른다. `test_history_and_policy_threshold_boundaries`는 이력 없음·경계 직전/동일/직후를 검사한다.
- [ ] `python -m pytest -q tests/test_copilot_review.py -k policy`에서 정책 구현이 없어 실패하는 것을 확인한다.
- [ ] `ops-v2-local-1`의 합성 테스트 값으로 직접 대상 1개 이내·간접 영향 0·복구 확인은 Low, 제한된 간접 전파는 Medium, 중요 자산·격리 가능한 모의 충돌 또는 한 영향 단위의 개수 4 이상은 High로 판정한다. 단위별 숫자를 합산하지 않는다. 현재 EIE 실패, 변조·만료, 불완전한 범위, 원복 계획 없음은 등급 계산 전에 `HOLD`다. 같은 등록 연산과 대상 종류의 최근 30일 이력을 추적한다. 이력만 없을 때 범위가 완결됐으면 `NO_HISTORY`를 이유에 남겨 최소 Medium으로 둔다. 사실은 허용된 인용을 붙인 결정적 요약으로 제공한다.
- [ ] 같은 명령의 통과를 확인하고 `feat: derive copilot review recommendations` 단위로 기록한다.

### P2.2 확인·결정·인계의 서버 가드

**파일** `copilot/{review,store,api}.py`, `web/src/{copilot-api.ts,copilot-workspace.tsx,copilot.test.ts}`, `tests/test_copilot_review.py`.

**인터페이스** `attest_review(db, actor: Actor, request_id: str, command: AttestCommand) -> ReviewDetail`, `decide_review(db, actor: Actor, request_id: str, command: ReviewCommand, now: datetime) -> ReviewDetail`. 인계·취소·재개도 같은 심사 결합과 상태 검사를 사용한다.

- [ ] `test_independent_review_attestation_cannot_be_replayed` 및 `test_current_eie_and_policy_cannot_be_bypassed`로 자가 승인, 임의 선택값, 상충 근거, 권한 회수·인계·확인 재사용·모의 결과 변조의 거부를 고정한다. `test_conditional_approval_records_conditions_without_target_write`는 독립 승인과 잠금 해소가 정상 동작하고 `before == after`인 대상 snapshot을 검사한다. `test_handoff_cancel_reopen_are_versioned`로 새 버전이 이전 확인을 잠그는지 검사한다.
- [ ] `python -m pytest -q tests/test_copilot_review.py`에서 전이와 가드가 없어 실패하는 것을 확인한다.
- [ ] `BEGIN IMMEDIATE`에서 세션, 독립성, 담당자와 세대, 같은 심사 버전, 만료된 근거 및 현재 EIE를 확인한다. `HOLD` 중 반려·보류는 가능하고 승인 계열은 잠긴다. 조건부 승인 권고의 `APPROVE` 직접 호출을 거부한다. 승인 가능한 High는 근거에 연결된 `impact-scope`, `policy-evidence`, `rollback-bounds` 확인을 요구한다. DB 키는 `(request_id, review_version, checklist_definition_id, item_id, approver_ref)`이며 동일 세션의 내부 참조, 계정 세대와 simulation digest를 저장한다. 승인 번들은 정책, 두 심사 버전, 사양·snapshot·근거 pin·확인·조건을 결합한다. `require_current_evidence`의 v1 상태 변경을 호출하지 않고 상태 전이 없는 판정 경계를 재사용한다. [기존 승인 가드](../../../src/opspilot_x/api.py#L441) · [기존 독립 승인과 인계](../../../src/opspilot_x/api.py#L744)
- [ ] React는 서버 `allowedActions`와 잠금 사유를 표시한다. 각 항목에 개인 확인과 원문 링크를 제공한다. `409`에서 이전 확인을 버리고 상세를 갱신한다. 승인 클릭은 결정 한 건만 보내며 실행은 별도 사람의 동작이다. 기존 v1 `issueReport` 경로는 v2에서 사용하지 않는다.
- [ ] `python -m pytest -q tests/test_copilot_review.py tests/test_approval_revocation.py tests/test_draft_handover_acceptance.py`, `corepack pnpm@11.25.0 --dir web test`, `corepack pnpm@11.25.0 --dir web build`를 통과시킨 뒤 `feat: enforce versioned copilot review and signoff` 단위로 기록한다.

**Phase 2 통과** `RG-01`·`RG-02`, 이전 Phase와 전체 CI. v2 요약과 조건 승인은 가능하고 새 실행 시작은 아직 활성화되지 않는다. 잠긴 건은 클라이언트 요청을 직접 제출해도 대상 효과 0건이다.

## Phase 3 · 카나리 적용·원복·감사

### P3.1 적용 의도와 워커 조정

**파일** `copilot/{canary,worker,store,types,api}.py`, `auth.py`, `tests/test_copilot_worker.py`.

**인터페이스** `enqueue_execution(db, actor: Actor, session_ref: str, command: StartCommand, now: datetime) -> ExecutionDetail`, `worker_tick(db_path: Path, *, worker_id: str, clock: Callable[[], datetime]) -> TickResult`. `python -m opspilot_x.copilot.worker --db <합성 SQLite> --once`는 한 번의 제한된 처리 주기를 돌린다. 명시적 `--poll`은 합성 작업공간에서 같은 주기를 반복한다. API·Desktop·Compose 시작은 워커 자동 기동과 결합하지 않는다.

| 영속 경계 | 해당 transaction의 검사와 확정 항목 |
| --- | --- |
| 시작 요청 | 현재 승인자·권한·기한·확정 심사 버전·승인 digest를 검사한다. `UNIQUE(approval_id)`와 기대 상태로 실행 및 APPLY outbox를 함께 커밋한다. |
| 워커 인수 | 현재 작업공간 epoch, lease 만료, 이전 상태를 확인한다. 작업 세대를 증가시켜 `APPLYING` 또는 `ROLLING_BACK`을 기록한다. |
| 대상 효과 | 작업공간 epoch·리스 세대와 대상 revision을 재검사한다. 적용이면 세션·계정 세대·현재 근거·기한, 원복이면 사전 승인된 보상과 현재 금지 정책을 확인한다. 모의 대상 변경과 불변 효과 영수증을 함께 커밋한다. |
| 확인 및 조정 | 기존 작업 키, 입력 digest와 결과 revision을 대조해 상태를 확정한다. 첫 효과와 이 단계를 분리해 응답 유실·재시작을 재현한다. |

적용의 정상 경로는 `APPROVED → APPLY_QUEUED → APPLYING → CANARY_ACTIVE`다. 승인된 관측 신호가 원복 의도를 만들면 `ROLLBACK_PENDING → ROLLING_BACK → ROLLED_BACK`으로 전이한다. 적용·원복 효과의 확인 경계에서 결과가 불확실할 경우 방향에 따라 `APPLY_UNKNOWN` 또는 `ROLLBACK_UNKNOWN`을 기록한다. 확인된 영수증이 있어야 각각의 정상 상태로 복구한다. 수정이 금지됐거나 버전이 바뀐 경우에는 실행을 `NEEDS_REVIEW`로 격리한다.

- [ ] `test_approved_request_starts_once_across_keys`로 승인 전·시작 전 대상 효과 0건과 정상 적용 1건을 확인한다. `test_stale_lease_and_revoked_session_cannot_apply`로 두 워커·이전 소유자와 취소/회수·만료 경합을 확인한다. `test_applied_receipt_survives_worker_restart`와 `test_missing_receipt_is_not_permission_to_repeat`로 작업 전후 장애를 분리한다.
- [ ] `python -m pytest -q tests/test_copilot_worker.py -k 'start or apply or restart or lease or receipt'`에서 의도·복구가 없어 실패하는 것을 확인한다.
- [ ] `auth.py`에 서버 내부 세션 참조 조회를 추가한다. 기존 `sessions.token_hash`와 account `session_version`을 조회용 참조로 사용하며, 쿠키·CSRF·내부 참조는 응답과 로그에 싣지 않는다. v1 `/auth/me` 출력은 유지한다. 조사·승인에 사용한 현재 EIE의 인용 결합 가드를 워커와 같은 DB transaction에서 재검증한다.
- [ ] 적용과 원복에 `(execution_id, kind)` 및 `operation_key` 유일성을 적용한다. 아예 실행되지 않았다고 입증하는 내부 증빙이 있을 때만 같은 키로 적용 재시도를 허용한다. 만료·회수·revision drift가 확인되면 `NEEDS_REVIEW`, 커밋 결과가 불확실하면 `APPLY_UNKNOWN` 또는 `ROLLBACK_UNKNOWN`이다. 영수증 단순 누락은 조회·보류의 근거다. 원복 단계에서는 기존 효과 영수증이 확인된 경우에만 terminal로 확정하고, 미효과가 확인돼도 현재 안전 조건과 원복 상태를 다시 심사하기 전까지 자동으로 다시 쓰지 않는다.
- [ ] 동일 테스트와 `python -m pytest -q tests/test_execution_recovery.py tests/test_approval_revocation.py`를 통과시킨 뒤 `feat: persist and reconcile local copilot executions` 단위로 기록한다.

### P3.2 관측 신호와 원복

**파일** `copilot/{canary,worker,store}.py`, `tests/test_copilot_worker.py`.

**인터페이스** `evaluate_canary(policy: CanaryPolicy, events: Sequence[Observation], *, activated_at: datetime, now: datetime) -> CanaryEvaluation`, `apply_rollback(db, execution: Execution, lease: Lease, *, now: datetime) -> OperationReceipt`. `activeTtlSeconds`는 승인 범위에 결합한다. 임계치만 선택한 요청은 승인 화면에 합성 정책의 기본 상한을 표시한 뒤 그 값을 결합한다.

- [ ] `test_time_and_threshold_boundaries`는 `activatedAt + TTL` 직전·동일·직후, 적용 전 승인 만료, `1/20`과 `2/20`의 500 bps 비교, LATE·중복·다른 실행 이벤트, 최소 표본 미달과 관측 마감을 단언한다. 신호가 동시 충족되면 지정 사유 순서와 원복 의도 1건을 검증한다.
- [ ] `test_rollback_rejects_aba_and_revoked_grant`는 현재 값이 같아도 다른 revision 또는 회수된 권한이면 대상 쓰기 0건을 확인한다. `test_rollback_receipt_recovers_after_commit_loss`는 같은 원복 ID와 한 효과만 재조회한다.
- [ ] `python -m pytest -q tests/test_copilot_worker.py -k 'threshold or rollback'`에서 관측·원복 가드가 없어 실패하는 것을 확인한다.
- [ ] 공개 지표 제출 경로 없이 등록된 합성 이벤트 소스만 읽는다. `UNIQUE(execution_id, source, event_id)`로 중복 제거한다. 창은 `[start, end)`이며 `occurredAt`은 창 배치, `recordedAt`은 닫힌 창의 적격 여부에 쓴다. 마감 후 도착한 이벤트는 닫힌 창을 다시 쓰지 않는다. 적용 커밋의 저장 시각을 TTL 기점으로 쓴다. 초과는 엄격한 `>` 비교이며 임계치 동률은 초과가 아니다. 동시 신호는 `CONFIRMED_CONFLICT → TTL_EXPIRED → ERROR_THRESHOLD → OBSERVATION_TIMEOUT` 순으로 대표 사유 하나를 정하고 나머지도 감사에 남긴다.
- [ ] 전체 대상의 현재 revision과 적용 영수증의 revision을 먼저 대조한다. 한 건이라도 drift 또는 보안 정책 충돌이면 전체 쓰기 0건을 보장한다. 적격하면 적용 전 상태의 허용 필드만 새 revision으로 복원한다. 충돌이나 일시 정지 상태에서도 이미 발생한 효과의 조회는 유지한다. 정상 관측에는 결과를 남기고 승인된 대상 집합을 확대하지 않는다.
- [ ] 같은 명령의 통과를 확인한 뒤 `feat: roll back bounded local canaries` 단위로 기록한다.

### P3.3 영수증·복원·브라우저 수용

**파일** `copilot/{receipts,store,api,worker}.py`, `pdf_report.py`, `database_backup.py`, `web/src/copilot-workspace.tsx`, `tests/test_copilot_receipts.py`, `tests/test_database_backup.py`, `tests/contracts/copilot_v2.hurl`.

**인터페이스** `verify_operation_receipt(db, receipt: OperationReceipt, execution: Execution) -> VerifiedReceipt`, `render_copilot_receipt(report: VerifiedReceipt) -> bytes`, `quarantine_restored_copilot(db: sqlite3.Connection) -> None`.

- [ ] `test_receipt_keys_digests_and_conditional_get`의 동일 URL·동일 바이트·SHA-256·ETag, 권한 회수 시 `304` 우회 금지, 변조 시 성공 표시 금지를 고정한다. `test_renderer_failure_never_replays_effect`는 먼저 성공한 대상 효과와 PDF 상태를 분리한다. `test_restore_fences_copilot_work_and_preserves_v1`과 `test_incomplete_v2_schema_is_not_published`로 이전 작업, 확정 영수증, 구형 DB, 복원 무결성을 확인한다.
- [ ] `python -m pytest -q tests/test_copilot_receipts.py tests/test_database_backup.py`에서 v2 계약 테스트가 실패하는 것을 확인한다.
- [ ] 특정 승인·적용·원복마다 다른 영수증 ID를 부여한다. JSON은 고정 스키마·직렬화와 테스트 벡터로 결합을 검사한다. UTC와 정수 단위를 고정한다. 기존 공통 PDF 직렬화·한글 글꼴을 공유하고 `render_approved_report`의 v1 레이아웃과 입력·출력은 유지한다. 별도 렌더가 쓰기 transaction 밖에서 끝나면 원본 digest를 다시 확인해 최초 확정 바이트만 저장한다. SHA-256은 무결성 확인에 사용한다.
- [ ] 기존 복원 훅에서 v2 테이블의 전체 존재·지원 버전을 가산 검사한다. 새 복원 사본에 새로운 작업공간 epoch를 발급하고 lease를 무효화한다. 미확정 효과는 조회·조정 우선으로 보존한다. 복원본에서 백업 시점 이후 효과가 없었다고 추정하지 않는다. 이미 확정한 v1/v2 영수증을 읽을 수 있는 권한 경로는 유지한다. [현행 복원 경계](../../../src/opspilot_x/database_backup.py)
- [ ] React에서 시작, 활성 관측, 원복/조정, JSON·PDF 조회를 각각 표시한다. 작성자와 독립 승인자로 실제 로컬 콘솔에서 정상 적용과 보류·원복을 재현한다. 동일 HTTP 경로는 Hurl 변수로 합성 계정·임시 포트를 받아 기록하고 코드 검증은 기존 pytest 환경에서 실행한다. 비밀값·고정 로컬 계정은 Hurl 파일에 넣지 않는다.
- [ ] `python -m pytest -q tests/test_copilot_worker.py tests/test_copilot_receipts.py tests/test_database_backup.py tests/test_pdf_execution.py tests/test_execution_recovery.py`와 웹 빌드·브라우저 경로를 통과시킨 뒤 `feat: issue and recover copilot audit receipts` 단위로 기록한다.

**Phase 3 통과** `CN-01`~`CN-05`, `RX-01`·`RX-02`와 이전 Phase 전체. 정상 적용·원복은 각각 변경 transaction 한 건과 확정 영수증 한 건을 남긴다. Windows와 Linux에서 같은 모의 시간을 사용하고 기존 v1 경로와 컨테이너 `/health`가 통과해야 한다.

## 공통 검증 및 완료 기준

| 검증 | 실행과 증빙 |
| --- | --- |
| 기준선 | 구현을 시작할 때 `python -m pytest -q`, `python scripts/smoke_demo.py`, `python scripts/eval_smoke.py`를 실행하고 기록한다. 문서 작성 시 기존 `test_eie.py`, `test_analysis_compare.py`, `test_proposal_evidence_acl.py`의 48건과 두 스모크가 통과했다. 기준 커밋의 전체 Windows·Linux·컨테이너 결과는 기존 CI 기록에 있다. [기준 커밋 CI](https://github.com/KIMJINWOO0548/OpsPilot/actions/runs/46837928054) |
| Python | `python -m ruff check src tests scripts`, 변경 파일로 `python -m ruff format --check`, 해당 Phase 테스트, `python -m pytest -q`. 기존 v1 DB로 부팅·비교·승인·인계·실행·PDF/응답 유실 회귀를 `RX-02`에서 유지한다. |
| React | `corepack pnpm@11.25.0 --dir web typecheck`, `corepack pnpm@11.25.0 --dir web test`, `corepack pnpm@11.25.0 --dir web build`. 로컬 브라우저에서 키보드 동작, 권한 변경 직후 표시, 고위험 확인, 지원 화면 폭을 검증한다. 기존 브라우저 검사는 선택 실행이므로 기본 CI 결과와 별도로 기록한다. UI 변경 후 impeccable 및 loopback URL Lighthouse를 실행하고 환경과 실측을 기록한다. [브라우저 검사](../../../tests/test_guidance_browser.py) |
| CI | [기존 workflow](../../../.github/workflows/ci.yml)의 Windows·Linux 테스트 탐색을 유지한다. 추가한 테스트가 수집되는지 확인하고 기존 스모크·소스 패키지·평가 계약 예제·컨테이너 체크를 그대로 실행한다. 계획의 `DR`, `RG`, `CN`, `RX` 시나리오와 로그를 Phase별로 연결한다. |
| 기록 | 구현 단계가 통과할 때마다 날짜·변경·명령·실측·미확인 항목을 [WORK_LOG](../../WORK_LOG.md)에 기록한다. [GATE_STATUS](../../GATE_STATUS.md)와 [TASK_BOARD](../../TASK_BOARD.md)에 합성 수용 상태를 동기화한다. 독립 평가 전 제품 효과·운영 성능은 미측정으로 둔다. |

측정·질의 편의 모델은 P2 이후 별도 ADR과 평가를 거쳐 선택한다. Phase 1~3의 질의 편의는 영향·근거·원복 조건을 표시하는 결정적 응답으로 수용한다. 운영 어댑터, 공개 서비스, Flutter v2 화면은 이 로컬 구현 일정 이후의 검증 범위다.

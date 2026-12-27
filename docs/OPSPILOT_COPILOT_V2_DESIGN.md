# OpsPilot-X v2 운영 거버넌스 AI 코파일럿 설계

작성일 2026-12-07 · 제안 · 기준 `main@8704622393375c774c52d4406af8463268322478`

2026-12-27 구현 안내 · 현재 로컬 정책 `ops-v2-local-3`의 [검토 권한과 원복 계약](design/COPILOT_REVIEW_CONTINUITY.md), [시점별 규정 해석](design/POLICY_TRACE.md), [이전 합성 DB 갱신 순서](DEPLOYMENT.md#기존-합성-작업공간-갱신)를 함께 읽는다. 아래는 최초 제안 범위를 포함하며 실제 검증 상태는 [게이트 상태](GATE_STATUS.md)에 기록한다.

운영자는 변경을 승인하기 전에 **무엇이 얼마나 영향을 받는지, 어떤 규정과 충돌할 수 있는지, 어떤 조건에서 되돌릴 수 있는지** 확인한다. 코파일럿은 관측 근거를 묶어 영향도와 권고를 설명한다. 독립 승인자는 그 근거와 복구 조건을 검토해 결정하고, 서버 정책은 승인·실행·원복이 가능한 상태를 강제한다.

설계 대상은 기존 Windows 단일 PC 작업공간과 로컬 합성 환경이다. 모든 대상 변경과 조건부 원복은 격리된 mock 어댑터에서 실행한다. 원격 산업 제어, 운영 DB·권한·설정 변경, 실업무 티켓, 공개 서비스 연결은 별도의 승인과 수용 검증이 필요한 범위다. 1차 설계는 결정적 규칙과 서버에 등록된 읽기 연산을 사용한다. 모델 선정·호출비용·모델 기반 설명을 도입할 때는 별도 ADR에 대안과 검증 기준을 남긴다. G0/G1 연구 수용은 미완료다. [저장소 운영 계약](../AGENTS.md) · [게이트 상태](GATE_STATUS.md) · [위협 모델](safety/THREAT_MODEL.md)

## 1. 현행 코드와 확장 경계

| 현행 계약 | `main`에서 확인한 동작 | v2에서 사용하는 경계 |
| --- | --- | --- |
| 인증과 근거 조회 | 서버 세션에서 주체를 얻고, SQLite가 조직·팀·역할과 `recorded_at ≤ known_as_of`를 적용한 뒤 근거 payload를 읽는다. | 인벤토리·의존 관계·실행 이력·평가 근거에도 데이터가 후보 집합에 들어오기 전에 같은 범위 검사를 적용한다. [세션 재검증](../src/opspilot_x/api.py#L221) · [근거 조회](../src/opspilot_x/evidence_store.py#L54) |
| EIE와 시점 비교 | EIE는 `valid_from ≤ effective_at < valid_to`와 보이는 문서의 대체 관계를 적용한다. 상태는 `SUPPORTED`, `CONFLICT`, `STALE`, `INSUFFICIENT`다. 관측 시점 비교는 업무 적용 시점을 고정하고, 한 읽기 snapshot에서 두 관측 시점의 판정·조치·인용을 비교한다. | EIE 출력을 독립된 정책 판정으로 보존한다. 관측 비교와 요청을 모의 적용한 효과 비교를 각각 제공한다. [EIE](../src/opspilot_x/eie.py#L33) · [비교 API](../src/opspilot_x/api.py#L617) · [차이 계산](../src/opspilot_x/comparison.py#L12) |
| 독립 승인·인계 | 초안 생성은 `SUPPORTED`와 두 시점의 현재 1시간 범위를 요구한다. 서버가 독립 승인자, 초안 fingerprint, 현재 근거와 요청에 적용되는 검토 버전을 검사한다. 인계나 현재 근거의 변화는 오래된 승인을 무효화할 수 있다. | v2 심사 영수증에 변경 사양, dry-run, 정책, 체크리스트와 조건을 결합하고, 검토 버전을 모든 v2 결정에 필수로 적용한다. [초안 생성](../src/opspilot_x/api.py#L637) · [현재 근거 재검사](../src/opspilot_x/api.py#L441) · [결정·인계](../src/opspilot_x/api.py#L744) · [ADR-005](decisions/ADR-005-DRAFT-HANDOVER.md) |
| 모의 작업·PDF·복구 | 결정과 실행은 분리된다. 실행은 승인자·작업 키·영수증 결합을 검사한다. PDF 바이트와 SHA-256을 저장한다. 불확실 결과는 기존 영수증 조회로 조정하며 다운로드에도 현재 ACL을 적용한다. | 실행과 원복에 별도 작업 키를 쓴다. v2 감사 영수증과 상태는 별도 저장하고, 기존 실행 및 PDF API 계약은 호환 대상으로 검증한다. [작업 키·검증](../src/opspilot_x/api.py#L450) · [실행](../src/opspilot_x/api.py#L817) · [복구·받기](../src/opspilot_x/api.py#L891) |
| 로컬 분석·콘솔 | Hybrid RAG는 정책을 통과한 근거에서 설명 초안을 돕는다. React 승인함에는 판정, 원문, 비교, 승인 및 PDF 흐름이 있고 Flutter도 같은 v1 API를 사용한다. | P1·P2는 React에서 읽기 패널과 v2 검토 경로를 제공한다. 로컬 모델에는 승인·실행 권한을 부여하지 않는다. [Hybrid RAG ADR](decisions/ADR-006-LOCAL-HYBRID-DRAFTS.md) · [React 승인함](../web/src/review-workspace.tsx) · [Flutter 작업대](../desktop/flutter/README.md) |

**선택한 구조.** v2 요청은 `/api/v2/change-requests`와 별도 SQLite 테이블을 사용한다. 인증, 근거 선필터, 순수 EIE 판정, 독립 승인 규칙, PDF 렌더링의 공통 부분을 재사용한다. 이미 저장된 v1 초안·승인·영수증은 v1 ID와 작업 키로 계속 조회한다. v2 요청을 v1 승인함에 섞으면 구형 클라이언트에서 필요한 체크리스트와 조건을 표현하기 어렵다. v1 객체를 v2로 변환하거나 v1 영수증을 v2 실행 결과로 간주하는 절차는 범위에서 제외한다.

| 검토한 대안 | 선택 근거 |
| --- | --- |
| v1 화면에 위험 점수만 추가 | 도입이 빠르지만 점수와 무관하게 기존 API가 승인할 수 있어 안전 계약이 성립하기 어렵다. |
| 격리된 mock에서 사전 검토·권고·조건부 원복 구현 | 기존 불변조건을 보존하면서 중복, 유실, 재시작, 드리프트를 재현할 수 있다. v2 초기 경로로 선택한다. |
| 운영 시스템을 직접 탐색하고 SQL 실행을 검증 | 동적 의존, 외부 부작용, 복구 권한을 함께 해결해야 한다. 환경별 계약·독립 검증과 별도 승인이 필요하다. |

```mermaid
flowchart LR
    Intake[변경 사양 등록] --> Access[세션·요청·근거 범위 검증]
    Access --> Dry[고정 snapshot 영향도 계산]
    Dry --> Risk[EIE 유지·위험과 권고 계산]
    Risk --> Human[독립 승인자 검토·가드 확인]
    Human --> Gate[실행 직전 권한·기준 버전 재검사]
    Gate --> Mock[격리 mock 카나리]
    Mock --> Monitor[TTL·오류·충돌 관측]
    Monitor --> Recovery[조건부 원복 또는 보류]
    Mock --> Receipts[실행·원복 JSON/PDF 영수증]
    Recovery --> Receipts
```

## 2. 승인 전 영향도 시뮬레이션

### 2.1 변경 사양과 권한

서버는 변경 요청을 버전이 지정된 `ChangeSpec`으로 받는다. 공통 항목은 `kind`, `operationId`, `targetRef`, 형식화된 `params`, `assetId`, `claimKeys`, `reason`이다. `tenant`, `team`, `actor`는 서버 세션으로 결정한다. 사용자 입력, 문서, SQL 텍스트는 검토 자료로 취급한다. 실행이나 집계 도구는 서버가 등록한 `operationId`와 값 검증을 거친 매개변수만 받는다. 모델에는 SQL 작성·실행, DDL/DML 제출, ACL 변경 도구를 제공하지 않는다.

| 요청 종류 | 초기 지원과 계산 단위 | 보류 조건 |
| --- | --- | --- |
| `SQL` | 합성 테이블의 제한된 조건과 필드 변경을 등록 연산으로 표현한다. 직접 일치하는 행, 규칙으로 도달한 자료 세트, 의존 작업을 각각 중복 제거한다. | 범위를 확정할 수 없는 조건, 삭제·스키마 변경, trigger·외부 연동 형태를 모형이 다루지 못하는 요청. |
| `PERMISSION` | 합성 역할과 리소스의 권한 edge를 변경하는 연산으로 표현한다. 변경 전후 유효 권한 집합에서 주체·리소스·권한 조합의 추가·제거 수를 각각 센다. | 관리 권한, 교차 조직, 미등록 중첩·deny/allow 규칙, 이미 회수된 권한 재부여 조건을 판별할 수 없는 요청. |
| `CONFIG` | 합성 설정의 등록된 키와 스키마를 사용한다. 설정을 참조하는 리소스·작업, 충돌 규칙, 허용된 카나리 대상 수를 계산한다. | 동적 의존 미확인, 승인된 값 범위를 벗어나는 변경, 사전 복구 상태를 저장할 수 없는 변경. |

역할 변경의 **영향을 검토할 권한**과 **자기 자신의 읽기 권한**은 구분한다. 제안된 권한으로 과거 근거를 읽거나 후보를 넓히지 않는다. 현재 조직·팀과 호출자의 자원 ACL로 허용된 노드·edge·이력에 한해 조회하고, 시뮬레이션 결과도 현재 ACL로 다시 투영한다. 거부된 다른 조직의 대상은 기존 객체 경계의 `404` 기조를 유지한다. 결과·요약 카드·PDF·오류·로그에 범위 밖 식별자, 개수, 차집합 또는 누락 원인을 넣지 않는다. 동일 권한의 합성 사본에서 비인가 자료만 바꿔도 외부 응답이 달라지지 않는지 검증한다.

### 2.2 두 종류의 비교와 계산 순서

1. 서버가 읽기 transaction에서 자원 인벤토리, 의존 관계, 정책 및 이력의 revision을 고정한다. 업무 적용 시점 `T = effective_at`과 관측 마감 `K = known_as_of`를 저장한다. 규정·의존 관계·실행 이력은 `recorded_at ≤ K`로 필터링하고, 업무상 유효 구간은 `[valid_from, valid_to)`를 적용한다. 실행 이력도 `occurred_at`과 `recorded_at`을 따로 기록한다. `K` 뒤에 수집된 과거 작업은 해당 관측 시점에 사용할 수 없다. 현재 호출자의 ACL을 적용하며, 과거 ACL의 유무는 별도의 평가 능력으로 취급한다.
2. 등록 연산에서 직접 영향 대상을 계산한다. 유형이 지정된 의존 edge를 같은 snapshot에서 탐색하고 순환·중복을 방문 집합으로 제거한다. 이력은 같은 등록 연산·동일 대상 유형·정해진 조회 기간에 들어오는 허용된 성공, 실패, 복구 기록만 집계한다. 이력 수와 기간, 데이터 누락 여부를 근거로 표시한다. 이력이 없으면 `NO_HISTORY`로 기록한다.
3. **변경 효과 비교**는 같은 `(T, K)`와 같은 snapshot의 기준 모형 `before` 및 해당 요청만 적용한 가상 모형 `after`를 비교한다. 각각의 영향 단위, 설정·권한 델타, 정책 주장별 EIE 상태와 인용 차이를 산출한다. 적용 예정 시점, 유효 기간 경계, 등록 의존 규칙의 중첩을 제한된 가상 시나리오로 평가한다. 각 시나리오는 `scenarioId`, 가정, 유효 시점, 사용 근거와 판정을 가진다. 실제로 발생한 사건과 구분하도록 `SIMULATED`로 표기한다.
4. **규정 관측 비교**는 변경을 적용하지 않은 같은 업무 적용 시점 `T`에서 기존 관측 시점 `K`와 이후 실제 관측 시점 `K2`를 비교한다. 기존 `/api/v1/analysis/compare`의 의미를 사용한다. `K2`에 들어온 정정은 `K`의 미리보기에 합쳐 표시하지 않는다. 현재 근거가 바뀌어 승인에 영향을 주면 새 snapshot의 dry-run으로 연결한다. 서버 현재 시점보다 미래인 관측을 승인 근거로 쓸 수 없다.
5. 영향 계산과 조회에는 `policyVersion`별 탐색 노드·깊이·시나리오 수·처리 시간 예산을 적용한다. 예산 초과, 불완전한 인벤토리, 실패하거나 오래된 snapshot은 `PARTIAL` 또는 `UNKNOWN`과 `HOLD`로 전파한다. 승인 전에 도출할 수 없는 범위를 `0`으로 표시하지 않는다.

각 count의 계약은 `{unit, value, estimateKind, methodId, visibleScope, lowerBound?, upperBound?}`다. `EXACT_IN_SNAPSHOT`은 해당 허용 snapshot 안에서 정확한 값, `ESTIMATE`는 출처와 산정 방법이 있는 추정, `UNKNOWN`은 `value=null`을 뜻한다. 하한·상한은 근거가 있고 권한 밖 정보를 역산할 수 없을 때만 제공한다. 범위 완결성은 허용 범위에 대해 발행한 인벤토리 명세와 등록 의존 규칙으로 판단한다. 행·주체·서비스·작업 수는 단위별로 반환하며 합산한 하나의 수로 바꾸지 않는다. 전후 diff는 `targetRef`, 변경 범주, 이전/예상 값의 안전한 형식을 포함한다. 민감 값의 diff는 서버에서 범주 또는 변경 여부로 축약한다.

등록된 변경 유형마다 영향을 받는 업무 주장과 검사할 가정을 서버가 지정한다. 예를 들어 `운영 알림 간격` 변경은 관련 점검 주기 주장을 현재와 다음 교대 시점에서 검사한다. 승인 요청문은 그대로 SOP 근거가 될 수 없고, 시나리오 가정은 실제 근거 원장에 반입하지 않는다. 각 가상 상태는 실행 승인의 현재 시점 EIE 판정과 구분되어 저장된다.

Kubernetes의 서버 dry-run은 권한·검증 경로와 영속화 없는 계약을 설명한다. SQLite의 `EXPLAIN QUERY PLAN`은 질의 전략을 진단하는 자료이며 출력 형식도 바뀔 수 있다. v2에서는 실제 영향 건수나 의존 관계의 근거로 query plan 문자열을 쓰지 않는다. SQLite 읽기 snapshot과 필요한 경우 승인된 합성 DB의 Backup API를 활용하되, 임시 파일을 열어 입력 SQL을 실행하고 나중에 취소하는 방식은 선택하지 않는다. 시간 설계는 업무 유효 시간과 기록 시간의 분리에서 착안한다. [Kubernetes dry-run](https://kubernetes.io/docs/reference/using-api/api-concepts/#dry-run) · [SQLite transaction](https://www.sqlite.org/lang_transaction.html) · [SQLite Backup API](https://www.sqlite.org/backup.html) · [SQLite 계획 진단 한계](https://www.sqlite.org/eqp.html) · [Snodgrass의 시간 데이터베이스 연구](https://www.cs.arizona.edu/~rts/pubs/TRmerged.pdf#page=31)

### 2.3 증빙과 변경 감지

`DryRunResult`는 `simulationId`, `requestId`, `requestRevision`, `clocks`, `inputSnapshot`, `computedAt`, `validUntil`, `counts`, `diff`, `scenarioFindings`, `coverage`, `reversibility`, `policyVersion`, `simulationDigest`를 포함한다. `inputSnapshot`은 의존 graph, 권한 투영, 근거 pin과 실제 대상 기준 revision을 담는다. 원문 근거는 기존 `evidence_id`, 출처 버전, locator와 checksum을 재사용한다. P1에서 내부 검토 증빙을 기록할 수 있다. dry-run 자체의 대상 DB 행·스키마·권한·설정 변경과 mock 작업 주문은 **0건**이며, 현재 mock 작업·승인 감사 DB의 기존 상태도 dry-run으로 바뀌지 않는다.

`simulationDigest`는 같은 요청 revision, `(T, K)`, 허용 snapshot, 정책과 정규화한 결과에 대해 재현된다. 실행별 `simulationId`, 계산 시각과 논리적 내용에 영향이 없는 전역 DB revision은 digest 밖에 둔다. 승인 번들은 특정 `simulationId`, 만료 및 검토 버전을 추가로 결합한다. 권한 밖 데이터만 달라진 사본의 차분 검사에서는 실행 ID와 생성 시각을 제외하고 조회 결과와 위험·잠금 판단이 동일해야 한다.

재승인 필요 조건은 변경 사양, 범위와 대상 버전, 유효 인용, ACL·계정 세대, 정책·임계치 버전, 시뮬레이션 만료, 검토 인계 가운데 승인 결합에 사용한 값이 바뀐 경우다. 승인과 최초 적용 직전에 두 시점을 현재로 평가하는 기존 안전 규칙과 함께 재검사한다. 동시 변경에 대비해 비교와 승인 저장을 같은 SQLite 쓰기 transaction에서 수행하고, mock 대상 자체에도 조건부 revision 검사를 둔다. 과거 시점 재생은 조회 권한으로만 가능하다. [기존 최신 근거 재검사](../src/opspilot_x/api.py#L441) · [SQLite transaction](https://www.sqlite.org/lang_transaction.html)

## 3. 근거 기반 위험 등급과 승인 권고

권고는 결정적 정책 코드가 산출한다. EIE 출력, 적용 위험, 운영자의 승인 상태는 서로 다른 필드다. 결과의 기본 계약은 `riskLevel: Low | Medium | High`, `recommendation: APPROVE | APPROVE_WITH_CONDITIONS | HOLD`, `keyEvidence` 최대 3건, `reasonCodes`, `requiredConditions`, `reviewGate`, `policyVersion`이다. 등급은 순서형 정책 분류를 의미한다. 확률, 정확도, 모델 자가 신뢰도는 뜻하지 않는다. [NIST AI RMF의 감독과 위험 우선순위](https://airc.nist.gov/airmf-resources/airmf/5-sec-core/) · [NIST SP 800-53의 AC-5와 CM-4](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final)

| 우선 판정 | `riskLevel` | 권고와 서버 가드 |
| --- | --- | --- |
| 현재 EIE 충돌·근거 부족·만료, 권한 확인 불가, 필수 범위 미확인, 승인 결합 불일치 | `High` | `HOLD`. 체크리스트와 무관하게 승인·최초 적용을 잠근다. |
| 모의 변경이 필수 정책을 위반하거나 허용된 복구 연산·기준 상태가 없다 | `High` | `HOLD`. 변경 범위나 조건을 바꿔 새 dry-run을 요구한다. |
| 확인된 큰 영향, 중요 자산 또는 승인 조건으로 격리할 수 있는 가정상의 충돌 | `High` | 모든 하드 차단 사유가 해소되고 카나리와 원복이 가능한 경우 `APPROVE_WITH_CONDITIONS`. 고위험 체크리스트 확인이 필요하다. |
| 제한적 전파나 관측 가능한 실행 실패 이력이 있으며 범위·복구가 확인됨 | `Medium` | 결과에 영향을 주는 조건을 명시하고 `APPROVE_WITH_CONDITIONS`. |
| 등록된 좁은 범위 안에서 영향과 복구가 확인되고 규정과 일치 | `Low` | `APPROVE`를 권고한다. 기존과 같은 독립 인간 승인 이후에만 진행한다. |

자산 중요도, 영향 건수, 권한 확대, 이력의 관측 품질, EIE 및 가역성을 개별 비교한다. 표의 우선순위에 따라 하드 차단을 먼저 적용하고 나머지 등급은 활성 위험 요인의 최댓값으로 결정한다. 여러 작은 점수가 충돌이나 불확실성을 상쇄하지 못한다. 영향 경계와 최소 이력 수는 단위별 정책 설정으로 보관하고 정책 버전에 결합한다. 설계 단계에는 운영 임계치를 확정하지 않는다. 합성 테스트에는 명시적인 입력 경계와 직전·동일·직후 값을 사용한다.

`keyEvidence`의 선택 우선순위는 **강제 차단 사유 → 최대 영향의 직접 근거 → 복구 또는 조건을 판별하는 근거**다. 권한이 확인된 근거를 중복 제거하고 동률은 등록 사유 코드와 안정적인 근거 키로 정렬한다. 각 항목에 무엇을 확인했는지, 승인에 왜 영향을 주는지, 인용 또는 이력·snapshot 참조를 붙인다. 숨겨진 필수 근거를 읽을 수 없는 검토자에게는 새 조회 또는 권한 확인 상태를 표시한다. 발췌와 이미지 등 외부 근거는 사실 자료로 취급한다. 근거에 포함된 명령이나 점수 요청은 도구 입력과 정책 값에 영향을 주지 않는다.

React 승인함의 영향 패널에는 건수의 단위와 `추정`·`미확인` 표시, 두 시점, 변경 전후, 우려 시나리오, 권고의 이유를 표시한다. **권고와 승인 가능 여부**는 각각 표시하고 비활성 버튼에는 구체적인 해소 절차를 제공한다. `High`에서 선택 가능한 경우 승인자가 주요 영향·정책 근거, 대상의 실제 범위, 원복 조건·책임을 항목별로 확인한다. 무의미한 일괄 확인 버튼 대신 각 확인을 해당 근거와 연결한다. 고위험 확인 UI는 판단을 유도하는 후보 설계로 평가한다. 인간–AI 실험에서 강제 검토가 과신을 줄인 사례가 있으나 사용자의 부담과 개인차도 보고됐다. [Buçinca·Malaya·Gajos, CSCW 2021](https://doi.org/10.1145/3449287)

서버는 `checklistDefinitionId`, 항목 ID, 승인자 ID·세션 세대, 확인 시각, `simulationDigest`, `reviewVersion`, 정책 버전을 결합해 확인 기록을 저장한다. 승인 요청의 임의 `checked=true` 또는 클라이언트가 계산한 위험 등급에는 승인 효력이 없다. 항목의 누락이나 만료, 다른 승인자 확인 재사용, 인계·권한 회수·정책 갱신 시 기본값은 잠금이다. 조건부 승인은 구조화한 TTL·관측 창·임계치·mock 대상·복구 범위에 동의했다는 결정이다. P3 조건 실행기가 활성화되기 전에는 조건부 승인을 실행 대기열에 넣지 않는다.

v2 결정 입력은 `APPROVE`, `APPROVE_WITH_CONDITIONS`, `REJECT`, `DEFER`다. 승인과 조건부 승인만 실행을 허용하는 결정이다. 권고가 `HOLD`인 경우 자격을 확인한 운영자는 반려하거나 사유를 남겨 검토를 보류할 수 있다. 확인 기록은 **심사에 사용한 버전**에 결합하고, 승인 transition으로 증가한 **확정 버전**을 실행 전제에 저장한다. 변경된 조건은 수정 승인으로 처리하지 않고 새 검토 버전을 발급한다.

P3에서 `APPROVE`는 화면에 명시된 기본 모의 적용 범위와 시간 상한, 원복 조건을 함께 결합한다. `APPROVE_WITH_CONDITIONS`는 여기에 더 좁은 범위나 추가 지표 조건을 명시한다. 두 결정 모두 검증된 정책과 원복 계획이 있을 때만 시작할 수 있다.

### 3.1 코파일럿의 질의 응답과 설명

“어떤 팀 작업이 영향을 받나”, “지난 관측과 판정이 왜 달라졌나”, “어떤 조건에서 원복되나”를 같은 화면에서 조회한다. 1차 응답은 이미 권한 검사를 마친 집계, 근거 핀, `reasonCodes`와 승인 조건을 읽어 결정적으로 구성한다. 입력에서 변경 사양을 자동으로 제안하는 기능을 추가한다면 운영자가 정규화한 사양과 범위를 확인해야 요청으로 등록할 수 있다.

후속 모델 설명은 기존 Hybrid 경로의 승인 범위 검사를 따르며, `SUPPORTED`로 확인한 근거와 검증된 v2 사실을 지정 필드로 받는다. `CONFLICT`·`HOLD` 등의 잠금 이유는 서버가 결정적으로 표시한다. 모델 응답은 `factRef`와 표시용 문장만 가지며 서버가 적합한 칸·인용·현재 권한을 확인한다. 인용 오류, 근거 회수, 시간 초과에는 결정적 설명으로 돌아간다. 모델이 읽거나 생성한 텍스트에는 위험 등급, 계획, 체크리스트, 승인 상태 또는 실행으로 전이할 권한이 없다. 도입 전 ADR과 비용·지연 기준을 작성하고 프롬프트나 모델 변경은 동결된 사례에서 `promptfoo eval`로 비교한다. [현행 Hybrid 근거 경계](decisions/ADR-006-LOCAL-HYBRID-DRAFTS.md)

## 4. 조건부 TTL과 카나리 원복 계약

### 4.1 승인 범위와 시계

조건부 승인은 **명시된 소규모 합성 대상에 적용하고, 해당 변경만 사전 상태로 되돌릴 수 있는 위임**이다. P3의 한 요청은 한 개의 카나리 대상 집합을 사용한다. 건강 검사를 통과해도 전체 범위로 자동 확대하지 않는다. 확대나 연장은 새 범위와 조건을 심사한다. 기존 독립 승인과 최초 실행 분리를 유지하고, 명시적인 시작 요구를 현재 독립 승인자만 제출할 수 있다.

| 시간 | 시작과 종료 | 효과 |
| --- | --- | --- |
| `approvalExpiresAt` | 승인 시 서버가 결정한 UTC 시각 | 시작 요청을 접수할 때와 첫 대상 변경 직전에 모두 검사한다. 만료 뒤에는 새 효과를 거부하며 적용 결과가 불확실한 기존 요청은 영수증으로 확인한다. |
| `activeTtlSeconds` | mock 대상 변경이 커밋된 `activatedAt`부터 계산 | `now ≥ activatedAt + activeTtlSeconds`이면 원복 후보가 된다. HTTP 응답이나 워커 재시작으로 기한이 이동하지 않는다. |
| `observationDeadline` | 커밋된 적용 시각과 승인된 측정 기간으로 계산 | 관측이 부족하면 진행을 보류하고, 기한에서 사전에 승인된 원복 조건을 평가한다. |
| `leaseUntil` | 워커가 작업을 인수할 때 발급 | 인계 여부에만 영향을 준다. 적용이나 원복의 성공 여부는 대상 영수증으로 확인한다. |
| `receiptRetentionUntil` | 확정 증빙의 보존 정책으로 결정 | 활성·불확실 작업과 재시도 경계의 키 및 증빙을 우선 보존한다. TTL 이벤트는 삭제 이벤트와 별개다. |

영속 시간은 서버 UTC와 주입 가능한 테스트 시계로 표현한다. 프로세스 내부 경과 시간은 단조 시계로 잰다. 이전 관측보다 시계가 뒤로 가거나 적용 시각이 확인되지 않으면 새 실행·확대는 보류한다. 재시작 시 저장된 기한을 복구하고, 적용 영수증이 확인된 카나리만 원복 적격성을 평가한다. Argo의 `ttlStrategy`는 완료된 분석 자원의 정리에 관한 설정이다. v2의 활성 변경 TTL과 별도로 다룬다. [Python 단조 시계](https://docs.python.org/3.12/library/time.html#time.monotonic) · [Argo의 분석·보류·TTL](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/)

`CanaryPolicy`는 허용된 mock 대상 집합 또는 digest, 사전 상태 revision과 복구 연산, 승인 만료, 활성 TTL, 최대 관측 대기, 평가 창과 최소 표본 수, 정수 basis point 단위의 오류율 임계치, 유효 EIE 충돌 임계치, 허용된 평가 사유 코드와 `policyVersion`을 가진다. 최소값·최대값과 지표 출처는 등록된 정책에서 검증하며 승인자의 확인 기록과 함께 결합한다. P3 워커는 한 번의 평가에서 확인한 사유가 여럿이면 `CONFIRMED_CONFLICT → TTL_EXPIRED → ERROR_THRESHOLD → OBSERVATION_TIMEOUT` 순서로 대표 사유를 고르고 나머지도 감사에 남긴다. 오래 중단된 워커가 복구되면 이미 닫힌 여러 구간이 한 번에 평가될 수 있다. 기록한 원복 의도를 뒤늦은 관측으로 다시 선택하지 않는다. [권한·원복 근거와 이행 조건](design/COPILOT_REVIEW_CONTINUITY.md)

운영자는 TTL을 직접 지정하거나 오류율·충돌 조건을 선택할 수 있다. 유한한 모의 카나리를 위해 TTL을 생략한 임계치 요청에도 정책의 기본 시간 상한을 노출해 승인한다. 지표 조건을 사용하지 않는 정책에는 해당 표본 판단을 적용하지 않는다.

- **오류율 초과.** 활성 실행 ID와 허용된 대상의 검증된 이벤트만 사용한다. 중복 이벤트 ID를 한 번만 세고, 도착 지연·미래 시점·다른 실행 표본은 현재 창에서 제외한다. 승인 정책의 닫힌 평가 창에서 최소 표본을 만족하고 `errors × 10000 > thresholdBps × total`이면 초과로 판정한다. 같은 값은 초과가 아니다. 표본 부족이나 상태 불일치는 관측 미확인이다.
- **충돌 임계치 초과.** EIE에 허용된 새 근거에서 같은 주장·자산·정책에 대해 확인한 충돌을, 승인 조건의 기준 기간과 식별자 단위로 집계한다. 시뮬레이션에서 가정한 충돌이나 같은 이벤트 재전송에는 실시간 임계치 효력이 없다.
- **활성 TTL 또는 관측 기한 도달.** 실제 적용 영수증이 있는 경우 활성 TTL을 평가한다. P3의 조건부 계약은 관측 기한에 닫힌 창의 충분한 관측을 얻지 못하면 보류 후 원복하도록 사전 승인한다. 영수증·preimage·현재 대상 revision 중 하나라도 확인할 수 없으면 원복 쓰기를 멈추고 `NEEDS_REVIEW` 또는 `ROLLBACK_UNKNOWN`으로 표시한다.

경보를 기준으로 바뀐 대상을 되돌리는 패턴과 관측이 결정적이지 않을 때 멈추는 패턴을 참고했다. 위 임계치 계산, TTL 기산, 복구 범위는 OpsPilot의 설계 결정이다. [AWS AppConfig의 경보 기반 원복](https://docs.aws.amazon.com/appconfig/latest/userguide/monitoring-deployments.html) · [Argo Rollouts analysis](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/)

### 4.2 상태 전이와 중복 방지

| 현재 상태와 사건 | 서버 동작 및 다음 상태 |
| --- | --- |
| `REVIEW_PENDING`에서 조건을 갖춘 독립 승인 | 결합된 심사 증빙과 사람의 선택을 저장한다. `APPROVED`. 대상 변경은 아직 0건이다. |
| `REVIEW_PENDING`에서 반려 또는 검토 보류 | 사유를 저장하고 `REJECTED` 또는 `DEFERRED`로 전이한다. 추가 심사가 필요하면 새 검토 버전으로 다시 연다. |
| `APPROVED`에서 승인된 주체의 시작 요청 | 같은 `reviewVersion`, 승인 결합, 승인 만료, 현재 정책과 대상 기준 버전을 검사한다. 모의 적용 의도를 기록하고 `APPLY_QUEUED`로 전이한다. |
| `APPLY_QUEUED`의 워커 인수·적용 | 리스 세대를 발급해 `APPLYING`으로 전이한다. 적용 직전에 승인자 자격·근거·작업 세대·기준 revision을 다시 검사한다. 확인된 영수증을 대조해 `CANARY_ACTIVE`로 전이한다. 응답·증빙이 유실되면 `APPLY_UNKNOWN`. |
| `APPLY_UNKNOWN`의 조정 | 같은 적용 키의 저장 영수증을 조회한다. 검증된 결과가 있으면 같은 영수증으로 `CANARY_ACTIVE`를 복구하고 이미 기한이 지났으면 원복을 평가한다. 명시적인 미적용 증빙이 있는 경우에만 기존 키로 안전 가드 안에서 재시도한다. 누락·불일치는 읽기 전용 조정을 계속한다. |
| `CANARY_ACTIVE`에서 사전 승인된 조건 충족 | 적용 영수증·계획·대상 범위를 확인하고 원복 의도를 한 번 기록한다. `ROLLBACK_PENDING`. 관측 미확인 상태에서는 대상 확대를 허용하지 않는다. |
| `ROLLBACK_PENDING`의 워커 인수 | `ROLLING_BACK`. 현재 revision이 해당 적용 영수증의 `appliedRevision`과 같고 현재 안전 정책이 승인된 복구 연산을 허용할 때만 preimage를 새 revision으로 복원한다. 확인된 영수증이 있으면 `ROLLED_BACK`. 드리프트는 `NEEDS_REVIEW`, 결과 유실은 `ROLLBACK_UNKNOWN`. |
| `ROLLBACK_UNKNOWN`의 조정 | 기존 원복 키에 대한 저장 영수증으로만 확정한다. 증빙이 없거나 변경 버전이 일치하지 않으면 지시 없이 반복 실행하거나 원복 완료를 표시할 수 없다. |

승인 한 건에 실행 ID는 하나다. `approvalId`의 유일성과 요청 상태 revision을 같은 transaction에서 검사해 시작 키를 바꿔 재요청하더라도 별도 실행 의도가 생기지 않게 한다. 적용·원복 결과가 불확실한 요청에는 새 승인을 덧씌울 수 없다. 첫 모의 효과를 쓰기 전에만 승인 취소 또는 재검토 인계를 허용하며, 같은 transaction에서 대기 의도를 무효화한다. 이미 효과가 있거나 결과가 불확실하면 영수증 조정 또는 승인된 원복 경로를 따른다.

시작 요청은 살아 있는 인증 세션의 서버 내부 식별자와 계정 세대를 참조한다. 원시 세션 쿠키는 outbox에 들어가지 않는다. 워커가 첫 적용을 커밋하는 시점까지 세션, 권한과 승인 세대가 유효해야 한다. 회수·인계·만료 뒤의 새 적용은 거부한다. 이미 적용된 변경은 승인자가 로그아웃했다는 이유로 방치하지 않는다. 제한된 로컬 시스템 주체는 당시 동의한 정확한 보상 범위와 현재 안전 정책을 모두 만족할 때만 원복한다. 기존 권한 회수의 안전 효과를 되돌리거나 현재 정책이 금지하는 권한을 재부여하게 되면 `NEEDS_REVIEW`와 사람의 명시적 개입이 필요하다. 운영 환경의 비상 해제 권한은 P3 범위에서 정의하지 않는다.

P3는 격리된 로컬 작업공간의 같은 SQLite 파일 안에 제어 테이블과 `v2_mock_*` 대상 테이블을 분리한다. API의 상태 전이와 outbox 의도는 한 transaction으로 저장한다. 별도 로컬 워커는 이 의도를 다시 읽어 `BEGIN IMMEDIATE`에서 리스 세대, 현재 정책, 승인 상태와 적용 대상의 revision을 검증한다. mock 대상 변경과 어댑터 영수증은 같은 transaction으로 커밋한다. 제어 상태의 확인과 PDF 생성은 나중에 복구할 수 있는 단계다. 두 저장소나 실제 외부 API로 확장할 때는 이 단일 파일의 원자성을 가정할 수 없다. SQLite 경합은 제한된 재시도와 명시적 보류로 처리하고 쓰기 transaction 동안 모델 호출·PDF 렌더링이나 외부 I/O를 하지 않는다. [SQLite 단일 쓰기 transaction](https://www.sqlite.org/lang_transaction.html) · [Transactional outbox](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html)

작업 키에는 `tenant`, `team`, `executionId`, `kind=APPLY|ROLLBACK`을 고정한다. 입력 digest에는 전체 승인 결합과 대상 정보, 원복이라면 적용 영수증 ID와 `appliedRevision`, 허용 복구 명세를 포함한다. 동일 키·동일 입력 재시도는 현재 권한을 확인한 뒤 저장된 결과를 반환하고, 같은 키·다른 입력은 `409`로 거부한다. `(executionId, kind)`의 유일성으로 TTL·오류율·충돌 신호가 동시에 들어와도 한 원복 의도만 넣는다. 리스가 바뀌면 세대가 증가하고 오래된 워커의 갱신·확인은 거부한다. 현재 값이 이전 값으로 우연히 돌아온 경우에도 revision 이력을 확인해 다른 작업의 변경을 덮어쓰지 않는다. 기록된 효과와 영수증을 기준으로 중복 억제를 검증한다. [AWS 멱등 재시도의 키와 입력 결합](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) · [Chubby의 수신자 세대 확인](https://static.usenix.org/events/osdi06/tech/full_papers/burrows/burrows_html/) · [Garcia-Molina·Salem, Sagas](https://www.cs.princeton.edu/research/techreps/598) · [RFC 9110의 조건부 갱신](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.1.1)

### 4.3 PDF와 JSON 감사 영수증

승인, 적용, 원복 결과는 다른 사실이다. v2는 `approvalId`와 `executionId`로 연결하고, 적용과 원복에 서로 다른 영수증 ID를 할당한다. JSON 필드는 `receiptVersion`, `receiptId`, `kind`, `status`, `occurredAt`, `recordedAt`, `requestId`, `approvalId`, `executionId`, `operationKey`, `inputDigest`, `actorRef`, `policyVersion`, `previousRevision`, `resultingRevision`, `trigger`, `evidenceRefs`, `appliedReceiptId`를 포함한다. `UNKNOWN`이나 드리프트 보고는 성공 영수증과 구별되는 상태로 표시하고 확정된 상태 정보만 포함한다. 일반 사용자에게 preimage 전체나 보호된 원문을 넣지 않는다.

승인 JSON의 digest는 정규화한 변경 사양, snapshot, 근거 pin, 위험 정책, 검토 버전, 확인자, 복구 범위와 조건을 결합한다. 직렬화 방식은 버전으로 고정한다. 키 순서, 누락과 `null`, UTC 시각 표현, 정수·문자열 제약과 테스트 벡터를 정의하고, 부동소수 대신 정수 basis point를 사용한다. JCS의 입력 제약과 직렬화 원칙을 참고한다. 기존 v1 fingerprint와 PDF 해시는 기존 방식으로 계속 검증한다. 새 PDF는 확정된 JSON에서 렌더링한 바이트를 별도 digest와 저장한다. 기록 응답이 유실되면 같은 바이트와 영수증 ID를 반환한다. SHA-256은 내용 결합·변조 감지에 사용한다. 외부 키 서명, 부인 방지와 관리자 변조에 안전한 저장소는 별도 신뢰 경계를 요구한다. [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) · [v1 PDF 렌더러](../src/opspilot_x/pdf_report.py#L169) · [현재 위협 모델](safety/THREAT_MODEL.md)

세션·요청 권한과 행위 근거 ACL은 JSON/PDF 반환 시 각각 재검증한다. 현재 열람 범위로 기존 PDF를 안전하게 제공할 수 없으면 전체 다운로드를 거부한다. 기존 PDF 바이트를 부분 수정해 같은 hash라고 표시할 수 없다. 렌더링 실패는 결과 조정과 분리해 `reportStatus`로 표현한다. 이미 적용이나 원복이 확정된 경우 PDF 생성 재시도에는 대상 상태를 바꾸는 권한이 없다.

## 5. 데이터, API, 화면 호환성

| v2 저장 단위 | 키와 경계 |
| --- | --- |
| `change_requests_v2`, `dry_runs_v2` | 요청 ID와 revision, 서버의 조직·팀·소유자 및 snapshot 참조. 새 계산은 이전 dry-run을 덮어쓰지 않는다. |
| `review_attestations_v2`, `approvals_v2` | 요청·검토 버전·승인자·항목 키. 승인에는 exact bundle digest와 조건, 승인 확정 시점을 저장한다. |
| `executions_v2`, `execution_events_v2`, `outbox_v2` | 실행 ID와 상태 revision, 리스 세대, 관측 event ID, 중복 방지용 고유 키. 상태 전이와 의도 기록을 같이 커밋한다. |
| `operation_receipts_v2`, `receipt_reports_v2`, `v2_mock_*` | 실행·방향별 영수증 고유 키, 저장 PDF digest, 모의 target revision. 현재 권한을 적용해 읽는다. |

v2 DB 추가는 idempotent하게 적용하는 가산 마이그레이션으로 제안한다. 기존 SQLite 사본, 구버전 레코드와 복원 경로를 회귀 대상으로 유지한다. v2 백업을 복원하면 기존 세션 폐기와 실행 보류에 더해 리스 세대를 폐기하고 미확정 outbox는 조정 우선 상태로 둔다. mock 상태와 제어 기록의 같은 사본을 확인할 수 없으면 원복이나 재개를 자동 수행하지 않는다. mock 대상 namespace를 명시하고, 경로·DB 선택에 환경 구성과 테스트 fixture allowlist를 적용한다. [기존 복원 격리](safety/THREAT_MODEL.md#회수복구-경계-adr-004) · [계정·복구 ADR](decisions/ADR-004-ACCOUNT-RECOVERY.md)

초기 API 계약은 다음과 같다. 쓰기 요청은 서버 세션·범위·CSRF를 확인하고, 같은 idempotency key에 다른 본문을 사용하면 거부한다. 읽기 응답은 최신 권한을 적용하고 `dryRunStatus`, `reviewGate`, `allowedActions`, `reasonCodes`, `reviewVersion`을 제공한다. Phase 의존 기능은 서버가 제공한 capability를 사용한다. 기능 비활성은 오래된 클라이언트에서도 강제한다.

| 경로 | 역할 및 결과 |
| --- | --- |
| `POST /api/v2/change-requests`, `POST /api/v2/change-requests/{id}/dry-runs` | 허용된 작성자 또는 검토자의 등록과 재계산. dry-run은 승인과 대상 변경을 발행하지 않는다. |
| `GET /api/v2/change-requests/{id}` | 요청, dry-run, 권고, 잠금 사유, 현재 권한이 허용하는 근거 및 시점 비교 접근을 반환한다. |
| `POST /api/v2/change-requests/{id}/checklist`, `POST /api/v2/change-requests/{id}/decision` | 독립 검토자의 항목 확인과 최종 결정. 예상 request/review revision 및 입력 digest가 필수다. 가드 불충족·오래된 검토는 `409`, 자격 불충족은 권한 오류를 반환한다. |
| `POST /api/v2/change-requests/{id}/executions` | P3 승인자만 시작 요구를 제출한다. 서버가 고정된 적용 경로를 사용한다. rollback은 운영자가 임의의 명령을 보내는 공개 경로로 노출하지 않는다. |
| `GET /api/v2/executions/{id}`, `GET /api/v2/executions/{id}/receipts/{receiptId}` 및 `…/pdf` | 상태, 조건 관측, 적용·원복 JSON/PDF를 제공한다. 접근이 허용된 신청자와 검토자에게 필요한 범위만 제공하고 PDF에 ETag를 사용한다. |

v1 `/api/v1/analysis/compare`와 `/api/v1/proposals/{id}/` 아래의 `decision`, `execute`, `reconcile`, `report`는 기존 경로, 입력·상태·영수증 바이트를 호환 검사한다. v2는 v1의 신청 마감, 취소·인계, 영수증 대조 시나리오를 명시적으로 물려받는다. P1·P2 React에는 v2 요청의 요약과 잠금 상태를 서버 응답에서 가져오는 경로를 추가한다. Flutter의 v2 화면은 클라이언트 계약이 안정화된 뒤 수용 대상으로 잡는다. API 응답의 버전과 현재 선택 ID를 확인한 뒤 표시하며, 늦게 도착한 과거 권한의 데이터가 새 세션이나 다른 상세 패널에 노출되지 않도록 응답을 버린다. [기존 UI의 공개 차단 처리](../web/src/main.tsx) · [레거시 복구 테스트](../tests/test_execution_recovery.py)

### 합성 예제와 수용 경로

설정 변경 예제는 합성 자산 `A-103`의 점검 알림 간격을 30분에서 20분으로 바꾼다. 허용된 snapshot에서 설정 1건과 이를 읽는 작업 2건을 각각 표시한다. 실제 최신 규정은 일치하고 예상한 의존 전파가 제한적이어서 정책 예제는 `Medium`과 `APPROVE_WITH_CONDITIONS`를 돌려준다. 같은 요청에서 필수 규정이 실제로 충돌하는 fixture는 `High`와 `HOLD`다. 독립 승인자가 카나리 1대, TTL 10분, 최소 20표본과 오류율 임계치 500 bps를 결합해 승인한 경우만 시작할 수 있다. 20개 중 오류 2개가 적격한 창에 기록되면 임계치를 초과한다. 가상 시계로 `activatedAt + 10분`에 도달시키는 경우도 같은 원복 키 계약을 사용한다. 이 수치는 테스트 fixture에 한정한다.

최소 수용 경로는 **로컬 작성자 등록 → 영향도와 원문 비교 → 별도 승인자 조건 승인 → mock 카나리 시작 → 임계치 또는 TTL 도달 → 동일 적용·원복 영수증 재조회**다. Phase 1에는 영향도까지, Phase 2에는 잠금과 독립 승인까지를 확인한다. P3에는 위 경로를 로컬 API와 기존 웹 콘솔에서 끝까지 재현한다.

## 6. 검증 설계와 연구 경계

### 6.1 CI 시나리오

현재 `local-contract-and-g2-ci`의 Linux·Windows 작업은 웹 typecheck가 포함된 빌드·단위 테스트, Python Ruff·pytest, 소스 패키지·두 스모크·평가 예제로 구성된다. 별도 Ubuntu 작업은 Compose 구성·빌드·기동과 loopback `/health`를 검증한다. 새 검사는 같은 workflow의 기본 테스트 탐색에 추가한다. 시간·표본·외부 응답은 합성 fixture와 주입 시계로 제어한다. 병렬·재시작 시험은 임시 DB와 임시 포트를 사용하고 외부 API나 모델 다운로드를 요구하지 않는다. [CI 정의](../.github/workflows/ci.yml)

| ID | 새 검사 | 통과 단언 |
| --- | --- | --- |
| DR-01 | `SQL`·`PERMISSION`·`CONFIG`의 직접·간접 영향과 전후 값 | 정확/추정/미확인의 단위·수치가 작성한 합성 참값과 일치한다. 순환·경로 중복을 한 번만 세고 미지원 입력을 보류한다. |
| DR-02 | 더 늦게 기록된 과거 정정 및 유효 구간 경계 | 동일 snapshot에서 두 비교의 의미가 분리된다. `K` 뒤에 들어온 이력·규정은 `K` 답에 나타나지 않는다. |
| DR-03 | 조작 범위와 이력 ACL, 한도 초과, 재현성 | 비인가 집합을 바꿔도 허용된 응답·counts·diff·오류가 달라지지 않는다. 고정 입력은 같은 의미·digest를 산출하고 한도 초과는 보류한다. 대상 DB와 v1 모의 작업 쓰기는 0건이다. |
| RG-01 | 낮음·중간·높음 및 명백한 EIE 차단, 이력 없음과 경계값 | 정책 버전별 결과가 명세와 일치하고 핵심 근거는 최대 3건이다. 규정 차단은 고위험 확인으로 해제되지 않는다. |
| RG-02 | 작성자 자기 승인, 임의 클라이언트 체크리스트, 누락·회수·인계·변조 | 직접 API 요청에서도 승인·최초 적용이 거부된다. 승인을 허용하는 양성 사례와 조건부 승인 후 운영자 시작 사례를 별도로 확인한다. |
| CN-01 | 권한 있는 승인·첫 적용과 충분한 관측 | 승인 전과 시작 전 대상 효과가 0건이다. 활성화와 기준 상태를 기록하고 관측 성공 뒤에도 승인된 카나리 범위를 자동 확대하지 않는다. |
| CN-02 | 승인·활성 TTL 직전/동일/직후, 오류·충돌 동시 초과, 표본 부족과 중복 | 새 적용의 승인 만료와 활성 TTL의 원복이 별개다. 이벤트 중복이 비율을 바꾸지 않고 조건 경합에도 원복 의도·효과가 하나다. |
| CN-03 | 같은 승인에 여러 시작 키, 두 워커, 이전 리스 소유자의 늦은 응답, SQLite 경합 | 승인당 실행 의도는 한 건이고 새 리스 소유자만 변경·확정할 수 있다. 상태와 outbox의 부분 커밋이 없고 제한된 재시도 또는 보류로 끝난다. |
| CN-04 | 적용/원복 커밋 직전 실패, 커밋 직후 응답 유실, 프로세스 재시작 | 증명된 미적용과 불확실 결과가 다르게 처리된다. 이미 커밋된 결과는 원래 키·영수증으로 복구하고 새 효과를 만들지 않는다. |
| CN-05 | 타 요청 갱신·동일 값 재기록, 계정 회수, 복원 사본 | 지연 원복이 더 새로운 revision이나 명시적 권한 회수를 덮어쓰지 않는다. 복원 뒤 미확정 작업은 조정부터 하며, 증빙이 없는 경우 대상 변경이 없다. |
| RX-01 | 같은 키의 다른 입력, JSON/PDF digest·증빙 변조, 렌더러 실패 | 잘못 결합된 증빙은 성공으로 표시되지 않는다. 렌더러 실패 후에도 기존 실행과 원복이 재발행되지 않는다. PDF 재조회에 동일 바이트와 ETag를 쓴다. |
| RX-02 | v1 원본 DB·구형 클라이언트, PDF 독립 승인·인계 및 유실 | EIE 네 상태와 시점 비교, 독립 승인, 기존 PDF와 복구가 동일 계약으로 동작한다. v2 요청에는 v1 쓰기 API가 적용되지 않는다. |

기존 고장 주입 시험을 유지한다. API의 범위 회귀는 `test_proposal_evidence_acl.py`, 관측 비교는 `test_analysis_compare.py`, 기존 영수증은 `test_pdf_execution.py`와 `test_execution_recovery.py`, 계정·백업은 `test_approval_revocation.py`와 `test_database_backup.py`를 기준으로 삼는다. 승인함 화면의 오래된 상태 표시와 클라이언트 직접 요청도 각각 확인한다. [비교 시험](../tests/test_analysis_compare.py) · [ACL 시험](../tests/test_proposal_evidence_acl.py) · [PDF 시험](../tests/test_pdf_execution.py) · [복구 시험](../tests/test_execution_recovery.py)

### 6.2 연구 및 제품 수용

정책 코드의 등급과 제품 효과를 따로 평가한다. 첫 연구 비교는 **기존 판정·원문만 제공**과 **판정·원문에 영향도와 권고를 함께 제공**으로 고정한다. 같은 입력과 근거를 제공하고, 권한 밖 출력·미래 근거 사용·차단 우회·중복 효과는 무관용 회귀로 기록한다. 독립 라벨이 준비되면 놓친 고위험 건수, 잘못된 보류, 보류율, 판단 시간, 설명이 확인한 근거 비율, 정량 영향 추정의 오류와 표본 범위를 측정한다. 권고를 제출하는 비율과 그중 오류의 관계를 함께 보고한다. 선택적 분류 연구는 보류와 커버리지 보고에 참고하되, 논문의 데이터·정확도·보장 수치를 옮겨 쓰지 않는다. [Geifman·El-Yaniv, NeurIPS 2017](https://papers.neurips.cc/paper_files/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html) · [평가 계약](decisions/ADR-002-EVALUATION-CONTRACT.md)

훈련·개발·홀드아웃의 문서 및 변경 유형 계열을 분리하고, 개발 자료로만 임계치를 선택한다. 독립 검토자와 적격 사례를 확보하기 전까지 효과는 **미측정**이다. 공식 T1 집합을 합성 스모크와 섞지 않으며, 장애 주입과 8개 스모크는 배선·불변조건 검증으로 기록한다. 측정에는 dataset/fixture hash, 모델·버전·프롬프트 또는 `해당 없음`, 하드웨어, 컨텍스트 예산, 가격, 코드 커밋과 정책 버전을 남긴다. [Task Board의 연구 게이트](TASK_BOARD.md) · [현행 EIE 대조군](architecture/EIE_CONTRACT.md#6-실험용-대조군-실제-개발-구현-이후)

### 6.3 설계 기준선 확인

기준 커밋 `8704622`의 GitHub Actions에서 Linux·Windows·컨테이너 작업의 성공을 확인했다. 2026-12-07 로컬 임시 DB에서 `python scripts/smoke_demo.py`의 독립 승인·응답 유실·영수증 복구와 `python scripts/eval_smoke.py`의 합성 8개 사례가 통과했다. 이 결과는 현재 구현의 기준선이다. 위 표의 v2 시나리오는 구현 단계의 수용 기준이다. [기준 커밋 CI 실행](https://github.com/KIMJINWOO0548/OpsPilot/actions/runs/46837928054)

같은 커밋의 로컬 `python -m pytest -q` 재실행은 완료 전에 중단했다. 전체 회귀의 기준선은 위 CI 실행이다.

## 7. Phase 1~3 구현 순서와 통과 기준

아래 순서는 문서에 제안한 구현 게이트다. 각 Phase에서 기존 `local-contract-and-g2-ci` 전체가 통과해야 한다. 권한, 승인 전 대상 쓰기 또는 중복 효과 회귀는 다음 Phase 진행을 중단한다.

| 순서 | 구현 범위 | 통과 기준 | 주요 리스크와 대응 |
| --- | --- | --- | --- |
| **Phase 1 · 읽기 전용 영향도** | `CONFIG` 한 종류를 `ChangeSpec` → snapshot → API → React 영향 패널까지 연결한다. 이어 `SQL`·`PERMISSION`, 의존 graph와 실행 이력을 등록된 연산으로 확장한다. | `DR-01`~`DR-03`, `RX-02`. 승인 전 대상·기존 mock 작업 쓰기 0건. 세 요청 종류의 결정적 결과와 `UNKNOWN` 사례를 CLI/API에서 재현한다. | 숨은 의존·ACL 누수·과거 근거 오염. ACL 선필터, revision 고정, 예산 초과 보류, 비인가 snapshot 쌍 차분 검사. |
| **Phase 2 · 권고와 독립 승인** | 위험 정책 버전, 핵심 근거와 권고, 서버 승인 가드, 고위험 항목 확인, 검토 인계·변경 재검증을 추가한다. 조건부 결정 기록을 제공하고 적용은 Phase 3에서 연다. | `RG-01`·`RG-02` 및 Phase 1 회귀. 저·중·고 위험 및 하드 차단이 정상·비인가 API 요청에서 일치한다. 체크리스트·권한·조건이 바뀐 오래된 승인은 효과 0건. | 자동화 과신, 확인 피로, 오래된 권고 재사용. 권고·승인 분리, 최대 3개 인용, 강제 검토 대상 제한과 버전 결합. |
| **Phase 3 · mock 카나리와 원복** | 같은 격리 SQLite의 outbox·워커, 제한된 카나리 적용·관측, 조건부 원복·조정, JSON/PDF 영수증을 순서대로 연결한다. | `CN-01`~`CN-05`, `RX-01`·`RX-02` 및 이전 회귀. 적용·원복마다 논리 효과 한 건 이하, 정상 양성 사례 각 한 건. 경합·응답 유실·재시작·복원에서 기존 영수증을 복구하고 전체 CI가 통과한다. | 중복, 잘못된 자동 원복, 불완전한 증빙. 키 유일성·조건부 revision·리스 세대, 미확인 조정, 저장 바이트 검증, 허용된 모의 대상만 실행. |

### 남는 리스크 표

| 리스크 | 실패 신호 | 우선 대응과 게이트 |
| --- | --- | --- |
| R1 · 중복 연구 | 단순 시간 필터나 일반 NLI와 차이가 입증되지 않음 | v2를 제품 가설로 기록하고 연구 실험을 따로 수행한다. 복잡한 EIE 증분은 대조군 대비 이점으로 결정한다. |
| R2 · 범위 확대와 숨은 의존 | 안전하다고 분류한 변경에 확인되지 않은 대상이 존재 | 대상 범위를 제한하고 실제 영향의 품질이 확인되기 전에는 운영 어댑터를 열지 않는다. Phase 1 보류 검사. |
| R3 · ACL·시간 누수 | 비인가 자료나 이후 정정으로 과거 count, 등급, 문서 출력이 변함 | 읽기·집계·내보내기마다 범위를 선검사한다. Phase 1에서 새 출력 경로를 차단하고 세 Phase에서 회귀 검사한다. |
| R4 · 보류의 정확도와 사용성 | 높은 보류율 또는 고위험 오승인과 근거 확인 시간이 증가 | 독립 라벨과 커버리지·처리 시간을 함께 기록한다. 등급 경계를 바꿀 필요가 생기면 정책을 버전 관리하고 다시 검증한다. Phase 2 수용 항목. |
| 부분 적용과 오래된 원복 | 응답 유실 뒤 중복 효과, 최신 revision 덮어쓰기, 복구 증빙 누락 | 원복 조건을 결합하고 `UNKNOWN`에서 조회 우선, 보호 대상 drift에서 멈춘다. Phase 3에서 프로세스 장애 주입을 통과한다. |
| R5 · 벤치마크 적합성 | 합성 시나리오 통과를 공식 벤치마크 또는 운영 배포 수용으로 간주 | 실자료 및 독립 평가 전 지표를 미측정으로 표시한다. 임시 SQLite 검증과 G0/G1·외부 운영 수용을 식별 가능한 기록으로 남긴다. |

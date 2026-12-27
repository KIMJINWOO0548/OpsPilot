# 위협 모델과 릴리스 조건

## 2026-12-27 코파일럿 v2 검토와 원복

| 위험 | 적용한 통제와 확인 방법 | 남은 한계 |
| --- | --- | --- |
| 검색 결과나 다음 페이지에서 열람할 수 없는 요청이 드러남 | 현재 사용자와 대상 권한을 먼저 확인한다. 검색어는 POST 본문으로 받고 앞 페이지의 범위·버전을 재검사한다. [목록 검사](../../tests/test_copilot_queue.py) | 검색어가 요청 본문에 있으므로 진단 로그에 본문을 남기지 않는다. 조회 시간의 차이까지 제거하지 않았다. |
| 인계 전 열어 둔 화면이 새 담당자의 확인을 지움 | 배정된 요청의 계산 시작과 저장에 작성자 또는 현재 담당자 권한을 요구한다. 검토 버전과 계정 세대도 검사한다. [담당자 검사](../../tests/test_copilot_assigned_calculation.py) | 작성자는 여전히 재계산할 수 있다. 새 계산은 이전 확인을 무효화한다. |
| 확인하지 않은 조건으로 승인하거나 역할 변경 뒤 이전 사유를 읽음 | 고위험 승인 시 최종 여섯 값을 비교한다. 과거 검토 사유와 승인 조건에는 배정과 열람 범위를 다시 확인한다. [조건](../../tests/test_copilot_rollback_confirmation.py) · [이력](../../tests/test_copilot_review_history.py) | 화면에서 사람이 실제로 문서를 이해했는지는 검증할 수 없다. |
| 충돌 인용의 접근권한이 회수되거나 PDF가 다른 영수증으로 바뀜 | 원문·JSON·PDF·캐시 재사용에 현재 권한과 증빙을 검사한다. 새 PDF는 영수증 ID와 공개 JSON, 파일 체크섬을 묶어 검증한다. [인용](../../tests/test_copilot_conflict_receipt.py) · [파일](../../tests/test_copilot_report_binding.py) | 이미 내려받은 사본은 회수할 수 없다. 로컬 DB 전체에 쓰기 가능한 관리자와 독립된 신뢰 저장소가 없다. |
| 워커 중단 또는 이전 버전 혼용으로 원복·보고서 저장이 지연됨 | 완료 시각은 적용과 원복 증빙을 확인한 뒤 표시한다. [중단 시나리오](../../tests/test_copilot_worker.py) · [교체 순서](../DEPLOYMENT.md#기존-합성-작업공간-갱신) | 워커 없이 TTL 도달만으로 대상이 원복되지 않는다. 이전 버전 API는 새 충돌 인용을 안전하게 다룰 수 없다. |

## 로컬 실행의 신뢰 경계

2026-12-07 코파일럿 v2가 명시적으로 준비한 loopback 합성 작업공간에서 실행된다. 대상 효과는 제어 원장과 같은 SQLite의 합성 테이블에 저장한다. 별도 로컬 워커가 시작 의도를 받아 조건과 대상 revision을 확인한다. 복원은 이전 작업공간 세대를 폐기하고 미확정 실행을 격리한다. 보고서 열람에는 현재 사용자·근거 ACL을 재적용한다. 운영 데이터·실권한·외부 서비스에 대한 효과와 분산 복구는 별도 설계 범위다. [v2 설계](../OPSPILOT_COPILOT_V2_DESIGN.md)

2026-11-02: 제안 상세·승인·최초 실행이 저장 작성자의 문서 ACL을 재사용하던 결함을 임시 DB로 재현하고 현재 principal의 SQL 선필터·최신 근거 재검증으로 수정했다. fingerprint·독립 승인·기존 영수증 복구는 유지한다. [새8개/전체167개 검증과 한계](REVIEWER_EVIDENCE_ACL_2026-11-02.md). 운영 전체 보안 보증·공개 배포 수용은 아니다.

## 현 구현의 명시적인 보안 결함 (회피하지 말 것)
1. **서버 계정 인증:** PBKDF2 password hash·opaque session hash·HttpOnly/SameSite cookie·CSRF·8시간 만료·logout·로그인 시도 제한·계정 비활성화·세션 폐기 CLI를 구현했다. JSON actor 대신 서버 users의 principal을 사용한다. OIDC/SSO·암호 변경/재활성화·MFA·분산 rate limit·독립 침투 검증은 없다.
2. **SQLite 데모:** 스토어와 모의 업무 API가 같은 DB/프로세스에 있음. 진정한 외부 네트워크 응답 유실과 distributed saga/outbox 테스트 없음.
3. **DB 선필터:** 신뢰된 합성 fixture를 최초 수집한 뒤 evidence/ACL table의 tenant/team/role·known_as_of를 SQL bound parameter로 필터하고 허용된 원문만 ranking/EIE에 보낸다. SQLite는 DB 사용자별 RLS가 없으므로 DB 파일 관리자에 대한 격리는 아니다. 대용량 인덱스·실원본 수집은 없다.
4. **객체 권한:** proposal 목록/상세/감사/decision/execute/reconcile은 tenant/team 및 소유자/approver 범위를 검사한다. 범위 밖 객체는 없는 객체와 같이 404다. 독립 승인·원 승인자의 실행·멱등성·복구는 정책/DB가 결정한다.
5. **시간 경계:** 사용자가 제출한 `known_as_of`를 통한 historical replay는 read-only로 제한했지만 실제 서비스 전 clock trust, DB recorded_at, source lifecycle 검증 필요.
6. **문서 인젝션 시연의 한계:** 현재 LLM이 없으므로 프롬프트 인젝션에 대한 회복력을 검증했다고 말하면 안 됨.

## 공개 사용을 위한 선행 필수 요건
- 기업 IdP/OIDC 연동 필요성·전체 계정 수명주기 확정. 서버 유도 actor·비활성화·세션 폐기는 로컬 구현이며 외부 보안 인증은 아님.
- 최소 권한 DB 계정 및 tenant-scoped SQL, 문서 ACL prefilter + 재검증
- Postgres 트랜잭션/outbox, 별도 mock remote write 서버 및 receipt endpoint, 장애 주입
- Rate-limit, audit append-only, redaction, SSRF 및 tool allowlist, 보안 리뷰
- Container/image scanning, 종속성 lockfile/라이선스 점검, `.env` 관리
- 403·404 응답에서 비인가 객체 존재 여부 유추 방지와 API 로그 비밀 제거
- 실데이터 없이도 end-to-end 안전 경계 재현한 테스트 통과

**릴리스 차단:** 외부 포트 공개, 실제 시스템 write, 권한 없는 데이터 노출, 미승인 write, 외부 부작용 중복이 발생할 수 있는 경우.

## 이번 리뷰에서 수정한 경계

- 인증된 타 조직 사용자에게 고정 시나리오 자산 ID를 반환하던 경로를 DB 허용 자산만 반환하도록 변경했다.
- 외부 조직의 쓰기 API가 403/404 차이로 초안 존재를 노출하던 경로에 객체 조회 정책을 먼저 적용했다.
- `q` 1001자가 내부 ValueError/500이 되던 입력에 API 길이 제한/422를 적용했다.
- request/fingerprint를 유지한 채 저장된 action만 바꿔 승인·실행할 수 있던 계약 위반을 재현했다. 승인/실행에서 저장 action과 재평가 조치를 비교하고 변조 시 EXPIRED/409, mock 작업 0건으로 차단한다. 이는 DB 관리자 공격 전체를 방어하는 서명 체계라는 주장이 아니다. hash는 서버 비밀키 전자서명이 아니며 DB 전체를 함께 변조할 권한에는 별도 신뢰 경계가 필요하다.

HTTPS ingress·정확한 proxy/host 설정·요청 크기 제한·비밀 로그 마스킹·일관된 DB backup/restore는 [배포 안내](../DEPLOYMENT.md)를 따른다. 인증정보는 `.local`/환경 변수에만 두고 이미지/문서에 포함하지 않는다. 감사 table은 append-only DB 권한이나 외부 불변 저장소로 강제하지 않았으며 관리자가 수정할 수 있다.

## 회수·복구 경계 (ADR-004)

2026-11-16: [ADR-005](../decisions/ADR-005-DRAFT-HANDOVER.md)가 아래 복원 설명을 대체한다. 지원 복원은 모든 계정을 비활성화하고 기존 승인에 대한 최초 실행을 격리한다. 승인/인계/취소/실행/조정은 SQLite 쓰기 잠금 아래 세션과 역할을 재검증한다.

비활성화와 세션 삭제는 같은 쓰기 트랜잭션이다. 로그인 해시 계산 중 회수되는 race는 세션 세대 번호를 발행 직전 재검증해 차단한다. 폐기는 기존 세션을 거부하되 정상 새 로그인은 허용하고, disable은 새 로그인도 막는다. 이미 시작된 HTTP 요청을 취소하는 보장은 없다. 모든 검증은 임시 계정/DB에서 수행했고 실제 로컬 검증 계정을 비활성화하지 않았다.

백업은 읽기 전용 원본+SQLite backup API, 무결성·필수 table 확인, 새 목적지 원자 게시를 사용한다. 복원은 기존 DB를 덮어쓰지 않고 세션을 제거한다. 모든 계정을 비활성화하고 대기 초안은 만료, 기존 승인은 UNKNOWN_RECONCILE로 격리한다. 원본·영수증·감사를 보존한다. 저장 파일 수동 교체는 이 격리를 적용하지 않으므로 지원하지 않는다. 백업 이후 실행 여부와 계정 최신 상태는 복원 파일만으로는 입증할 수 없다.

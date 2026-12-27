# OpsPilot-X

**OpsPilot-X는 운영팀이 변경 요청의 근거를 확인하고, 적용할 범위와 시간을 결정하는 AI 거버넌스 콘솔입니다.** 코파일럿은 변경 영향과 위험 등급, 권고 사유를 보여 줍니다. 승인 여부는 요청자와 다른 검토자가 결정합니다.

[36초 시연 MP4](docs/portfolio/opspilot-web-demo.mp4) · [데스크톱 미리보기](docs/portfolio/opspilot-web-preview.png) · [모바일 미리보기](docs/portfolio/opspilot-web-preview-mobile.png) · [실행하기](#실행하기) · [Windows 다운로드](https://github.com/KIMJINWOO0548/OpsPilot/releases/latest)

[![운영 코파일럿에서 세 시점의 점검 규정을 비교하고 별도의 임시 권한 요청을 승인한 뒤 자동 원복과 영수증을 확인하는 합성 시연](docs/portfolio/opspilot-web-demo.gif)](docs/PORTFOLIO_DEMO.md)

*Stageshow 합성 시연입니다. 첫 요청에서는 뒤늦게 기록된 규정 정정을 확인합니다. 두 번째 요청에서는 임시 읽기 권한의 원복 기준을 60초에서 30초로 줄이고 다시 확인합니다. 영상 속 워커는 적용 후 32초에 권한을 회수합니다. 대기 시간은 압축했습니다.*

## 운영 코파일럿 v2

승인자는 [검토 화면](docs/portfolio/copilot-review.png)에서 **요청 요약 → 근거 문서 → 위험도** 순으로 확인합니다. 변경 전후 값을 대조하고 문서 버전을 눌러 원문을 엽니다. 인용이 없는 항목에는 **근거 없음** 배지가 표시됩니다. 감사 로그에는 요청 등록, 영향도 계산과 열람 가능한 검토 이력이 최신순으로 나타납니다.

승인과 반려 버튼은 화면 하단에 고정됩니다. 반려하려면 사유를 입력하고 기록을 확정합니다. 고위험 변경은 필수 확인을 모두 마쳐야 조건부 승인이 열립니다.

| 검토할 질문 | 콘솔에서 확인할 내용 |
| --- | --- |
| 요청 이후 규정이 바뀌었나요? | [세 시점의 판정과 인용 원문](docs/design/POLICY_TRACE.md)을 대조해 뒤늦게 기록된 정정과 이후 발효된 지침을 구분합니다. |
| 무엇이 바뀌나요? | 변경 전후 값, 최근 실행 이력과 [의존 작업까지 이어지는 경로](docs/portfolio/copilot-dependencies.png)를 확인합니다. 같은 값을 다시 적용하는 요청은 보류합니다. |
| 누가 검토를 이어가나요? | **내 담당**에서 [인계 사유와 회수한 승인](docs/portfolio/copilot-handover.png)을 확인합니다. 인계된 요청의 영향도는 작성자와 현재 담당자만 다시 계산할 수 있습니다. |
| 조건을 바꾸면 어떻게 되나요? | [고위험 요청](docs/portfolio/copilot-review.png)은 세 항목을 모두 확인해야 승인할 수 있습니다. [원복 조건](docs/portfolio/copilot-narrow.png)을 바꾸면 해당 확인만 풀립니다. |
| 실제로 원복됐나요? | 워커가 처리한 [완료 시각과 실제 적용 시간](docs/portfolio/copilot-rollback.png)을 확인합니다. 충돌 관측 당시 인용이 기록돼 있고 지금도 열람할 수 있다면 [원문](docs/portfolio/copilot-conflict.png)과 JSON·PDF를 대조할 수 있습니다. |

**v2는 별도 SQLite 파일을 사용하는 로컬 합성 환경에서만 실행합니다.** 승인자가 같은 세션에서 **카나리 시작**을 눌러야 워커가 모의 대상에 적용합니다. 워커를 멈추면 기한이 지나도 원복이 늦어집니다. [합성 작업공간 준비](docs/DEPLOYMENT.md#로컬-코파일럿-합성-작업공간) · [실제 화면과 시연 순서](docs/PORTFOLIO_DEMO.md) · [Stageshow 재생 및 제작](web/demo/REHEARSAL.md)

## 기본 콘솔 v1

기본 실행은 v1입니다. 권한과 시점에 맞는 자료를 조사하고 승인 요청을 작성합니다. 검토자는 원문과 규정 변경 줄을 확인하고, 근거가 충돌하면 승인할 수 없습니다. 승인 후에는 PDF와 영수증을 받습니다. 응답이 끊겨도 기존 영수증으로 결과를 복구합니다.

[로그인](docs/portfolio/console-login.png) · [근거 조사](docs/portfolio/console-investigation.png) · [승인함 시연](docs/portfolio/opspilot-approval-demo.gif) · [합성 승인 PDF](docs/portfolio/approved-report-sample.pdf) · [근거 검증 계약](docs/architecture/EIE_CONTRACT.md)

## 실행하기

| 경로 | 시작 방법 |
| --- | --- |
| Windows 앱 | Windows x64 포터블 ZIP을 새 폴더에 풀고 `OpsPilot-X.cmd`를 실행합니다. 합성 데모 계정은 첫 실행에서 만들어지며 명령 창에 계정 파일 위치가 표시됩니다. [15초 시연](docs/portfolio/opspilot-windows-demo.gif) · [운영 안내](desktop/portfolio/README.ko.md) · [번들 만들기](desktop/flutter/README.md) |
| 소스에서 즉시 확인 | Python 3.12로 가상 환경을 만들고 아래 스모크를 실행합니다. 합성 요청 → 독립 승인 → 응답 유실 → 영수증 복구를 외부 API 키나 모델 다운로드 없이 확인합니다. |
| 브라우저 콘솔 | FastAPI·React를 함께 실행합니다. 개발용 데모와 Docker 실행 절차가 있습니다. [실행 가이드](docs/DEPLOYMENT.md) |

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c requirements-runtime.lock -e ".[dev]"
.\.venv\Scripts\python.exe scripts\smoke_demo.py
```

## 어떻게 동작하나요?

```text
세션·조직·팀 → SQLite 문서 권한과 관측 시점 선필터
              → EIE 유효 기간·충돌 판정 → BM25 + 임베딩 → 인용 검증
              → 독립 승인 → PDF + 영수증 → 응답 유실 복구
```

FastAPI가 권한, 문서 버전, 승인 상태를 결정합니다. Flutter Windows 작업대와 React 콘솔은 같은 API를 사용합니다. 로컬 Qwen은 판정을 통과한 근거에서 인용을 제안합니다. 문서 원문과 위치를 대조한 뒤 요청에 연결합니다. [Hybrid RAG 설계](docs/decisions/ADR-006-LOCAL-HYBRID-DRAFTS.md) · [승인과 인계](docs/decisions/ADR-005-DRAFT-HANDOVER.md)

## 로컬 모델로 비교한 합성 정책 40건

| 측정 항목 | 단순 RAG | OpsPilot |
| --- | ---: | ---: |
| 권한 밖 자료가 응답에 포함 | 7/8 | 0/8 |
| 시간이나 대체 관계가 맞지 않는 근거 사용 | 8/14 | 0/14 |
| 충돌하는 SOP에서 초안 차단 | 0/6 | 6/6 |
| 적격 사례에서 정답과 근거가 일치한 초안 | 15/23 | 23/23 |

개발 24건과 문서 계열을 분리한 홀드아웃 16건의 합성 예비 실험입니다. 실험 조건, 사례별 출력과 한계를 공개합니다. [결과](evaluation/pilot40-results.ko.md) · [사례별 데이터](evaluation/pilot40-results.json) · [재실행](evaluation/pilot40.ko.md)

실제 Windows 승인함에서 31건 중 승인 원문을 열고, 검토 인계 후 같은 영수증과 PDF를 복구했습니다. [시연과 검증 범위](docs/PORTFOLIO_DEMO.md)

이 버전의 배포 대상은 Windows 단일 PC의 관리형 작업공간과 로컬 데모입니다. 공용 서버 운영, 사내 SSO, 다중 사용자 부하, 공식 외부 벤치마크는 별도의 검증 범위입니다. [운영·보안 조건](docs/safety/THREAT_MODEL.md)

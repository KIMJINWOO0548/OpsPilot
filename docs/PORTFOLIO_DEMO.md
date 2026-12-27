# OpsPilot-X 시연

## 운영 코파일럿 v2

요청 당시의 판단이 지금도 유효할까요? 첫 요청에서는 정정된 점검 지침을 읽고 보류 권고를 확인합니다. 두 번째 요청에서는 읽기 권한을 얼마나 오래 허용할지 정하고 원복 증빙을 확인합니다.

[![점검 지침의 정정 원문과 보류 권고. 클릭하면 MP4를 엽니다.](portfolio/opspilot-web-preview.png)](portfolio/opspilot-web-demo.mp4)

[36초 MP4](portfolio/opspilot-web-demo.mp4) · [반복 재생 GIF](portfolio/opspilot-web-demo.gif) · [모바일 미리보기](portfolio/opspilot-web-preview-mobile.png) · [Stageshow 소스와 재생 방법](../web/demo/REHEARSAL.md)

| 장면 | 검토자가 확인할 내용 | 실제 콘솔 |
| --- | --- | --- |
| 시점 비교 | 09시에 알 수 있던 지침은 센서 진단 우선입니다. 09시 12분에 기록된 정정을 반영하면 같은 09시의 지침은 수동 점검입니다. 09시 30분에는 현장 점검이 우선입니다. | [원문 발췌](portfolio/copilot-trace.png) · [모바일](portfolio/copilot-trace-mobile.png) |
| 승인 검토 | 읽기 권한 요청에서 세 항목을 확인합니다. 원복 기준을 60초에서 30초로 줄이면 확인 수가 3개에서 2개로 바뀝니다. 새 조건을 확인해야 승인할 수 있습니다. | [고위험 검토](portfolio/copilot-review.png) · [30초 설정](portfolio/copilot-narrow.png) |
| 모의 실행 | 승인 뒤에도 권한은 그대로입니다. 승인한 검토자가 **카나리 시작**을 누르면 워커가 모의 대상에 적용합니다. | [직접 실행하기](DEPLOYMENT.md#원복-판정-확인) |
| 원복 증빙 | 09시 45분 30초에 원복 조건을 충족해도 워커가 처리하기 전까지는 읽기 권한이 남습니다. 32초에 원복을 마친 뒤 JSON과 PDF를 확인합니다. | [원복 판정 근거](portfolio/copilot-rollback.png) |

영상은 Stageshow의 가상 시계와 커서로 구성했습니다. 시각과 식별자는 설명용이며 대기 시간을 압축했습니다. 영상 재생 중에는 서버 요청이나 파일 저장이 없습니다. 표에 연결된 화면은 별도 SQLite 작업공간에서 실제 콘솔을 실행한 결과입니다. 실행마다 처리 시각과 영수증이 달라집니다.

영상에서는 원복 기준 60초, 집계 구간 10초로 시작합니다. 실제 콘솔의 기본값은 각각 600초와 60초입니다. 30초 조건을 재현하려면 집계 구간도 10초로 줄이고 [실행 안내](DEPLOYMENT.md#원복-판정-확인)에 따라 오류율 임계치를 비워 두세요. SOP-A103은 점검 순서를 정하는 규정입니다. 읽기 권한의 대상과 변경 전후 값은 **변경 영향도**에서 따로 확인합니다.

### 직접 이어서 검토하기

먼저 [고위험 검토 화면](portfolio/copilot-review.png)을 열어 10초 동안 변경 내용, 근거 문서와 버전, 위험 등급을 찾아보세요. 다음으로 어떤 조건을 확인해야 하단의 승인 버튼이 열리는지 설명해 보세요. 10초는 첫 판단에 필요한 정보를 찾는 목표입니다. 실제 검토자의 판단 시간은 측정하지 않았습니다. 원문 확인과 승인에는 시간 제한을 두지 않습니다.

1. [알림 간격의 영향 경로](portfolio/copilot-dependencies.png)에서 30분을 20분으로 줄일 때 모니터링 작업과 알림 작업이 어떻게 연결되는지 확인합니다.
2. [담당 인계](portfolio/copilot-handover.png)에서 **내 담당**을 선택하고 승인 회수 표시와 인계 사유를 확인합니다. 이전 담당자가 승인한 조건은 참고용입니다.
3. [충돌 원문](portfolio/copilot-conflict.png)에서 원복을 촉발한 구간과 당시의 규정 버전을 대조합니다. 승인 시점에 열었던 원문과 원복 시점의 원문은 다를 수 있습니다.

[시점 비교의 의미](design/POLICY_TRACE.md) · [검토 권한과 이력](design/COPILOT_REVIEW_CONTINUITY.md) · [세 가지 Chrome 시나리오](design/COPILOT_DECISION_EVIDENCE.md#브라우저-재현)

## 웹 승인함 v1

[16초 승인함 시연](portfolio/opspilot-approval-demo.gif) · [로그인](portfolio/console-login.png) · [근거 조사](portfolio/console-investigation.png) · [브라우저 실행 가이드](DEPLOYMENT.md)

1. **인용 원문 확인.** A-201의 검증된 인용을 누르면 상세 검증 탭이 이력에서 원문으로 바뀌고 인용 구문이 강조됩니다.
2. **규정 충돌 확인.** A-202의 승인 버튼이 잠긴 상태에서 두 관측 시점 사이에 삭제되거나 추가된 규정 줄을 확인합니다.
3. **승인 증빙 발급.** 독립 검토자 계정으로 A-201을 승인하고, 영수증의 SHA-256을 확인한 뒤 PDF를 내보내는 흐름을 보여줍니다. 별도 로컬 검증에서 실제로 내려받은 PDF의 해시가 화면에 표시된 값과 일치했습니다.

## Windows 포터블 앱

![OpsPilot-X Windows 15초 시연. SOP 원문 확인, 독립 승인, 앱 재시작 후 영수증 복구, 한글 PDF 저장 순서](portfolio/opspilot-windows-demo.gif)

### 90초 진행 순서

합성 규정과 별도 작성자·검토자 계정으로 시연합니다. Windows에서 `OpsPilot-X.cmd`를 실행하면 데모 계정 파일 위치가 표시됩니다. 운영용 작업공간 설정은 별도 안내를 따릅니다. [Windows 실행 안내](../desktop/portfolio/README.ko.md)

| 시간 | 화면에서 확인할 것 |
| --- | --- |
| 00–16초 | 작성자로 A-103의 근거를 열어 SOP v1의 필터 교체와 v2의 센서 진단을 비교합니다. |
| 16–31초 | A-104에서 업무 적용 시점을 고정하고 관측 시점을 바꿉니다. A-105의 상충하는 SOP에서는 조치 요청이 차단됩니다. |
| 31–49초 | A-103의 현재 근거로 승인 요청을 보냅니다. 작성자로는 자신의 요청을 승인할 수 없습니다. |
| 49–64초 | 독립 검토자로 로그인합니다. 요청 당시 원문과 현재 근거를 검토하고 승인합니다. 응답 유실 시연을 선택합니다. |
| 64–90초 | **실행 결과 확인**으로 기존 영수증을 조회합니다. PDF를 저장하고 승인 근거, 출처 버전과 영수증을 대조합니다. |

[Windows 승인 화면](portfolio/windows-review.png) · [한글 조치와 출처 위치가 포함된 합성 승인 PDF](portfolio/approved-report-sample.pdf)

모델 없이 서버 흐름을 확인할 때는 `python scripts/smoke_demo.py`를 실행합니다. 로컬 Qwen 두 모델에서 원문 인용까지 확인하려면 `python -m scripts.portfolio_demo --output <새-폴더> --embedding-port <임베딩-포트> --chat-port <생성-포트>`를 실행합니다. 포트는 실행 중인 로컬 모델 서버에 맞춥니다. [모델 준비·재실행 절차](../evaluation/pilot40.ko.md)

### Windows 검증 범위

- Windows x64 포터블 번들에서 합성 문서 31건을 사용했습니다. 대체 검토자가 입력한 인계 사유가 감사에 남았고, 응답 유실 후 같은 영수증을 열었습니다. 재시작 전후 PDF 두 파일의 SHA-256이 일치했습니다.
- 소스 검사와 Windows x64 빌드를 통과했습니다. Windows 전체 pytest는 294건 통과, 4건 건너뜀, 소켓 초기화 `WinError 10014`로 실패 14건과 오류 5건을 기록했습니다. 실패·오류 19건은 별도 재실행에서 모두 통과했습니다.
- 새 합성 승인 PDF의 한글 조치명과 출처 위치를 Poppler에서 렌더링하고 독립 파서로 텍스트를 대조했습니다. 앱 재시작과 재시도 후에도 영수증과 PDF 바이트가 동일했습니다. 조직 공유 환경은 이번 로컬 검증 범위 밖입니다.

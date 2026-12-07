import {useEffect, useMemo, useRef, useState} from 'react';
import {formatTime} from './helpers';
import {ReviewIcon} from './review-icons';
import {
  CopilotApiError, copilotClient, createRequestScope, executionNeedsRefresh, retryableWrite,
  type CopilotDetail, type Execution, type Receipt, type ReceiptSummary, type WriteAttempt,
} from './copilot-api';

const states: Record<string, string> = {
  APPLY_QUEUED: '모의 적용 대기', APPLYING: '모의 적용 중', APPLY_UNKNOWN: '적용 영수증 조정 중',
  CANARY_ACTIVE: '카나리 활성', ROLLBACK_PENDING: '원복 대기', ROLLING_BACK: '원복 중',
  ROLLBACK_UNKNOWN: '원복 영수증 조정 중', ROLLED_BACK: '원복 완료', NEEDS_REVIEW: '추가 검토 필요', CANCELED: '실행 취소',
};
const reasons: Record<string, string> = {
  TTL_EXPIRED: '승인된 활성 시간이 지났습니다.', ERROR_THRESHOLD: '오류율이 승인 임계치를 초과했습니다.',
  CONFIRMED_CONFLICT: '승인 조건에 정의된 규정 충돌이 확인되었습니다.', OBSERVATION_TIMEOUT: '관측 마감까지 충분한 표본을 얻지 못했습니다.',
  RECEIPT_UNAVAILABLE: '저장된 효과 영수증을 대조할 수 없습니다.', VERIFY_OPERATION_RECEIPT: '기존 효과의 영수증을 대조하고 있습니다.',
  APPLICATION_PROOF_MISSING: '적용 증빙을 확인할 수 없어 원복을 보류했습니다.',
  APPLICATION_PROOF_UNVERIFIED: '적용 증빙을 검증할 수 없어 원복을 보류했습니다.',
  TARGET_DRIFT: '대상 버전이 바뀌어 추가 검토가 필요합니다.',
};

function receiptTitle(kind: ReceiptSummary['kind']) {
  return kind === 'APPLY' ? '적용 영수증' : '원복 영수증';
}

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 3000);
}

type Props = {
  detail: CopilotDetail;
  client: ReturnType<typeof copilotClient>;
  busy: boolean;
  onRefreshDetail: (id: string) => void;
  onAccessLost: (error: CopilotApiError) => void;
};

export function CopilotExecution({detail, client, busy, onRefreshDetail, onAccessLost}: Props) {
  const [execution, setExecution] = useState<Execution | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [starting, setStarting] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const scope = useMemo(createRequestScope, []);
  const startAttempt = useRef<WriteAttempt | null>(null);
  const accessLost = useRef(onAccessLost);
  const refreshDetail = useRef(onRefreshDetail);
  const lastState = useRef<string | null>(null);
  const executionId = detail.executionId ?? execution?.executionId;
  const canStart = !executionId && detail.allowedActions.includes('START_EXECUTION');

  useEffect(() => {
    accessLost.current = onAccessLost;
    refreshDetail.current = onRefreshDetail;
  }, [onAccessLost, onRefreshDetail]);
  useEffect(() => () => scope.reset(), [scope]);

  function report(cause: unknown) {
    if (cause instanceof CopilotApiError) {
      if ([401, 403, 404].includes(cause.status)) {
        scope.reset();
        setReceipt(null);
        setExecution(null);
        accessLost.current(cause);
      }
      setError(cause.message);
    } else setError('실행 상태와 연결을 확인한 뒤 다시 조회하세요.');
  }

  useEffect(() => {
    if (!executionId) return;
    let timer: number | undefined;
    let closed = false;
    async function load(id: string) {
      const request = scope.begin('execution');
      try {
        const next = await client.execution(id, request.signal);
        if (closed || !request.current() || next.executionId !== id || next.requestId !== detail.id) return;
        setExecution(old => old?.executionId === id && old.revision > next.revision ? old : next);
        if (lastState.current !== next.state) {
          lastState.current = next.state;
          refreshDetail.current(detail.id);
        }
        if (executionNeedsRefresh(next)) timer = window.setTimeout(() => void load(id), 2500);
      } catch (cause) { if (!closed && request.current()) report(cause); }
    }
    void load(executionId);
    return () => {
      closed = true;
      window.clearTimeout(timer);
      scope.cancel('execution');
    };
  }, [client, detail.id, executionId, refresh, scope]);

  async function start() {
    const approval = detail.approval;
    if (!canStart || !approval || starting || busy) return;
    const request = scope.begin('start');
    const attempt = retryableWrite(startAttempt.current, {id: detail.id, approvalDigest: approval.approvalDigest});
    startAttempt.current = attempt;
    setStarting(true);
    setNotice('');
    setError('');
    try {
      const next = await client.startExecution(detail.id, approval, attempt.key, request.signal);
      if (!request.current() || next.requestId !== detail.id || next.approvalId !== approval.id) return;
      startAttempt.current = null;
      setExecution(next);
      lastState.current = next.state;
      setNotice('로컬 카나리 시작 요청을 접수했습니다.');
      refreshDetail.current(detail.id);
    } catch (cause) {
      if (!request.current()) return;
      if (cause instanceof CopilotApiError && cause.status === 409) {
        startAttempt.current = null;
        refreshDetail.current(detail.id);
      }
      report(cause);
    } finally { if (request.current()) setStarting(false); }
  }

  async function openReceipt(summary: ReceiptSummary, download = false) {
    if (!executionId) return;
    const request = scope.begin('receipt');
    setError('');
    if (!download) setReceipt(null);
    try {
      const result = await client.receipt(executionId, summary.id, request.signal);
      if (!request.current() || result.executionId !== executionId || result.receiptId !== summary.id) return;
      if (download) {
        const output = new Blob([JSON.stringify(result, null, 2) + '\n'], {type: 'application/json'});
        saveBlob(output, `opspilot-receipt-${result.receiptId}.json`);
      } else setReceipt(result);
    } catch (cause) { if (request.current()) report(cause); }
  }

  async function downloadPdf(summary: ReceiptSummary) {
    if (!executionId || summary.reportStatus !== 'READY') return;
    const request = scope.begin('pdf');
    setError('');
    try {
      const blob = await client.receiptPdf(executionId, summary.id, request.signal);
      if (request.current()) saveBlob(blob, `opspilot-receipt-${summary.id}.pdf`);
    } catch (cause) { if (request.current()) report(cause); }
  }

  if (!executionId && !detail.approval && !error) return null;
  return <section className="copilot-card" aria-labelledby="copilot-execution-title">
    <header className="copilot-card-heading"><h2 id="copilot-execution-title">모의 카나리 실행</h2>
      {canStart && <button className="copilot-primary" type="button" disabled={busy || starting} onClick={() => void start()}>카나리 시작</button>}
      {executionId && <button className="copilot-quiet" type="button" onClick={() => {setError(''); setRefresh(value => value + 1);}}>실행 상태 조회</button>}
    </header>
    <div className="copilot-announcement" role="status">{notice}</div>
    {error && <p className="copilot-error" role="alert">{error}</p>}
    {!execution && <p className="copilot-note">{executionId ? '서버 실행 상태를 확인하고 있습니다.' : '독립 승인 이후 시작을 요청할 수 있습니다.'}</p>}
    {execution && <>
      <div className="copilot-execution-status" aria-live="polite"><strong>{states[execution.state] ?? execution.state}</strong>
        {execution.reason && <p className="copilot-note">{reasons[execution.reason] ?? execution.reason}</p>}
      </div>
      <dl className="copilot-clocks">
        <div><dt>요청 접수</dt><dd><time className="review-mono" dateTime={execution.createdAt}>{formatTime(execution.createdAt)} KST</time></dd></div>
        {execution.activatedAt && <div><dt>카나리 활성화</dt><dd><time className="review-mono" dateTime={execution.activatedAt}>{formatTime(execution.activatedAt)} KST</time></dd></div>}
        {execution.conditions && <div><dt>승인된 활성 TTL</dt><dd>{execution.conditions.activeTtlSeconds}초</dd></div>}
      </dl>
      {execution.receipts.length > 0 && <ul className="copilot-receipts" aria-label="감사 영수증">
        {execution.receipts.map(summary => <li key={summary.id}>
          <div><strong>{receiptTitle(summary.kind)}</strong><code className="review-mono">{summary.id}</code></div>
          <div className="copilot-receipt-actions">
            <button className="copilot-quiet" type="button" aria-label={`${receiptTitle(summary.kind)} JSON 보기`} onClick={() => void openReceipt(summary)}>JSON 보기</button>
            <button className="copilot-quiet" type="button" aria-label={`${receiptTitle(summary.kind)} JSON 받기`} onClick={() => void openReceipt(summary, true)}>JSON 받기</button>
            {summary.reportStatus === 'READY' ? <button className="copilot-quiet" type="button" aria-label={`${receiptTitle(summary.kind)} PDF 받기`} onClick={() => void downloadPdf(summary)}>
              <ReviewIcon name="download" size={15}/>PDF 받기</button> : <span className="copilot-note">{summary.reportStatus === 'FAILED' ? 'PDF 작성 실패' : 'PDF 준비 중'}</span>}
          </div>
        </li>)}
      </ul>}
      {receipt && execution.receipts.some(summary => summary.id === receipt.receiptId) && <div className="copilot-receipt-detail" aria-label={receiptTitle(receipt.kind)}>
        <div className="copilot-card-heading"><strong>{receiptTitle(receipt.kind)} 상세</strong><button type="button" className="copilot-quiet" onClick={() => {scope.cancel('receipt'); setReceipt(null);}}>영수증 닫기</button></div>
        <dl className="copilot-clocks"><div><dt>기록</dt><dd><time className="review-mono" dateTime={receipt.recordedAt}>{formatTime(receipt.recordedAt)} KST</time></dd></div>
          <div><dt>생성자</dt><dd>{receipt.actorRef}</dd></div><div><dt>대상 버전</dt><dd>{receipt.previousRevision} → {receipt.resultingRevision}</dd></div></dl>
        <p className="copilot-note">작업 입력 SHA-256 <code className="review-mono">{receipt.inputDigest}</code></p>
      </div>}
    </>}
  </section>;
}

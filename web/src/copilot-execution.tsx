import {useEffect, useMemo, useRef, useState} from 'react';
import {appliedDuration, approvalTime} from './copilot-conditions';
import {ReviewIcon} from './review-icons';
import {
  CopilotApiError, copilotClient, createRequestScope, executionNeedsRefresh, retryableWrite,
  type CanaryObservation, type ConflictEvidence, type CopilotDetail, type Execution, type Receipt, type ReceiptSummary,
  type Source, type SourcePin, type WriteAttempt,
} from './copilot-api';

const states: Record<string, string> = {
  APPLY_QUEUED: '모의 적용 대기', APPLYING: '모의 적용 중', APPLY_UNKNOWN: '적용 영수증 조정 중',
  CANARY_ACTIVE: '카나리 활성', ROLLBACK_PENDING: '원복 대기', ROLLING_BACK: '원복 중',
  ROLLBACK_UNKNOWN: '원복 영수증 조정 중', ROLLED_BACK: '원복 완료', NEEDS_REVIEW: '추가 검토 필요', CANCELED: '실행 취소',
};
const reasons: Record<string, string> = {
  TTL_EXPIRED: '승인된 활성 시간이 지났습니다.', ERROR_THRESHOLD: '오류율이 승인 임계치를 초과했습니다.',
  CONFIRMED_CONFLICT: '규정 충돌 건수가 승인한 임계치를 초과했습니다.', OBSERVATION_TIMEOUT: '관측 기한까지 필요한 작업 표본 또는 규정 판정을 확보하지 못했습니다.',
  RECEIPT_UNAVAILABLE: '저장된 효과 영수증을 대조할 수 없습니다.', VERIFY_OPERATION_RECEIPT: '기존 효과의 영수증을 대조하고 있습니다.',
  APPLICATION_PROOF_MISSING: '적용 증빙을 확인할 수 없어 원복을 보류했습니다.',
  APPLICATION_PROOF_UNVERIFIED: '적용 증빙을 검증할 수 없어 원복을 보류했습니다.',
  APPROVAL_STALE: '승인 기한이 지났거나 검토 기준이 달라졌습니다. 적용 전 승인 기록과 현재 대상을 대조하세요.',
  APPROVAL_MISSING: '실행에 연결된 승인 기록을 찾을 수 없습니다.',
  APPROVAL_UNAVAILABLE: '승인 기록을 검증할 수 없어 처리를 중단했습니다.',
  APPROVAL_MISMATCH: '승인 기록과 실행 대상이 일치하지 않습니다.',
  APPROVER_REVOKED: '승인자 자격이나 세션이 변경되어 적용을 중단했습니다.',
  ASSIGNED_REVIEW_REQUIRED: '담당자가 변경되었습니다. 인계 기록을 확인하세요.',
  REVIEW_REFRESH_REQUIRED: '현재 권한으로 기존 영향도를 검증할 수 없어 적용을 보류했습니다.',
  PERMISSION_REGRANT_BLOCKED: '회수한 권한을 다시 부여해야 하므로 자동 원복을 중단했습니다.',
  TARGET_DRIFT: '대상 버전이 바뀌어 추가 검토가 필요합니다.',
  ACTION_BINDING_MISMATCH: '실행 기록과 승인 조건이 일치하지 않아 처리를 중단했습니다.',
  TARGET_CANARY_LOCKED: '같은 대상의 실행이 겹쳐 중단했습니다. 두 실행의 영수증을 확인하세요.',
};

function Timestamp({value}: {value: string}) {
  return <time dateTime={value} className="review-mono">{approvalTime(value)} KST</time>;
}

function ObservationPanel({data, finished}: {data: CanaryObservation; finished: boolean}) {
  const policy = data.conditions;
  const errors = policy.errorThresholdBps;
  const conflicts = policy.conflictThreshold;
  const useMetrics = errors !== null || conflicts !== null;
  const missing = [
    errors !== null && !data.errorObserved && '최소 작업 표본',
    conflicts !== null && !data.conflictObserved && '규정 확인',
  ].filter(Boolean).join(' · ');
  return <section className="copilot-observation" aria-labelledby="copilot-observation-title">
    <h3 id="copilot-observation-title">{finished ? '원복 판정 근거' : '카나리 관측'}</h3>
    <p className="copilot-note"><Timestamp value={data.evaluatedAt}/> 기준</p>
    {!finished && data.reasons.length > 0 && <p className="copilot-notice" role="status">
      원복 조건을 충족했지만 원복이 끝나지 않았습니다. 이 상태가 지속되면 워커를 확인하세요.
    </p>}
    {data.reasons.slice(finished ? 1 : 0).map(reason => <p className="copilot-note" key={reason}>{reasons[reason] ?? reason}</p>)}
    <dl className="copilot-clocks">
      <div><dt>적용 기한 만료</dt><dd><Timestamp value={data.activeUntil}/></dd></div>
      {useMetrics && <div><dt>관측 기한</dt><dd><Timestamp value={data.observationDeadline}/></dd></div>}
    </dl>
    {useMetrics && <>
      <p className="copilot-note">{policy.observationWindowSeconds}초 단위 · 종료한 구간 {data.closedWindows}개
        {!data.observations && data.closedWindows > 0 && ` · 관측 기록이 있는 구간 ${data.windows.length + data.omittedWindows}개`}
        {data.omittedWindows > 0 && ` · 이전 기록 ${data.omittedWindows}개 생략`}</p>
      {data.observations ? <p className="copilot-notice">{data.observations === 'OBSERVATION_INVALID'
        ? '일부 관측 기록을 검증할 수 없어 구간별 수치를 표시하지 않습니다.'
        : '관측 한도를 초과해 수치를 확인할 수 없습니다.'}</p> :
        missing && <p className="copilot-notice">{missing} 미확인</p>}
      {data.windows.length > 0 && <table className="copilot-windows" aria-label="관측 구간별 원복 판정">
        <thead><tr><th scope="col">종료 시각 (KST)</th>
          {errors !== null && <th scope="col">오류 / 작업</th>}
          {conflicts !== null && <th scope="col">규정 충돌</th>}
        </tr></thead>
        <tbody>{data.windows.map(w => <tr key={w.start}>
          <th scope="row"><time dateTime={w.end} title={approvalTime(w.end)} className="review-mono">{approvalTime(w.end).slice(-8)}</time></th>
          {errors !== null && <td data-exceeded={w.errorExceeded}>
            {w.samples ? `${w.errors} / ${w.samples}` : '자료 없음'}
            <small>{w.errorExceeded ? '임계치 초과' : w.samples < policy.minimumSamples ? '표본 부족' : '기준 이내'}</small>
          </td>}
          {conflicts !== null && <td data-exceeded={w.conflictExceeded}>
            {w.supported + w.conflicts ? `${w.conflicts}건` : '자료 없음'}
            {w.conflictExceeded && <small>임계치 초과</small>}
            {w.supported > 0 && <small>근거 일치 {w.supported}건</small>}
          </td>}
        </tr>)}</tbody>
      </table>}
      <p className="copilot-note">{errors !== null && `오류율 ${errors / 100}% 초과 (최소 ${policy.minimumSamples}건) `}
        {conflicts !== null && `규정 충돌 ${conflicts + 1}건부터 원복`}</p>
    </>}
  </section>;
}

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

type ConflictProps = {
  client: Props['client'];
  executionId: string;
  receiptId: string;
  evidence: ConflictEvidence;
  onFailure: (cause: unknown) => void;
};

function ConflictSources({client, executionId, receiptId, evidence, onFailure}: ConflictProps) {
  const [source, setSource] = useState<Source | null>(null);
  const [pending, setPending] = useState(false);
  const scope = useMemo(createRequestScope, []);
  const heading = useRef<HTMLHeadingElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  useEffect(() => () => scope.reset(), [scope]);
  useEffect(() => { if (source) heading.current?.focus(); }, [source]);

  async function open(pin: SourcePin, button: HTMLButtonElement) {
    const request = scope.begin('conflict');
    opener.current = button;
    setPending(true);
    setSource(null);
    try {
      const result = await client.conflictSource(executionId, receiptId, pin, request.signal);
      if (request.current()) setSource(result);
    } catch (cause) {
      if (request.current()) onFailure(cause);
    } finally {
      if (request.current()) setPending(false);
    }
  }

  function close() {
    scope.cancel('conflict');
    setSource(null);
    setPending(false);
    opener.current?.focus();
  }

  return <section className="copilot-conflict" aria-labelledby="rollback-conflict-title" onKeyDown={event => {
    if ((source || pending) && event.key === 'Escape') { event.stopPropagation(); close(); }
  }}>
    <h3 id="rollback-conflict-title">충돌 임계치를 넘긴 관측</h3>
    <p>{evidence.reasonCode === 'PRECEDENCE_CYCLE' ?
      '규정의 대체 관계가 순환해 우선순위를 정할 수 없었습니다.' :
      '이 시점에 유효한 규정들이 서로 다른 조치를 요구했습니다.'}</p>
    <dl className="copilot-clocks">
      <div><dt>충돌 발생</dt><dd><Timestamp value={evidence.occurredAt}/></dd></div>
      <div><dt>기록 시점</dt><dd><Timestamp value={evidence.recordedAt}/></dd></div>
      <div><dt>집계 구간 종료</dt><dd><Timestamp value={evidence.windowEnd}/></dd></div>
    </dl>
    <p className="copilot-note">이 구간에서 {evidence.ordinal}번째 충돌을 판단할 때 인용한 규정입니다.</p>
    <div className="copilot-conflict-pins" aria-busy={pending}>
      {evidence.pins.map(pin => <button key={pin.pinId} type="button" className="copilot-quiet"
        aria-label={`충돌 원문 열기 ${pin.sourceId} v${pin.sourceVersion} ${pin.locator}`}
        aria-expanded={source?.pinId === pin.pinId}
        onClick={event => void open(pin, event.currentTarget)}>
        <ReviewIcon name="file" size={15}/>{pin.sourceId} · v{pin.sourceVersion}
      </button>)}
    </div>
    {pending && <p role="status">원문을 확인하고 있습니다.</p>}
    {source && <div className="copilot-conflict-source">
      <div className="copilot-card-heading">
        <h4 ref={heading} tabIndex={-1}>충돌 관측 원문</h4>
        <button className="copilot-quiet" type="button" onClick={close}>원문 닫기</button>
      </div>
      <div className="copilot-source-meta"><strong>{source.sourceId}</strong><span>v{source.sourceVersion} · {source.locator}</span></div>
      <blockquote className="copilot-source"><mark>{source.text}</mark></blockquote>
      <p className="copilot-note">SHA-256 <code className="review-mono">{source.checksum}</code></p>
    </div>}
  </section>;
}

export function CopilotExecution({detail, client, busy, onRefreshDetail, onAccessLost}: Props) {
  const [execution, setExecution] = useState<Execution | null>(null);
  const [receipt, setReceipt] = useState<(Receipt & {checksum: string}) | null>(null);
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
  const rollback = execution?.receipts.find(item => item.kind === 'ROLLBACK');
  const evidence = execution?.observation?.conflictEvidence;
  const duration = execution?.state === 'ROLLED_BACK' && appliedDuration(execution.activatedAt, execution.rolledBackAt);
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
          setNotice('');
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
      setNotice(next.state === 'APPLY_QUEUED' ? '로컬 카나리 시작 요청을 접수했습니다.' : '');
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
      const {receipt: result, bytes, checksum} = await client.receipt(executionId, summary.id, request.signal);
      if (!request.current() || result.executionId !== executionId || result.receiptId !== summary.id || result.kind !== summary.kind) return;
      if (download) {
        const output = new Blob([bytes], {type: 'application/json'});
        saveBlob(output, `opspilot-receipt-${result.receiptId}.json`);
      } else setReceipt({...result, checksum});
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
  return <section className="copilot-card copilot-execution" aria-labelledby="copilot-execution-title">
    <header className="copilot-card-heading"><h2 id="copilot-execution-title">모의 카나리 실행</h2>
      {canStart && <button className="copilot-primary" type="button" disabled={busy || starting} onClick={() => void start()}>카나리 시작</button>}
      {executionId && <button className="copilot-quiet" type="button" onClick={() => {setError(''); setRefresh(value => value + 1);}}>실행 상태 조회</button>}
    </header>
    <div className="copilot-announcement" role="status">{notice}</div>
    {error && <p className="copilot-error" role="alert">{error}</p>}
    {!execution && <p className="copilot-note">{executionId ? '서버 실행 상태를 확인하고 있습니다.' :
      canStart ? '‘카나리 시작’을 누르면 승인한 조건으로 모의 대상에만 적용합니다.' :
      detail.reasonCodes.includes('TARGET_CANARY_LOCKED') ? '같은 대상의 이전 실행 결과를 확인한 뒤 다시 검토하세요.' :
      '승인한 검토자의 기존 세션과 유효한 승인 기록이 있어야 시작할 수 있습니다.'}</p>}
    {execution && <>
      <div className="copilot-execution-status" aria-live="polite"><strong data-state={execution.state}>{states[execution.state] ?? execution.state}</strong>
        {execution.reason && <p className="copilot-note">{reasons[execution.reason] ?? execution.reason}</p>}
      </div>
      <dl className="copilot-clocks">
        <div><dt>요청 접수</dt><dd><Timestamp value={execution.createdAt}/></dd></div>
        {execution.activatedAt && <div><dt>카나리 활성화</dt><dd><Timestamp value={execution.activatedAt}/></dd></div>}
        {execution.rolledBackAt && <div><dt>원복 완료 시각</dt><dd><Timestamp value={execution.rolledBackAt}/></dd></div>}
        {duration && <div><dt>실제 적용 시간</dt><dd className="review-mono">{duration}</dd></div>}
      </dl>
      {execution.observation && <ObservationPanel data={execution.observation} finished={execution.state === 'ROLLED_BACK'}/>}
      {execution.state === 'ROLLED_BACK' && rollback && evidence &&
        <ConflictSources key={rollback.id} client={client} executionId={execution.executionId} receiptId={rollback.id}
          evidence={evidence} onFailure={report}/>}
      {execution.state === 'ROLLED_BACK' && execution.reason === 'CONFIRMED_CONFLICT' && !evidence &&
        <p className="copilot-note">이 충돌 관측에서 열람할 수 있는 원문이 없습니다.</p>}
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
        <dl className="copilot-clocks"><div><dt>기록</dt><dd><Timestamp value={receipt.recordedAt}/></dd></div>
          <div><dt>생성자</dt><dd>{receipt.actorRef}</dd></div><div><dt>대상 버전</dt><dd>{receipt.previousRevision} → {receipt.resultingRevision}</dd></div></dl>
        <p className="copilot-note">작업 입력 SHA-256 <code className="review-mono">{receipt.inputDigest}</code></p>
        <p className="copilot-note">JSON 파일 SHA-256 <code className="review-mono">{receipt.checksum}</code></p>
      </div>}
    </>}
  </section>;
}

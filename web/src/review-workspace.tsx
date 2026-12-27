import {useRef, useState, type FormEvent, type KeyboardEvent, type RefObject} from 'react';
import {actionLabel, formatTime, label, reasonLabel, type ProposalGuidance} from './helpers';
import {ReviewIcon} from './review-icons';
import {ReviewInspector, type ReviewAudit, type ReviewDocument} from './review-inspector';
import type {DiffLine} from './review-diff';

export type Citation = {evidence_id: string; source_id: string; source_version: string | number; locator: string; checksum: string};
export type ReviewQueue = 'all' | 'pending' | 'locked' | 'receipts' | 'overdue' | 'unscheduled';
export type Proposal = {
  proposal_id: string; state: string; action?: string; created_at?: string; owner_user?: string;
  decided_by?: string | null; asset_id?: string; fingerprint?: string; citations?: Citation[];
  evidence_reviewable?: boolean; review_context?: {claim_key: string; effective_at: string; known_as_of: string} | null;
  comparison_context?: Proposal['review_context']; review_lock_reason?: 'CONFLICT' | 'EVIDENCE_CHANGED';
  receipt_id?: string; report_available?: boolean; review_version: number; assigned_approver?: string | null;
  handover_allowed?: boolean; approval_valid?: boolean; review_due_at?: string | null; guidance?: unknown;
};
export type ProposalRow = Pick<Proposal, 'proposal_id' | 'state' | 'asset_id' | 'owner_user' |
  'created_at' | 'decided_by' | 'fingerprint' | 'review_due_at' | 'action' | 'evidence_reviewable' | 'review_lock_reason'>;

const lockedStates = ['CONFLICT', 'CONFLICTING', 'EXPIRED'];
export function isLocked(row: ProposalRow) {
  return !!row.review_lock_reason || lockedStates.includes(row.state) ||
    (['PENDING_APPROVAL', 'APPROVED'].includes(row.state) && (!row.asset_id || row.evidence_reviewable === false));
}

export function queueMatches(row: ProposalRow, queue: ReviewQueue) {
  if (queue === 'locked') return isLocked(row);
  if (queue === 'receipts') return ['SUCCEEDED', 'UNKNOWN_RECONCILE'].includes(row.state);
  if (queue === 'pending') return row.state === 'PENDING_APPROVAL' && !isLocked(row);
  return true;
}

type Verdict = {title: string; message: string; tone: 'pass' | 'warn' | 'fail'};
function verdict(proposal: Proposal, guidance: ProposalGuidance | null, canDecide: boolean, conflict: boolean): Verdict {
  if (conflict || ['CONFLICT', 'CONFLICTING'].includes(proposal.state)) {
    return {title: '규정 충돌 차단', message: '서로 다른 규정이 같은 조치에 적용됩니다. 근거를 재조사해 충돌을 해소하세요.', tone: 'fail'};
  }
  if (guidance?.reason === 'OUTCOME_UNKNOWN') {
    return {title: '영수증 확인 필요', message: '기존 영수증을 조회해 실행 결과를 복구하세요.', tone: 'warn'};
  }
  if (isLocked(proposal)) {
    return {title: '근거 검토 잠금', message: '현재 권한과 규정에서 초안 근거의 유효성을 확인해야 합니다.', tone: 'fail'};
  }
  if (guidance?.reason === 'RECEIPT_AVAILABLE') {
    return {title: '영수증 발급 완료', message: '검증 패널에서 영수증과 승인 이력을 확인할 수 있습니다.', tone: 'pass'};
  }
  if (canDecide) {
    return {title: '독립 승인 가능', message: '현재 계정으로 조치와 저장된 근거를 검토한 뒤 승인할 수 있습니다.', tone: 'pass'};
  }
  if (!guidance) {
    return {title: '판정 확인 필요', message: '상태를 다시 조회해 현재 계정에 허용된 조치를 확인하세요.', tone: 'warn'};
  }
  if (guidance.reason === 'REVIEW_REQUIRED') {
    return {title: '검토 담당 확인 필요', message: '이 요청의 승인에는 지정된 담당자의 검토가 필요합니다.', tone: 'warn'};
  }
  return {title: label(proposal.state), message: proposal.state === 'PENDING_APPROVAL' ?
    '작성자와 다른 승인자 계정의 검토가 필요합니다.' : '검증 패널에서 저장된 근거와 요청 이력을 확인하세요.',
    tone: proposal.state === 'APPROVED' ? 'pass' : 'warn'};
}

function moveReviewFocus(event: KeyboardEvent<HTMLButtonElement>) {
  const offset = event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0;
  if (!offset) return;
  const rows = event.currentTarget.closest('.review-list')?.querySelectorAll<HTMLButtonElement>('button:enabled');
  if (!rows) return;
  const next = rows[Array.from(rows).indexOf(event.currentTarget) + offset];
  if (next) {
    event.preventDefault();
    next.focus();
  }
}

type Props = {
  account: {user_id: string; role: string; tenant: string; team: string};
  rows: ProposalRow[]; queue: ReviewQueue; queueAsOf: string | null; selected: Proposal | null; selectedId: string | null;
  documents: ReviewDocument[]; audits: ReviewAudit[]; guidance: ProposalGuidance | null; busy: string;
  receiptVerified: boolean | null;
  detailLoading: boolean; error: string; notice: string; handoverReason: string;
  canDecide: boolean; canExecute: boolean; canCancel: boolean; canReconcile: boolean; canHandover: boolean;
  comparison: {changed: boolean; reason: string; observedAt: string; lines: DiffLine[] | null} | null;
  listHeading: RefObject<HTMLHeadingElement | null>; heading: RefObject<HTMLHeadingElement | null>;
  feedback: RefObject<HTMLDivElement | null>;
  onQueue: (value: ReviewQueue) => void; onSelect: (id: string) => void; onRefresh: () => void;
  onNavigate: (page: 'investigation' | 'timeline') => void; onCopilot?: () => void; onSwitchAccount: () => void;
  onDismissError: () => void; onCopy: (text: string) => void; onExport: () => void;
  onCompare: () => void; onTimelineCompare: () => void; onReinvestigate: () => void;
  onDecision: (decision: 'approve' | 'reject' | 'cancel') => void; onIssue: () => void;
  onExecute: (simulateLoss: boolean) => void; onReconcile: () => void;
  onHandover: (event: FormEvent) => void; onHandoverReason: (reason: string) => void;
};

const queues = [
  {id: 'pending', title: '승인 대기', icon: 'inbox'},
  {id: 'locked', title: '충돌 잠금', icon: 'lock'},
  {id: 'receipts', title: '영수증', icon: 'receipt'},
] as const;

export function ReviewWorkspace(props: Props) {
  const {selected, selectedId, rows, queue, account, guidance, documents, audits, comparison} = props;
  const group = rows.filter(row => queueMatches(row, queue));
  const disabled = !!props.busy || props.detailLoading;
  const conflict = selected?.review_lock_reason === 'CONFLICT' ||
    !!selected && ['CONFLICT', 'CONFLICTING'].includes(selected.state);
  const citedCount = selected?.citations?.length ?? 0;
  const sourcesVerified = citedCount > 0 && documents.length === citedCount;
  const canDecide = props.canDecide && !conflict && sourcesVerified;
  const canExecute = props.canExecute && !conflict && sourcesVerified;
  const needsSources = (props.canDecide || props.canExecute) && !sourcesVerified && !props.detailLoading;
  const outcome = selected ? (needsSources && !conflict ? {title:'인용 원문 확인 필요',
    message:'원문을 모두 확인할 수 없습니다. 새로고침해 검증 상태를 확인하세요.',tone:'warn' as const} :
    verdict(selected, guidance, canDecide, conflict)) : null;
  const context = selected?.review_context ?? selected?.comparison_context;
  const handoverPanel = useRef<HTMLDetailsElement>(null);
  const [citationNavigation, setCitationNavigation] = useState({id: '', sequence: 0});
  const roleLabel = account.role === 'approver' ? '보안운영 책임자' : account.role === 'engineer' ? '운영 엔지니어' : '열람자';
  const showReceipt = guidance?.actions.includes('VIEW_RECEIPT') === true;
  const canCompare = !!context;
  const checks = [
    {title: '권한', value: canDecide || canExecute, fail: false, detail: canDecide || canExecute ? '현재 계정 조치 가능' : '현재 계정 조치 제한'},
    {title: '시점', value: !!context, fail: false, detail: context ? '업무 유효 시점과 관측 시점 고정' : '저장된 검토 시점 미확인'},
    {title: '인용', value: sourcesVerified, fail: false, detail: `검증된 원문 ${documents.length}건 / 인용 ${citedCount}건`},
    {title: '잠금', value: outcome?.tone === 'pass', fail: outcome?.tone === 'fail', detail: outcome?.title},
  ];

  return <div className="review-workspace">
    <a className="skip" href="#approval-detail">본문으로 이동</a>
    <aside className="review-sidebar" aria-label="승인함 탐색">
      <div className="review-brand"><span className="review-brand-mark"><ReviewIcon name="layers" size={17}/></span><strong>OpsPilot-X</strong></div>
      <details className="review-role" name="review-sidebar-menu">
        <summary><span className="review-role-avatar" aria-hidden="true">{account.user_id.slice(0, 2).toUpperCase()}</span>
          <span><strong>{roleLabel}</strong><small>{account.user_id} · {account.team}</small></span><ReviewIcon name="chevron" size={14}/></summary>
        <div className="review-role-menu review-menu"><p>{account.tenant} / {account.team}</p>
          <button type="button" disabled={!!props.busy} onClick={props.onSwitchAccount}><ReviewIcon name="logout"/>계정 전환</button></div>
      </details>
      <nav className="review-queues" aria-label="승인함 필터">
        {queues.map(item => <button type="button" key={item.id} aria-pressed={queue === item.id} disabled={!!props.busy}
          onClick={() => props.onQueue(item.id)}><ReviewIcon name={item.icon}/>{item.title}
          <span className="review-queue-count">{rows.filter(row => queueMatches(row, item.id)).length}</span></button>)}
      </nav>
      <div className="review-list-heading"><h2 ref={props.listHeading} tabIndex={-1}>작업 요청</h2><div className="review-queue-tools">
        <button type="button" aria-label="새로고침" title="새로고침" disabled={!!props.busy} onClick={props.onRefresh}><ReviewIcon name="refresh" size={14}/></button>
      </div></div>
      <select id="approval-queue" className="review-queue-select" aria-label="추가 요청 필터" value={queue} disabled={!!props.busy}
        onChange={event => props.onQueue(event.target.value as ReviewQueue)}>
        <option value="all">전체 요청</option><option value="pending">승인 대기만</option>
        <option value="locked">충돌 잠금</option><option value="receipts">영수증</option>
        <option value="overdue">연체 승인 대기</option><option value="unscheduled">기한 미지정</option>
      </select>
      {props.queueAsOf && <p className="review-queue-asof">조회 기준 <time dateTime={props.queueAsOf}>{formatTime(props.queueAsOf)} KST</time></p>}
      <div className="review-list">
        {group.map(row => {
          const active = row.proposal_id === selectedId;
          const title = row.action ? actionLabel(row.action) : '작업 요청';
          const status = isLocked(row) ? '잠금' : label(row.state);
          const tone = isLocked(row) ? 'fail' : row.state === 'SUCCEEDED' ? 'pass' : 'warn';
          return <button type="button" className="review-request" key={row.proposal_id} aria-current={active || undefined}
            aria-controls="approval-detail"
            title={row.proposal_id} disabled={!!props.busy} onClick={() => props.onSelect(row.proposal_id)} onKeyDown={moveReviewFocus}>
            <span className="review-request-meta"><code>{row.proposal_id}</code><i className="review-dot" data-tone={tone} aria-hidden="true"/></span>
            <span className="review-request-title">{title}</span>
            <span className="review-request-secondary">{[row.asset_id, status].filter(Boolean).join(' · ')}</span>
            {row.review_due_at && <small>검토 기한 {formatTime(row.review_due_at)} KST</small>}
            {queue === 'unscheduled' && <small>검토 기한 미지정</small>}
          </button>;
        })}
        {!group.length && <p className="review-empty" role="status">{props.busy ? '요청 조회 중…' : '이 필터에 해당하는 요청이 없습니다.'}</p>}
      </div>
      <div className="review-side-footer"><nav className="review-nav" aria-label="워크스페이스">
        <button type="button" disabled={!!props.busy} onClick={() => props.onNavigate('investigation')}><ReviewIcon name="file"/>근거 조사</button>
        <button type="button" disabled={!!props.busy} onClick={() => props.onNavigate('timeline')}><ReviewIcon name="history"/>근거 타임라인</button>
        {props.onCopilot && <button type="button" onClick={props.onCopilot}><ReviewIcon name="layers"/>코파일럿</button>}
      </nav></div>
    </aside>

    <header className="review-topbar">
      <div className="review-topbar-title"><h1 ref={props.heading} tabIndex={-1} title={selectedId ?? undefined} className={selectedId ? 'review-mono' : undefined}>
        {selectedId ?? '승인함'}
      </h1>{context && <span className="review-observed"><ReviewIcon name="clock" size={13}/>관측 <time dateTime={context.known_as_of}>{formatTime(context.known_as_of)} KST</time></span>}</div>
      <button type="button" className="review-button review-button-primary review-pdf" disabled={disabled || !showReceipt || !selected?.report_available}
        title={!selected?.report_available ? 'PDF 영수증 발급 후 내보낼 수 있습니다.' : undefined} onClick={props.onExport}>
        <ReviewIcon name="download"/>PDF 내보내기
      </button>
    </header>

    <main id="approval-detail" className="review-main" tabIndex={-1} aria-label="요청 검토">
      <div className="review-content">
        <div className="review-feedback" ref={props.feedback} tabIndex={-1} role="status" aria-live="polite">
          {(props.busy || props.detailLoading) && <p>{props.busy || '요청 조회'} 중…</p>}
          {props.notice && <p><ReviewIcon name="check"/> {props.notice}</p>}
        </div>
        {props.error && <div className="review-error" role="alert"><ReviewIcon name="alert"/><span>{props.error}</span>
          <button type="button" onClick={props.onDismissError} aria-label="오류 닫기"><ReviewIcon name="x"/></button></div>}
        {selected && outcome ? <>
          <div className="review-brief">
          <section className="review-card review-action" aria-labelledby="review-action-title">
            <div className="review-card-heading"><ReviewIcon name="inbox"/><h2 id="review-action-title">요청 요약</h2></div>
            <p className="review-action-title">{selected.asset_id && <><code>{selected.asset_id}</code> · </>}
              {selected.action ? actionLabel(selected.action) : '열람 가능한 조치가 없습니다.'}</p>
            <div className="review-summary-meta">
              {selected.owner_user && <span>작성자 <strong>{selected.owner_user}</strong></span>}
              {selected.review_due_at && <span>검토 기한 <time dateTime={selected.review_due_at}>{formatTime(selected.review_due_at)} KST</time></span>}
              {selected.assigned_approver && <span>검토 담당 <strong>{selected.assigned_approver}</strong></span>}
            </div>
          </section>

          <section className="review-card review-evidence" aria-labelledby="review-evidence-title">
            <div className="review-card-heading"><ReviewIcon name="file"/><h2 id="review-evidence-title">근거 문서</h2>
              {sourcesVerified && <span className="review-document-count">{documents.length}건</span>}</div>
            {!sourcesVerified && (props.detailLoading ? <p>인용 원문 확인 중…</p> : <>
              <span className="review-check" data-tone="warn"><ReviewIcon name="alert"/>{citedCount ? '원문 확인 필요' : '근거 없음'}</span>
              <p>{citedCount ? '연결된 인용 중 확인할 수 없는 원문이 있습니다.' : '현재 계정으로 확인한 인용이 없습니다.'}</p>
            </>)}
            {!!documents.length && <>
              <p className="review-action-reason">{documents[0].quote || documents[0].text}</p>
              <div className="review-citations" aria-label="검증된 인용">{documents.map(document => <button
                type="button" key={document.evidence_id} className="review-chip" aria-label={`검증된 인용 · ${document.source_id} ${document.locator}`}
                onClick={() => setCitationNavigation(previous => ({id: document.evidence_id, sequence: previous.sequence + 1}))}>
                <ReviewIcon name="check" size={13}/>검증된 인용 <code>{document.source_id}</code><ReviewIcon name="arrow" size={12}/>
              </button>)}</div>
            </>}
          </section>

          <section className="review-card review-verdict" aria-labelledby="review-risk-heading">
            <div className="review-card-heading"><ReviewIcon name="shield"/><h2 id="review-risk-heading">위험도</h2>
              <span className="review-document-count">등급 미산정</span></div>
            <div className="review-verdict-heading"><span className="review-verdict-mark" data-tone={outcome.tone}>
              <ReviewIcon name={outcome.tone === 'pass' ? 'shield' : outcome.tone === 'fail' ? 'lock' : 'alert'} size={25}/></span>
              <div className="review-verdict-copy"><h3 id="review-verdict-title">{outcome.title}</h3><p>{outcome.message}</p></div>
            </div>
            <div className="review-checks" aria-label="판정 체크 항목">{checks.map(check => <span key={check.title}
              className="review-check" data-tone={check.fail ? 'fail' : check.value ? 'pass' : 'warn'} title={check.detail}>
              <span className="review-check-icon"><ReviewIcon name={check.fail ? 'lock' : check.value ? 'check' : 'alert'} size={13}/></span>
              {check.title}<span className="review-a11y"> · {check.detail}</span>
            </span>)}</div>
            {guidance?.actions.includes('REINVESTIGATE') && <button type="button" className="review-link" disabled={disabled} onClick={props.onReinvestigate}>
              현재 근거 재조사 <ReviewIcon name="arrow"/></button>}
          </section>

          </div>

          <details className="review-card review-diff" key={`${selected.proposal_id}:diff`}>
            <summary><span><ReviewIcon name="history"/><strong>규정 시점 비교</strong></span><ReviewIcon name="chevron" size={15}/></summary>
            <div className="review-diff-body">
              {context && <p>업무 유효 시점 <time dateTime={context.effective_at}>{formatTime(context.effective_at)} KST</time> 고정</p>}
              {comparison ? <>
                <p>{comparison.changed ? reasonLabel(comparison.reason) : '두 관측 시점의 판정과 인용이 같습니다.'}</p>
                {comparison.lines === null ? <p role="status">변경된 원문의 줄을 확인할 수 없습니다.</p> : comparison.lines.length ?
                  <ul className="review-diff-lines" aria-label="변경된 규정 줄">{comparison.lines.map((line, index) => <li key={index} className="review-diff-line" data-tone={line.tone}>
                    <span aria-hidden="true">{line.tone === 'fail' ? '−' : '+'}</span><span><span className="review-a11y">{line.tone === 'fail' ? '삭제 ' : '추가 '}</span>{line.text}</span><code>{line.source}</code>
                  </li>)}</ul> : <p>인용 원문에서 바뀐 줄이 없습니다.</p>}
                <p>비교 관측 <time dateTime={comparison.observedAt}>{formatTime(comparison.observedAt)} KST</time></p>
              </> : <p>{canCompare ? '초안의 관측 시점과 현재 관측 시점 사이에서 바뀐 인용 줄을 확인합니다.' : '검토 시점이나 원문을 확인할 수 없어 비교를 열 수 없습니다.'}</p>}
              <div className="review-diff-actions"><button className="review-button" type="button" disabled={disabled || !canCompare} onClick={props.onCompare}>이 작업대에서 현재 관측 비교</button>
                <button className="review-link" type="button" disabled={disabled || !canCompare} onClick={props.onTimelineCompare}>초안 이후 근거 변화 비교 <ReviewIcon name="arrow" size={14}/></button></div>
            </div>
          </details>

          <details className="review-card review-meta-card" key={`${selected.proposal_id}:meta`}>
            <summary><span><ReviewIcon name="hash"/><strong>요청 세부 정보</strong></span><ReviewIcon name="chevron" size={15}/></summary>
            <dl className="review-request-details">
              <dt>요청 ID</dt><dd><code>{selected.proposal_id}</code></dd>
              <dt>자산</dt><dd>{selected.asset_id ?? '미확인'}</dd>
              <dt>작성자</dt><dd>{selected.owner_user ?? '미확인'}</dd>
              <dt>검토 담당</dt><dd>{selected.assigned_approver ?? '미지정'}</dd>
              <dt>승인자</dt><dd>{selected.decided_by ?? '미승인'}</dd>
              <dt>검토 버전</dt><dd>{selected.review_version}</dd>
              {selected.review_due_at && <><dt>검토 기한</dt><dd><time dateTime={selected.review_due_at}>{formatTime(selected.review_due_at)} KST</time></dd></>}
              {selected.fingerprint && <><dt>초안 해시</dt><dd><code>{selected.fingerprint}</code></dd></>}
            </dl>
          </details>

          {props.canHandover && <details className="review-card review-meta-card" ref={handoverPanel} key={`${selected.proposal_id}:handover`}>
            <summary><span><ReviewIcon name="arrow"/><strong>검토 담당 인계</strong></span><ReviewIcon name="chevron" size={15}/></summary>
            <form className="review-handover" onSubmit={props.onHandover}><label htmlFor="review-handover-reason">인계 사유</label>
              <input id="review-handover-reason" required maxLength={500} value={props.handoverReason} disabled={disabled}
                onChange={event => props.onHandoverReason(event.target.value)}/>
              <button className="review-button" disabled={disabled || !props.handoverReason.trim()}>내 계정으로 검토 인계</button>
            </form>
          </details>}

          {(canDecide || canExecute || props.canCancel) && <details className="review-card review-meta-card" key={`${selected.proposal_id}:options`}>
            <summary><span><ReviewIcon name="panel"/><strong>추가 조치</strong></span><ReviewIcon name="chevron" size={15}/></summary>
            <div className="review-action-options">
              {canDecide && <button type="button" className="review-button" disabled={disabled} onClick={() => props.onDecision('approve')}>검토 후 승인</button>}
              {canExecute && <><button type="button" className="review-button" disabled={disabled} onClick={() => props.onExecute(false)}>mock 작업 실행</button>
                <button type="button" className="review-button" disabled={disabled} onClick={() => props.onExecute(true)}>응답 유실 시나리오 실행</button></>}
              {props.canCancel && <button type="button" className="review-button review-button-danger" disabled={disabled} onClick={() => props.onDecision('cancel')}>승인 취소</button>}
            </div>
          </details>}
        </> : <section className="review-card review-empty"><ReviewIcon name="inbox" size={22}/><h2>{props.detailLoading ? '요청을 불러오는 중입니다' : '검토할 요청을 선택하세요'}</h2>
          <p>승인함에서 요청을 선택하면 판정과 원문을 함께 확인할 수 있습니다.</p></section>}
      </div>
    </main>
    {selected && <div className="review-action-dock"><div className="review-action-bar" role="group" aria-label="검토 조치">
        <button type="button" className="review-button review-button-danger" disabled={disabled || !canDecide || !selected.fingerprint} onClick={() => props.onDecision('reject')}>반려</button>
        <button type="button" className="review-button" disabled={disabled || !props.canHandover} onClick={() => {
          const form = handoverPanel.current;
          if (form) {form.open = true; form.querySelector('input')?.focus();}
        }}>인계</button>
        {guidance?.reason === 'OUTCOME_UNKNOWN' ? <button type="button" className="review-button review-button-primary" disabled={disabled || !props.canReconcile} onClick={props.onReconcile}>
          <ReviewIcon name="receipt"/>영수증 확인으로 복구</button> :
          <button type="button" className="review-button review-button-primary" disabled={disabled || !(canDecide || canExecute) || !selected.fingerprint} onClick={props.onIssue}>
            <ReviewIcon name={conflict || outcome?.tone === 'fail' ? 'lock' : 'check'}/>{selected.state === 'APPROVED' ? '영수증 발급' : '승인 및 영수증 발급'}</button>}
      </div></div>}
    <ReviewInspector key={selectedId ?? ''} documents={documents} audits={audits} receiptId={selected?.receipt_id}
      receiptVerified={props.receiptVerified} showReceipt={showReceipt}
      citationId={citationNavigation.id || null} citationNavigation={citationNavigation.sequence} onCopy={props.onCopy}/>
  </div>;
}

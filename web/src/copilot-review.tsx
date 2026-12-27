import {useRef, useState, type FormEvent, type MouseEvent} from 'react';
import {ReviewIcon} from './review-icons';
import {reviewActionAvailable, type CopilotDetail, type ReviewCommand, type ReviewConditions, type SourcePin} from './copilot-api';
import {approvalTime, conditionErrors, conditionFields, defaultConditions, rollbackSummary, sameConditions} from './copilot-conditions';
import './copilot-conditions.css';

const recommendationNames = {
  APPROVE: '승인 권고', APPROVE_WITH_CONDITIONS: '조건부 승인 권고', HOLD: '보류 권고',
};
const conditionNames: Record<string, string> = {
  LOCAL_CANARY: '로컬 카나리', EXPOSURE_LIMIT: '적용 시간 제한', VERIFIED_ROLLBACK: '원복 범위 확인',
};
const checklistNames: Record<string, string> = {
  'impact-scope': '영향 대상과 전파 범위 확인',
  'policy-evidence': '현재 규정과 인용 근거 확인',
  'rollback-bounds': '원복 범위와 조건 확인',
};
const commandNames = {
  REJECT: '반려', DEFER: '보류', HANDOVER: '담당 인계', CANCEL: '요청 취소',
  REOPEN: '검토 재개', RESTART_REVIEW: '현재 권한으로 검토 재개',
};
type Command = keyof typeof commandNames;

function conditionsFrom(form: HTMLFormElement): ReviewConditions {
  const field = (key: keyof ReviewConditions) => form.elements.namedItem(key) as HTMLInputElement;
  function threshold(key: 'errorThresholdBps' | 'conflictThreshold') {
    const input = field(key);
    return !input.value && !input.validity.badInput ? null : input.valueAsNumber;
  }
  return {
    activeTtlSeconds: field('activeTtlSeconds').valueAsNumber,
    observationWindowSeconds: field('observationWindowSeconds').valueAsNumber,
    observationTimeoutSeconds: field('observationTimeoutSeconds').valueAsNumber,
    minimumSamples: field('minimumSamples').valueAsNumber,
    errorThresholdBps: threshold('errorThresholdBps'),
    conflictThreshold: threshold('conflictThreshold'),
  };
}

function RollbackSummary({conditions}: {conditions: ReviewConditions}) {
  const summary = rollbackSummary(conditions);
  return <div className="copilot-rollback-summary">
    <strong>자동 원복 조건</strong>
    <dl>
      <div><dt>적용 기한</dt><dd>{summary.ttl}</dd></div>
      <div><dt>관측 기준</dt><dd>{summary.observation}</dd></div>
      <div><dt>오류율</dt><dd>{summary.errorRate}</dd></div>
      <div><dt>규정 충돌</dt><dd>{summary.conflict}</dd></div>
    </dl>
  </div>;
}

function ExposureTimeline({conditions}: {conditions: ReviewConditions}) {
  const {activeTtlSeconds: ttl, observationWindowSeconds: window, observationTimeoutSeconds: deadline} = conditions;
  const monitoring = conditions.errorThresholdBps !== null || conditions.conflictThreshold !== null;
  const windows = Math.floor(ttl / window);
  const showDeadline = monitoring && deadline < ttl;
  return <figure className="copilot-exposure" aria-label="적용 후 원복 기준 시간">
    <figcaption><span>적용 시작</span><strong>원복 기준 {ttl % 60 === 0 ? `${ttl / 60}분` : `${ttl}초`}</strong></figcaption>
    <svg width="100%" height="24" aria-hidden="true">
      <line x1="0%" x2="100%" y1="12" y2="12" stroke="currentColor" strokeWidth="1.5"/>
      {monitoring && windows <= 30 && Array.from({length: windows}, (_, index) => {
        const at = (index + 1) * window;
        const x = `${100 * at / ttl}%`;
        return at < ttl && <line key={index} x1={x} x2={x} y1="8" y2="16" stroke="currentColor"/>;
      })}
      <circle cx="0%" cy="12" r="4" fill="white" stroke="currentColor" strokeWidth="1.5"/>
      <circle cx="100%" cy="12" r="4" fill="currentColor"/>
      {showDeadline && <line x1={`${100 * deadline / ttl}%`} x2={`${100 * deadline / ttl}%`} y1="2" y2="22" stroke="var(--status-warn)" strokeWidth="2"/>}
    </svg>
    <p>{monitoring ? `${window}초마다 집계` : '시간 만료만 사용'}{showDeadline && <span>관측 기한 {deadline}초</span>}</p>
    <p>워커가 다음 확인 때 원복합니다. 워커가 멈추면 원복이 늦어집니다.</p>
  </figure>;
}

function ConditionsForm({detail, busy, onCommand}: Pick<Args, 'detail' | 'busy' | 'onCommand'>) {
  const high = detail.riskAssessment?.riskLevel === 'High';
  const checklist = high ? detail.checklist : undefined;
  const bounds = checklist?.items.find(item => item.id === 'rollback-bounds');
  const reviewed = bounds?.confirmed ? checklist?.confirmedConditions : null;
  const [conditions, setConditions] = useState(reviewed ?? defaultConditions);
  const errors = conditionErrors(conditions);
  const invalid = Object.keys(errors).length > 0;
  const matches = sameConditions(conditions, reviewed);
  const canApprove = reviewActionAvailable(detail, 'APPROVE_WITH_CONDITIONS');
  const editable = !busy && (canApprove || reviewActionAvailable(detail, 'CHECKLIST'));
  const locked = busy || !canApprove || invalid || (high && !matches);
  const checks = checklist?.items.filter(item => item.id !== 'rollback-bounds') ?? [];
  const count = checks.filter(item => item.confirmed).length + Number(matches);
  const form = useRef<HTMLFormElement>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (locked) return;
    const current = conditionsFrom(event.currentTarget);
    setConditions(current);
    if (Object.keys(conditionErrors(current)).length || (high && !sameConditions(current, reviewed))) return;
    onCommand({path: 'decision', payload: {action: 'APPROVE_WITH_CONDITIONS', conditions: current}});
  }

  return <>
    {checklist && <fieldset className="copilot-checklist" disabled={!editable}>
      <legend>승인 전 필수 확인 <span className="review-mono" aria-live="polite">{count} / {checklist.items.length}</span></legend>
      {checks.map(item => <label key={item.id}>
        <input type="checkbox" checked={item.confirmed} disabled={item.confirmed} onChange={() => onCommand({
          path: 'checklist', payload: {checklistDefinitionId: checklist.definitionId, itemId: item.id},
        })}/>
        <span>{checklistNames[item.id] ?? item.id}</span>
      </label>)}
      {bounds && <button type="button" className="copilot-quiet copilot-jump-bounds" onClick={() => {
        const target = form.current?.querySelector<HTMLElement>('input[aria-invalid="true"], .copilot-bounds input:enabled') ??
          form.current?.querySelector<HTMLElement>('[name="activeTtlSeconds"]');
        target?.focus({preventScroll: true});
        target?.scrollIntoView({block: 'center'});
      }}>
        <ReviewIcon name={matches ? 'ring' : 'arrow'} size={15}/>
        {matches ? '확인한 원복 조건 보기' : '원복 조건 검토하기'}
      </button>}
    </fieldset>}
    <form id="copilot-approval-form" ref={form} className="copilot-review-form copilot-conditions" onSubmit={submit}
    onInput={event => setConditions(conditionsFrom(event.currentTarget))}>
    <fieldset disabled={!editable}>
      <legend>조건부 승인 설정</legend>
      {invalid ? <p className="copilot-exposure copilot-exposure-error">입력 오류를 수정하면 원복 시간을 확인할 수 있습니다.</p> :
        <ExposureTimeline conditions={conditions}/>}
      <div className="copilot-fields copilot-condition-fields">
        {conditionFields.map(({name, label, min, max, optional}) => {
          const id = `copilot-${name}`;
          return <div key={name}>
            <label htmlFor={id}>{label}</label>
            <input id={id} name={name} type="number" min={min} max={max} step={1} required={!optional}
              defaultValue={(reviewed ?? defaultConditions)[name] ?? ''} aria-invalid={!!errors[name]}
              aria-describedby={errors[name] ? `${id}-error` : optional ? 'copilot-threshold-help' : undefined}/>
            {errors[name] && <p id={`${id}-error`} className="copilot-condition-error" role="alert">{errors[name]}</p>}
          </div>;
        })}
      </div>
      <p className="copilot-note" id="copilot-threshold-help">100bp는 1%입니다. 임계치를 비우면 해당 조건을 사용하지 않습니다.</p>
      <div aria-live="polite" aria-atomic="true">{!invalid && <RollbackSummary conditions={conditions}/>}</div>
      {checklist && bounds && <div className="copilot-checklist copilot-bounds">
        <p role="status">{reviewed && !matches && !invalid && '조건이 바뀌었습니다. 아래 항목을 다시 확인하세요.'}</p>
        <label>
          <input type="checkbox" checked={matches} disabled={invalid || matches} onChange={() => onCommand({
            path: 'checklist', payload: {checklistDefinitionId: checklist.definitionId, itemId: bounds.id, conditions},
          })}/>
          <span>{checklistNames[bounds.id]}</span>
        </label>
      </div>}
    </fieldset>
    </form>
    <DecisionBar detail={detail} busy={busy} onCommand={onCommand} conditional locked={locked}
      hint={invalid ? '입력 오류 확인' : checklist && !matches ? `필수 확인 ${count}/${checklist.items.length}` : undefined}/>
  </>;
}

function AdditionalActions({actions, busy, onCommand}: {actions: Command[]; busy: boolean; onCommand: (command: ReviewCommand) => void}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const action = String(form.get('action')) as Command;
    if (!actions.includes(action)) return;
    const reason = String(form.get('reason') ?? '').trim();
    if (action === 'DEFER') onCommand({path: 'decision', payload: {action, reason}});
    else if (action === 'HANDOVER') onCommand({path: 'handover', payload: {assigneeRef: String(form.get('assigneeRef') ?? '').trim(), reason}});
    else if (action === 'RESTART_REVIEW') onCommand({path: 'restart-review', payload: {reason}});
    else onCommand({path: action === 'CANCEL' ? 'cancel' : 'reopen', payload: {reason}});
  }

  return <div className="copilot-review-actions">{actions.map(action => <details key={action}>
    <summary>{commandNames[action]}</summary>
    <form className="copilot-review-form" onSubmit={submit}>
      <fieldset disabled={busy} aria-label={commandNames[action]}>
        <input type="hidden" name="action" value={action}/>
        {action === 'RESTART_REVIEW' && <p className="copilot-note">기존 확인은 해제됩니다. 재개한 뒤 영향도를 다시 계산하세요.</p>}
        {action === 'HANDOVER' && <label>인계 담당자 ID<input name="assigneeRef" maxLength={80} required/></label>}
        <label>{commandNames[action]} 사유<textarea name="reason" rows={2} maxLength={1000} required/></label>
        <div className="copilot-form-footer"><button className="copilot-quiet" type="submit">{commandNames[action]} 기록</button></div>
      </fieldset>
    </form>
  </details>)}</div>;
}

type Args = {
  detail: CopilotDetail;
  phase: number;
  busy: boolean;
  onCommand: (command: ReviewCommand) => void;
  onSource: (event: MouseEvent<HTMLButtonElement>, pin: SourcePin) => void;
};

export function ReviewBriefs({detail, onSource}: Pick<Args, 'detail' | 'onSource'>) {
  const current = detail.policyTrace?.current;
  const risk = detail.executionId ? null : detail.riskAssessment;
  const pins = current?.pins ?? detail.dryRun?.scenarioFindings[0]?.pins ?? [];
  const hidden = detail.dryRunStatus === 'REVIEW_REFRESH_REQUIRED' || (detail.executionId && !detail.dryRun);
  return <>
    <section className="decision-card decision-docs">
      <h3><ReviewIcon name="file" size={16}/>근거 문서</h3>
      {pins.length ? pins.map(pin =>
        <button key={pin.pinId} type="button" className="copilot-quiet"
          aria-label={`원문 열기 ${pin.sourceId} · v${pin.sourceVersion} · ${pin.locator}`}
          onClick={event => onSource(event, pin)}>
          <strong>{pin.sourceId} · v{pin.sourceVersion}</strong><ReviewIcon name="arrow" size={15}/>
        </button>) : hidden ? <strong>열람 제한</strong> : <span className="copilot-missing">근거 없음</span>}
      {pins.length > 0 && <p>{current ? '현재 규정' : '요청 시점'} · {pins.map(pin => pin.locator).join(', ')}</p>}
    </section>
    <section className="decision-card decision-risk" data-risk-level={risk?.riskLevel}>
      <h3><ReviewIcon name="shield" size={16}/>위험도</h3>
      {risk ? <>
        <strong><i aria-hidden="true"/>{risk.riskLevel === 'High' ? '고위험' : risk.riskLevel === 'Medium' ? '중위험' : '저위험'}</strong>
        <p>{recommendationNames[risk.recommendation]}</p>
        {!risk.keyEvidence.length && <span className="copilot-missing">근거 없음</span>}
      </> : <strong>{detail.executionId ? '실행 기록 참고' : hidden ? '열람 제한' : '평가 전'}</strong>}
    </section>
  </>;
}

type DecisionBarProps = Pick<Args, 'detail' | 'busy' | 'onCommand'> & {
  conditional?: boolean; locked: boolean; hint?: string;
};

function DecisionBar({detail, busy, onCommand, conditional, locked, hint}: DecisionBarProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [reason, setReason] = useState('');
  const canReject = reviewActionAvailable(detail, 'REJECT');
  if (!canReject && locked && !conditional) return null;
  return <>
    <div className="copilot-decision-bar" role="group" aria-label="승인 결정">
      <span className="decision-ref">#{detail.id.slice(0, 8)}{hint && <span>{hint}</span>}</span>
      {canReject && <button type="button" className="copilot-quiet" disabled={busy}
        onClick={() => dialog.current?.showModal()}>반려</button>}
      <button type={conditional ? 'submit' : 'button'} className="copilot-primary" disabled={locked || busy}
        form={conditional ? 'copilot-approval-form' : undefined}
        onClick={conditional ? undefined : () => onCommand({path: 'decision', payload: {action: 'APPROVE'}})}>
        <ReviewIcon name={locked ? 'lock' : 'check'} size={16}/>{conditional ? '조건부 승인' : '승인'}
      </button>
    </div>
    {canReject && <dialog className="copilot-reject" ref={dialog} aria-labelledby="copilot-reject-title">
      <form onSubmit={event => {
        event.preventDefault();
        if (busy || !reason.trim() || !reviewActionAvailable(detail, 'REJECT')) return;
        dialog.current?.close();
        onCommand({path: 'decision', payload: {action: 'REJECT', reason: reason.trim()}});
      }}>
        <h2 id="copilot-reject-title">요청 반려 · #{detail.id.slice(0, 8)}</h2>
        <p>{detail.spec.reason}</p>
        <label>반려 사유<textarea autoFocus rows={3} required maxLength={1000} value={reason}
          onChange={event => setReason(event.target.value)}/></label>
        <div className="copilot-form-footer">
          <button type="button" className="copilot-quiet" onClick={() => dialog.current?.close()}>취소</button>
          <button type="submit" className="copilot-primary" disabled={busy || !reason.trim()}>반려 기록</button>
        </div>
      </form>
    </dialog>}
  </>;
}

export function CopilotReview({detail, phase, busy, onCommand, onSource}: Args) {
  // A new simulation against a changed target cannot describe a past approval.
  const risk = detail.executionId ? null : detail.riskAssessment;
  const approval = detail.approval;
  const actions = (Object.keys(commandNames) as Command[]).filter(action => action !== 'REJECT' && reviewActionAvailable(detail, action));
  const canCheck = reviewActionAvailable(detail, 'CHECKLIST');
  const conditional = risk?.recommendation === 'APPROVE_WITH_CONDITIONS' &&
    (canCheck || reviewActionAvailable(detail, 'APPROVE_WITH_CONDITIONS'));

  return <section className="copilot-card copilot-review-panel" aria-labelledby="copilot-review-title">
    <header className="copilot-card-heading"><h2 id="copilot-review-title" tabIndex={-1}>
      <ReviewIcon name={approval ? 'receipt' : 'shield'} size={18}/>{approval ? '승인 기록' : '승인 검토'}</h2>
    </header>
    {!approval && detail.assigneeRef && <p className="copilot-note">검토 담당자 {detail.assigneeRef}</p>}
    {!risk && !approval && <p className="copilot-note">{detail.executionId ? '현재 권한으로 승인 근거를 확인할 수 없습니다.' :
      actions.includes('RESTART_REVIEW') ? '열람 범위가 바뀌었습니다. 검토를 재개하면 새 영향도를 계산할 수 있습니다.' :
      detail.allowedActions.includes('RUN_DRY_RUN') ? '영향도를 계산하면 위험 등급과 권고를 확인할 수 있습니다.' :
      '현재 권한과 요청 상태에서는 검토를 진행할 수 없습니다.'}</p>}
    {risk && <>
      <div className="copilot-verdict"><ReviewIcon name={risk.recommendation === 'HOLD' ? 'lock' : 'spark'} size={21}/>
        판정 근거</div>
      {risk.keyEvidence.length > 0 && <ul className="copilot-review-evidence" aria-label="핵심 근거">
        {risk.keyEvidence.slice(0, 3).map(({reasonCode, description, pin}, index) => <li key={`${reasonCode}:${index}`}>
          <span>{description}</span>{pin && <button type="button" className="copilot-quiet" onClick={event => onSource(event, pin)} aria-label={`원문 열기 ${pin.sourceId}`}>
            <ReviewIcon name="file" size={15}/>{pin.sourceId}</button>}
        </li>)}
      </ul>}
      {risk.requiredConditions.length > 0 && <p className="copilot-note copilot-requirements"><ReviewIcon name="shield" size={15}/>{risk.requiredConditions.map(code => conditionNames[code] ?? code).join(' · ')}</p>}
      {detail.state === 'REVIEW_PENDING' && detail.reviewGate === 'CHECKLIST_REQUIRED' && !canCheck && <p className="copilot-note">독립 승인자의 항목별 확인이 필요합니다.</p>}
      {detail.state === 'REVIEW_PENDING' && risk.recommendation === 'APPROVE' && <RollbackSummary conditions={defaultConditions}/>}
      {detail.state === 'REVIEW_PENDING' && risk.recommendation === 'APPROVE_WITH_CONDITIONS' && risk.riskLevel !== 'High' &&
        !reviewActionAvailable(detail, 'APPROVE_WITH_CONDITIONS') && <p className="copilot-note">독립 승인자가 적용 시간과 원복 조건을 설정합니다.</p>}
      {detail.state === 'REVIEW_PENDING' && conditional && <ConditionsForm
        key={`${detail.id}:${detail.reviewVersion}:${detail.dryRun?.simulationId}`}
        detail={detail} busy={busy} onCommand={onCommand}/>}
    </>}
    {detail.state === 'REVIEW_PENDING' && !conditional && <DecisionBar key={detail.id}
      detail={detail} busy={busy} onCommand={onCommand}
      locked={risk?.recommendation !== 'APPROVE' || !reviewActionAvailable(detail, 'APPROVE')}/>}
    {approval && <div className="copilot-approval">
      <strong>{approval.action === 'APPROVE_WITH_CONDITIONS' ? '조건부 승인 완료' : '승인 완료'}</strong>
      {phase === 2 && <p className="copilot-note">이 환경은 승인까지 지원합니다. 카나리는 Phase&nbsp;3에서 별도로 시작합니다.</p>}
      <dl className="copilot-approval-meta">
        <dt>승인자</dt><dd>{approval.approverRef}</dd>
        <dt>승인 시각</dt>
        <dd><time className="review-mono" dateTime={approval.createdAt}>{approvalTime(approval.createdAt)} KST</time></dd>
        {!detail.executionId && <>
          <dt>시작 요청 기한</dt>
          <dd><time className="review-mono" dateTime={approval.expiresAt}>{approvalTime(approval.expiresAt)} KST</time></dd>
        </>}
      </dl>
      <ExposureTimeline conditions={approval.conditions}/>
      <RollbackSummary conditions={approval.conditions}/>
      {detail.executionId && detail.riskAssessment && <details className="copilot-current-risk">
        <summary>현재 시점의 재검토 결과</summary>
        <p className="copilot-note">지금 같은 요청을 다시 검토할 때의 권고입니다. 기존 승인과 실행 기록은 유지됩니다.</p>
        <strong>{recommendationNames[detail.riskAssessment.recommendation]}</strong>
        <ul>{detail.riskAssessment.keyEvidence.map((item, index) => <li key={index}>{item.description}</li>)}</ul>
      </details>}
    </div>}
    {actions.length > 0 && <AdditionalActions key={`${detail.id}:${detail.reviewVersion}`} actions={actions} busy={busy} onCommand={onCommand}/>}
  </section>;
}

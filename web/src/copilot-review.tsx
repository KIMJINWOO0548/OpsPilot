import {useState, type FormEvent, type MouseEvent} from 'react';
import {ReviewIcon} from './review-icons';
import {reviewActionAvailable, type CopilotDetail, type ReviewCommand, type ReviewConditions, type SourcePin} from './copilot-api';
import {approvalTime, conditionErrors, conditionFields, defaultConditions, rollbackSummary} from './copilot-conditions';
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
const commandNames = {REJECT: '반려', DEFER: '보류', HANDOVER: '담당 인계', CANCEL: '요청 취소', REOPEN: '검토 재개'};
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
      <div><dt>적용 시간</dt><dd>{summary.ttl}</dd></div>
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
  return <figure className="copilot-exposure" aria-label="적용 후 자동 원복 시간">
    <figcaption><span>적용 시작</span><strong>최대 {ttl % 60 === 0 ? `${ttl / 60}분` : `${ttl}초`} 후 원복</strong></figcaption>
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
    <p>{monitoring ? `${window}초마다 집계` : '시간 만료 시에만 원복'}{showDeadline && <span>관측 기한 {deadline}초</span>}</p>
  </figure>;
}

function ConditionsForm({disabled, onConfirm}: {disabled: boolean; onConfirm: (conditions: ReviewConditions) => void}) {
  const [conditions, setConditions] = useState(defaultConditions);
  const errors = conditionErrors(conditions);
  const invalid = Object.keys(errors).length > 0;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled) return;
    const current = conditionsFrom(event.currentTarget);
    setConditions(current);
    if (!Object.keys(conditionErrors(current)).length) onConfirm(current);
  }

  return <form className="copilot-review-form copilot-conditions" onSubmit={submit}
    onInput={event => setConditions(conditionsFrom(event.currentTarget))}>
    <fieldset disabled={disabled}>
      <legend>조건부 승인 설정</legend>
      {invalid ? <p className="copilot-exposure copilot-exposure-error">입력 오류를 수정하면 원복 시간을 확인할 수 있습니다.</p> :
        <ExposureTimeline conditions={conditions}/>}
      <div className="copilot-fields copilot-condition-fields">
        {conditionFields.map(({name, label, min, max, optional}) => {
          const id = `copilot-${name}`;
          return <div key={name}>
            <label htmlFor={id}>{label}</label>
            <input id={id} name={name} type="number" min={min} max={max} step={1} required={!optional}
              defaultValue={defaultConditions[name] ?? ''} aria-invalid={!!errors[name]}
              aria-describedby={errors[name] ? `${id}-error` : optional ? 'copilot-threshold-help' : undefined}/>
            {errors[name] && <p id={`${id}-error`} className="copilot-condition-error" role="alert">{errors[name]}</p>}
          </div>;
        })}
      </div>
      <p className="copilot-note" id="copilot-threshold-help">100bp는 1%입니다. 임계치를 비우면 해당 조건을 사용하지 않습니다.</p>
      <div aria-live="polite" aria-atomic="true">{!invalid && <RollbackSummary conditions={conditions}/>}</div>
      <div className="copilot-form-footer"><button className="copilot-primary" type="submit" disabled={invalid}>
        <ReviewIcon name={disabled || invalid ? 'lock' : 'check'} size={15}/>조건부 승인
      </button></div>
    </fieldset>
  </form>;
}

function AdditionalActions({actions, busy, onCommand}: {actions: Command[]; busy: boolean; onCommand: (command: ReviewCommand) => void}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const action = String(form.get('action')) as Command;
    if (!actions.includes(action)) return;
    const reason = String(form.get('reason') ?? '').trim();
    if (action === 'REJECT' || action === 'DEFER') onCommand({path: 'decision', payload: {action, reason}});
    else if (action === 'HANDOVER') onCommand({path: 'handover', payload: {assigneeRef: String(form.get('assigneeRef') ?? '').trim(), reason}});
    else onCommand({path: action === 'CANCEL' ? 'cancel' : 'reopen', payload: {reason}});
  }

  return <div className="copilot-review-actions">{actions.map(action => <details key={action}>
    <summary>{commandNames[action]}</summary>
    <form className="copilot-review-form" onSubmit={submit}>
      <fieldset disabled={busy} aria-label={commandNames[action]}>
        <input type="hidden" name="action" value={action}/>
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

export function CopilotReview({detail, phase, busy, onCommand, onSource}: Args) {
  // A new simulation against a changed target cannot describe a past approval.
  const risk = detail.executionId ? null : detail.riskAssessment;
  const checklist = detail.checklist;
  const approval = detail.approval;
  const actions = (Object.keys(commandNames) as Command[]).filter(action => reviewActionAvailable(detail, action));
  const canCheck = reviewActionAvailable(detail, 'CHECKLIST');

  return <section className="copilot-card copilot-review-panel" aria-labelledby="copilot-review-title">
    <header className="copilot-card-heading"><h2 id="copilot-review-title" tabIndex={-1}>
      <ReviewIcon name={approval ? 'receipt' : 'shield'} size={18}/>{approval ? '승인 기록' : '승인 검토'}</h2>
      {risk && <span className="copilot-tag" data-risk-level={risk.riskLevel}>
        <i aria-hidden="true"><i/><i/><i/></i>{risk.riskLevel === 'High' ? '고위험' : risk.riskLevel === 'Medium' ? '중위험' : '저위험'}</span>}
    </header>
    {!approval && detail.assigneeRef && <p className="copilot-note">검토 담당자 {detail.assigneeRef}</p>}
    {!risk && !approval && <p className="copilot-note">{detail.executionId ? '현재 권한으로 승인 근거를 확인할 수 없습니다.' : '영향도를 계산하면 위험 등급과 권고를 확인할 수 있습니다.'}</p>}
    {risk && <>
      <div className="copilot-verdict"><ReviewIcon name={risk.recommendation === 'HOLD' ? 'lock' : 'spark'} size={21}/>
        {recommendationNames[risk.recommendation]}</div>
      {risk.keyEvidence.length > 0 && <ul className="copilot-review-evidence" aria-label="핵심 근거">
        {risk.keyEvidence.slice(0, 3).map(({reasonCode, description, pin}, index) => <li key={`${reasonCode}:${index}`}>
          <span>{description}</span>{pin && <button type="button" className="copilot-quiet" onClick={event => onSource(event, pin)} aria-label={`원문 열기 ${pin.sourceId}`}>
            <ReviewIcon name="file" size={15}/>{pin.sourceId}</button>}
        </li>)}
      </ul>}
      {risk.requiredConditions.length > 0 && <p className="copilot-note copilot-requirements"><ReviewIcon name="shield" size={15}/>{risk.requiredConditions.map(code => conditionNames[code] ?? code).join(' · ')}</p>}
      {detail.state === 'REVIEW_PENDING' && detail.reviewGate === 'CHECKLIST_REQUIRED' && !canCheck && <p className="copilot-note">독립 승인자의 항목별 확인이 필요합니다.</p>}
      {detail.state === 'REVIEW_PENDING' && risk.riskLevel === 'High' && checklist && checklist.items.length > 0 && <fieldset className="copilot-checklist" disabled={busy || !canCheck}>
        <legend>승인 전 필수 확인 <span className="review-mono">{checklist.items.filter(item => item.confirmed).length} / {checklist.items.length}</span></legend>
        {checklist.items.map(item => <label key={item.id}>
          <input type="checkbox" checked={item.confirmed} disabled={item.confirmed} onChange={() => onCommand({
            path: 'checklist', payload: {checklistDefinitionId: checklist.definitionId, itemId: item.id},
          })}/>
          <span>{checklistNames[item.id] ?? item.id}</span>
        </label>)}
      </fieldset>}
      {detail.state === 'REVIEW_PENDING' && risk.recommendation === 'APPROVE' && <button className="copilot-primary" type="button"
        disabled={busy || !reviewActionAvailable(detail, 'APPROVE')} onClick={() => onCommand({path: 'decision', payload: {action: 'APPROVE'}})}>승인</button>}
      {detail.state === 'REVIEW_PENDING' && risk.recommendation === 'APPROVE_WITH_CONDITIONS' && <ConditionsForm
        key={detail.reviewVersion} disabled={busy || !reviewActionAvailable(detail, 'APPROVE_WITH_CONDITIONS')}
        onConfirm={conditions => onCommand({path: 'decision', payload: {action: 'APPROVE_WITH_CONDITIONS', conditions}})}/>}
    </>}
    {approval && <div className="copilot-approval">
      <strong>{approval.action === 'APPROVE_WITH_CONDITIONS' ? '조건부 승인 완료' : '승인 완료'}</strong>
      <p className="copilot-note">승인자 {approval.approverRef} · <time className="review-mono" dateTime={approval.createdAt}>{approvalTime(approval.createdAt)} KST</time></p>
      {!detail.executionId && <p className="copilot-note">시작 요청 기한 <time className="review-mono" dateTime={approval.expiresAt}>{approvalTime(approval.expiresAt)} KST</time></p>}
      <ExposureTimeline conditions={approval.conditions}/>
      <RollbackSummary conditions={approval.conditions}/>
      {detail.executionId && detail.riskAssessment && <details className="copilot-current-risk">
        <summary>현재 시점의 재검토 결과</summary>
        <p className="copilot-note">지금 같은 요청을 다시 검토할 때의 권고입니다. 기존 승인과 실행 기록은 유지됩니다.</p>
        <strong>{recommendationNames[detail.riskAssessment.recommendation]}</strong>
        <ul>{detail.riskAssessment.keyEvidence.map((item, index) => <li key={index}>{item.description}</li>)}</ul>
      </details>}
      {phase === 2 && <p className="copilot-note">승인 기록이 보존되었습니다. 카나리 실행은 다음 단계에서 제공됩니다.</p>}
    </div>}
    {actions.length > 0 && <AdditionalActions actions={actions} busy={busy} onCommand={onCommand}/>}
  </section>;
}

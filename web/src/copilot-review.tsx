import {useState, type FormEvent, type MouseEvent} from 'react';
import {ReviewIcon} from './review-icons';
import {reviewActionAvailable, type CopilotDetail, type ReviewCommand, type ReviewConditions, type SourcePin} from './copilot-api';
import {approvalTime, conditionErrors, conditionFields, defaultConditions, rollbackSummary} from './copilot-conditions';
import './copilot-conditions.css';

const recommendationNames = {
  APPROVE: '승인 권고', APPROVE_WITH_CONDITIONS: '조건부 승인 권고', HOLD: '보류 권고',
};
const conditionNames: Record<string, string> = {
  LOCAL_CANARY: '격리된 카나리', EXPOSURE_LIMIT: '노출 시간 제한', VERIFIED_ROLLBACK: '검증된 원복 범위',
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
      <div><dt>활성 TTL</dt><dd>{summary.ttl}</dd></div>
      <div><dt>관측 기준</dt><dd>{summary.observation}</dd></div>
      <div><dt>오류율</dt><dd>{summary.errorRate}</dd></div>
      <div><dt>EIE 충돌</dt><dd>{summary.conflict}</dd></div>
    </dl>
  </div>;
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
      <div className="copilot-form-footer"><button className="copilot-primary" type="submit" disabled={invalid}>조건부 승인</button></div>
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
    <header className="copilot-card-heading"><h2 id="copilot-review-title">{approval ? '승인 기록' : '승인 검토'}</h2>
      {risk && <span className="copilot-tag" data-risk-level={risk.riskLevel}>{risk.riskLevel} · {recommendationNames[risk.recommendation]}</span>}
    </header>
    {!approval && detail.assigneeRef && <p className="copilot-note">검토 담당자 {detail.assigneeRef}</p>}
    {!risk && !approval && <p className="copilot-note">{detail.executionId ? '현재 권한으로 승인 근거를 확인할 수 없습니다.' : '영향도를 계산한 뒤 위험 권고를 확인할 수 있습니다.'}</p>}
    {risk && <>
      {risk.keyEvidence.length > 0 && <ul className="copilot-review-evidence" aria-label="핵심 근거">
        {risk.keyEvidence.slice(0, 3).map(({reasonCode, description, pin}, index) => <li key={`${reasonCode}:${index}`}>
          <span>{description}</span>{pin && <button type="button" className="copilot-quiet" onClick={event => onSource(event, pin)} aria-label={`원문 열기 ${pin.sourceId}`}>
            <ReviewIcon name="file" size={15}/>{pin.sourceId}</button>}
        </li>)}
      </ul>}
      {risk.requiredConditions.length > 0 && <p className="copilot-note">필수 조건 {risk.requiredConditions.map(code => conditionNames[code] ?? code).join(' · ')}</p>}
      {detail.state === 'REVIEW_PENDING' && risk.riskLevel === 'High' && detail.reviewGate === 'CHECKLIST_REQUIRED' && <p className="copilot-note">{canCheck ? '세 항목을 확인한 뒤 조건부 승인을 진행하세요.' : '독립 승인자의 항목별 확인이 필요합니다.'}</p>}
      {detail.state === 'REVIEW_PENDING' && risk.riskLevel === 'High' && checklist && checklist.items.length > 0 && <fieldset className="copilot-checklist" disabled={busy || !canCheck}>
        <legend>고위험 확인 · {checklist.items.filter(item => item.confirmed).length}/{checklist.items.length}</legend>
        {checklist.items.map(item => <label key={item.id}>
          <input type="checkbox" checked={item.confirmed} disabled={item.confirmed} onChange={() => onCommand({
            path: 'checklist', payload: {checklistDefinitionId: checklist.definitionId, itemId: item.id},
          })}/>
          {checklistNames[item.id] ?? item.id}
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

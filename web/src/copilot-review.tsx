import {type FormEvent, type MouseEvent} from 'react';
import {formatTime} from './helpers';
import {ReviewIcon} from './review-icons';
import {reviewActionAvailable, type CopilotDetail, type ReviewCommand, type ReviewConditions, type SourcePin} from './copilot-api';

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

function conditionsFrom(form: FormData): ReviewConditions {
  const optional = (key: string) => form.get(key) === '' ? null : Number(form.get(key));
  return {
    activeTtlSeconds: Number(form.get('activeTtlSeconds')),
    observationWindowSeconds: Number(form.get('observationWindowSeconds')),
    observationTimeoutSeconds: Number(form.get('observationTimeoutSeconds')),
    minimumSamples: Number(form.get('minimumSamples')),
    errorThresholdBps: optional('errorThresholdBps'),
    conflictThreshold: optional('conflictThreshold'),
  };
}

function ConditionsForm({disabled, onConfirm}: {disabled: boolean; onConfirm: (conditions: ReviewConditions) => void}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onConfirm(conditionsFrom(new FormData(event.currentTarget)));
  }

  return <form className="copilot-review-form" onSubmit={submit}>
    <fieldset disabled={disabled}>
      <legend>조건부 승인 설정</legend>
      <div className="copilot-fields copilot-condition-fields">
        <label>활성 TTL (초)<input name="activeTtlSeconds" type="number" min={30} max={3600} defaultValue={600} required/></label>
        <label>관측 창 (초)<input name="observationWindowSeconds" type="number" min={1} max={3600} defaultValue={60} required/></label>
        <label>관측 기한 (초)<input name="observationTimeoutSeconds" type="number" min={1} max={3600} defaultValue={180} required/></label>
        <label>최소 관측 수<input name="minimumSamples" type="number" min={1} max={200} defaultValue={20} required/></label>
        <label>오류율 임계치 (bp)<input name="errorThresholdBps" type="number" min={0} max={10000} defaultValue={500}/></label>
        <label>EIE 충돌 임계치<input name="conflictThreshold" type="number" min={0} max={100} defaultValue={0}/></label>
      </div>
      <p className="copilot-note">비워 둔 임계치는 원복 조건에 포함되지 않습니다.</p>
      <div className="copilot-form-footer"><button className="copilot-primary" type="submit">조건부 승인</button></div>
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
  const risk = detail.riskAssessment;
  const checklist = detail.checklist;
  const approval = detail.approval;
  const actions = (Object.keys(commandNames) as Command[]).filter(action => reviewActionAvailable(detail, action));
  const canCheck = reviewActionAvailable(detail, 'CHECKLIST');

  return <section className="copilot-card" aria-labelledby="copilot-review-title">
    <header className="copilot-card-heading"><h2 id="copilot-review-title">승인 검토</h2>
      {risk && <span className="copilot-tag" data-risk-level={risk.riskLevel}>{risk.riskLevel} · {recommendationNames[risk.recommendation]}</span>}
    </header>
    {detail.assigneeRef && <p className="copilot-note">검토 담당자 {detail.assigneeRef}</p>}
    {!risk && !approval && <p className="copilot-note">영향도를 계산한 뒤 서버의 위험 권고를 확인할 수 있습니다.</p>}
    {risk && <>
      {risk.keyEvidence.length > 0 && <ul className="copilot-review-evidence" aria-label="핵심 근거">
        {risk.keyEvidence.slice(0, 3).map(({reasonCode, description, pin}, index) => <li key={`${reasonCode}:${index}`}>
          <span>{description}</span>{pin && <button type="button" className="copilot-quiet" onClick={event => onSource(event, pin)} aria-label={`원문 열기 ${pin.sourceId}`}>
            <ReviewIcon name="file" size={15}/>{pin.sourceId}</button>}
        </li>)}
      </ul>}
      {risk.requiredConditions.length > 0 && <p className="copilot-note">필수 조건 {risk.requiredConditions.map(code => conditionNames[code] ?? code).join(' · ')}</p>}
      {detail.state === 'REVIEW_PENDING' && risk.riskLevel === 'High' && detail.reviewGate === 'CHECKLIST_REQUIRED' && <p className="copilot-note">세 확인 항목을 완료하면 조건부 승인 여부를 결정할 수 있습니다.</p>}
      {detail.state === 'REVIEW_PENDING' && risk.riskLevel === 'High' && checklist && checklist.items.length > 0 && <fieldset className="copilot-checklist" disabled={busy || !canCheck}>
        <legend>고위험 확인</legend>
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
      <p className="copilot-note">{approval.approverRef} · 승인 만료 <time dateTime={approval.expiresAt}>{formatTime(approval.expiresAt)} KST</time></p>
      <p className="copilot-note">TTL {approval.conditions.activeTtlSeconds}초 · 관측 창 {approval.conditions.observationWindowSeconds}초 · 최소 관측 {approval.conditions.minimumSamples}건</p>
      {phase === 2 && <p className="copilot-note">승인 기록이 보존되었습니다. 카나리 실행은 다음 단계에서 제공됩니다.</p>}
    </div>}
    {actions.length > 0 && <AdditionalActions actions={actions} busy={busy} onCommand={onCommand}/>}
  </section>;
}

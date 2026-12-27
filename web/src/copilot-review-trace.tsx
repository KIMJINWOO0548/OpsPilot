import type {CopilotDetail, ImpactTraceNode, ReviewEvent} from './copilot-api';
import {approvalTime, rollbackSummary} from './copilot-conditions';
import {ReviewIcon} from './review-icons';
import './copilot-review-trace.css';

const eventLabel: Record<ReviewEvent['kind'], string> = {
  HANDOVER: '담당 인계', CANCEL: '요청 취소', REOPEN: '검토 재개', REJECT: '반려',
  DEFER: '담당자 보류', APPROVE: '승인', APPROVE_WITH_CONDITIONS: '조건부 승인',
};

function PastApproval({approval}: {approval: NonNullable<ReviewEvent['approval']>}) {
  const summary = rollbackSummary(approval.conditions);
  return <details className="review-past-approval">
    <summary>승인 당시 원복 조건</summary>
    <dl>
      <div><dt>적용 기한</dt><dd>{summary.ttl}</dd></div>
      <div><dt>관측 기준</dt><dd>{summary.observation}</dd></div>
      <div><dt>오류율</dt><dd>{summary.errorRate}</dd></div>
      <div><dt>규정 충돌</dt><dd>{summary.conflict}</dd></div>
    </dl>
  </details>;
}

function Decision({event}: {event: ReviewEvent}) {
  return <li>
    <div className="review-event-line">
      <strong>{eventLabel[event.kind]}</strong>
      {event.approvalRevoked && <span className="review-revoked">기존 승인 회수</span>}
      <span className="review-mono">v{event.reviewVersion}</span>
    </div>
    <div className="review-event-meta">
      {event.actorRef && <span>{event.actorRef}</span>}
      {event.assigneeRef && <span><ReviewIcon name="arrow" size={13}/> {event.assigneeRef}</span>}
      <time dateTime={event.occurredAt} className="review-mono">{approvalTime(event.occurredAt)} KST</time>
    </div>
    {event.reason && <p dir="auto">{event.reason}</p>}
    {event.approval && <PastApproval approval={event.approval}/>}
  </li>;
}

export function ReviewHistory({detail}: {detail: CopilotDetail}) {
  const history = detail.reviewHistory;
  const count = history?.items.length ?? 0;
  const computed = detail.dryRun?.computedAt;
  return <details className="review-events" open>
    <summary>
      <ReviewIcon name="history" size={16}/>
      감사 로그
      <span>{count ? `검토 ${count}건${history?.truncated ? ' 이상' : ''}` : '최신순'}</span>
      <ReviewIcon name="chevron" size={15}/>
    </summary>
    {!!history?.items.length && <ol aria-label="검토 이력">
      {history.items.map(event => <Decision key={event.reviewVersion} event={event}/>)}
    </ol>}
    <ol className="review-origins" aria-label="요청 기록">
      {computed && <li><strong>영향도 계산</strong>
        <time className="review-mono" dateTime={computed}>{approvalTime(computed)} KST</time>
      </li>}
      <li><strong>요청 등록</strong>{detail.requesterRef && <span>{detail.requesterRef}</span>}
        <time className="review-mono" dateTime={detail.createdAt}>{approvalTime(detail.createdAt)} KST</time>
      </li>
    </ol>
    {count > 0 && <p className="copilot-note">현재 계산과 연결된 {history?.truncated ? '최근 20건의 ' : ''}검토 기록입니다. 사유와 승인 조건은 권한이 확인된 담당자에게만 보입니다.</p>}
  </details>;
}

export function ImpactTrace({nodes}: {nodes?: ImpactTraceNode[] | null}) {
  if (!nodes || nodes.length < 2) return null;
  const affected = nodes.filter(node => node.depth > 0);
  const critical = affected.filter(node => node.critical).length;
  return <details className="impact-route" open={affected.length <= 4}>
    <summary>
      <ReviewIcon name="branches" size={16}/>
      영향 경로
      <span>하위 대상 {affected.length}개{critical > 0 && <strong> · 중요 {critical}개</strong>}</span>
      <ReviewIcon name="chevron" size={15}/>
    </summary>
    <ol aria-label="요청 시점의 영향 경로">
      {affected.map(node => <li key={node.ref}>
        <span>{node.depth}단계</span>
        <div>
          <code>{node.parentRef}</code><ReviewIcon name="arrow" size={14}/><code>{node.ref}</code>
          {node.critical && <strong>중요</strong>}
        </div>
      </li>)}
    </ol>
    <p className="copilot-note">요청 시점의 의존 관계에서 대상별로 가장 짧은 경로 하나씩만 표시합니다.</p>
  </details>;
}

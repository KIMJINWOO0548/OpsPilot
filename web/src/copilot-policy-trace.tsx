import type {MouseEvent} from 'react';
import {policyChanges, policySource, type PolicyPoint, type PolicyTrace, type SourcePin} from './copilot-api';
import {approvalTime} from './copilot-conditions';
import {actionLabel, label} from './helpers';
import {ReviewIcon} from './review-icons';
import './copilot-policy-trace.css';

type Props = {
  trace: PolicyTrace;
  permission: boolean;
  approved: boolean;
  selectedPin?: string;
  onSource: (event: MouseEvent<HTMLButtonElement>, pin: SourcePin) => void;
};

const cause = {
  CONSISTENT: '',
  CONTRADICTORY_ACTIONS: '유효한 규정이 서로 다른 조치를 지시합니다.',
  PRECEDENCE_CYCLE: '규정 대체 관계가 순환합니다. 우선할 지침을 확정할 수 없습니다.',
  STALE: '이 시점에 유효한 규정이 없습니다.',
  INSUFFICIENT: '열람할 수 있는 근거가 부족합니다.',
};
const fields = {state: '판정', action: '조치', reason: '사유', pins: '인용'};

function Timestamp({at}: {at: string}) {
  return <time className="review-mono" dateTime={at}>{approvalTime(at)} KST</time>;
}

function Point({title, point, previous, selectedPin, onSource}: Pick<Props, 'selectedPin' | 'onSource'> & {
  title: string; point: PolicyPoint; previous?: PolicyPoint;
}) {
  const changes = previous ? policyChanges(previous, point) : [];
  const sameTime = point.effectiveAt === point.knownAsOf;
  return <li data-verdict={point.state}>
    <div className="policy-point-title">
      <strong>{title}</strong>
      <span>{label(point.state)}{point.action && <> · {actionLabel(point.action)}</>}</span>
    </div>
    <div className="policy-point-clocks">
      {sameTime ? <span>유효·관측 <Timestamp at={point.effectiveAt}/></span> : <>
        <span>유효 <Timestamp at={point.effectiveAt}/></span>
        <span>관측 <Timestamp at={point.knownAsOf}/></span>
      </>}
    </div>
    {changes.length > 0 && <p className="policy-delta">{changes.map(field => fields[field]).join('·')} 변경</p>}
    {cause[point.reasonCode] && <p className="policy-cause">{cause[point.reasonCode]}</p>}
    {!point.pins.length && <span className="copilot-missing">근거 없음</span>}
    {point.pins.length > 0 && <div className="policy-pins">{point.pins.map(pin => {
      const instruction = actionLabel(pin.instruction);
      return <button key={pin.pinId} type="button" className="copilot-quiet"
        aria-label={`원문 열기 ${pin.sourceId} · v${pin.sourceVersion} · ${title} · ${instruction} · ${pin.locator}`}
        aria-current={pin.pinId === selectedPin ? 'true' : undefined}
        onClick={event => onSource(event, pin)}>
        <ReviewIcon name="file" size={14}/>
        <span>{pin.sourceId} · v{pin.sourceVersion}{point.state === 'CONFLICT' && <> · {instruction}</>}
          {pin.cycleMember && <strong> · 순환</strong>}</span>
      </button>;
    })}</div>}
  </li>;
}

export function PolicyTimeline({trace, permission, approved, selectedPin, onSource}: Props) {
  const {requested, reobserved, current} = trace;
  const observation = policyChanges(requested, reobserved).length > 0;
  const effective = policyChanges(reobserved, current).length > 0;
  const attention = current.state !== 'SUPPORTED';
  const summary = observation && effective ? '두 차례 변경' :
    observation ? '관측 시점에 따라 변경' : effective ? '유효 시점에 따라 변경' :
    attention ? label(current.state) : '변화 없음';
  const sourceProps = {onSource, selectedPin};
  return <details className="copilot-policy-trace" open={attention || observation || effective}>
    <summary>
      <ReviewIcon name="history"/>
      <strong>점검 우선순위 · 시점 비교</strong>
      <span data-attention={attention}>{summary}</span>
      <ReviewIcon name="chevron"/>
    </summary>
    {permission && <p className="copilot-note">이 규정은 점검 순서를 정합니다. 읽기 권한이 바뀌는 역할은 ‘변경 영향도’에서 확인하세요.</p>}
    {approved && <p className="copilot-note">현재 열람 범위로 다시 계산한 결과입니다. 승인 기록은 유지됩니다.</p>}
    <ol aria-label="점검 우선순위의 판정 변화">
      <Point title="요청 당시" point={requested} {...sourceProps}/>
      <Point title="현재 근거로 본 요청 당시" point={reobserved} previous={requested} {...sourceProps}/>
      <Point title="현재 적용" point={current} previous={reobserved} {...sourceProps}/>
    </ol>
  </details>;
}

export function PolicySourceDetails({trace, source}: {trace?: PolicyTrace | null; source: SourcePin}) {
  const pin = policySource(trace, source);
  if (!pin) return null;
  return <dl className="policy-source-details">
    <div><dt>점검 지침</dt><dd>{actionLabel(pin.instruction)}</dd></div>
    <div><dt>기록</dt><dd><Timestamp at={pin.recordedAt}/></dd></div>
    <div><dt>유효 시작</dt><dd><Timestamp at={pin.validFrom}/></dd></div>
    <div><dt>만료</dt><dd>{pin.validTo ? <Timestamp at={pin.validTo}/> : '종료일 미지정'}</dd></div>
  </dl>;
}

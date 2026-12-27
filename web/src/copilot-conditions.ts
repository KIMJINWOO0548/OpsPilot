import type {ReviewConditions} from './copilot-api';

export const defaultConditions: ReviewConditions = {
  activeTtlSeconds: 600, observationWindowSeconds: 60, observationTimeoutSeconds: 180,
  minimumSamples: 20, errorThresholdBps: 500, conflictThreshold: 0,
};

type Field = {name: keyof ReviewConditions; label: string; min: number; max: number; optional?: boolean};

export const conditionFields: Field[] = [
  {name: 'activeTtlSeconds', label: '원복 기준 시간 (초)', min: 30, max: 3600},
  {name: 'observationWindowSeconds', label: '집계 구간 (초)', min: 1, max: 3600},
  {name: 'observationTimeoutSeconds', label: '관측 기한 (초)', min: 1, max: 3600},
  {name: 'minimumSamples', label: '최소 작업 수 (건)', min: 1, max: 200},
  {name: 'errorThresholdBps', label: '오류율 임계치 (bp)', min: 0, max: 10000, optional: true},
  {name: 'conflictThreshold', label: '규정 충돌 임계치 (건)', min: 0, max: 100, optional: true},
];

export function sameConditions(draft: ReviewConditions, confirmed?: ReviewConditions | null) {
  return !!confirmed && conditionFields.every(({name}) => draft[name] === confirmed[name]);
}

export function conditionErrors(conditions: ReviewConditions) {
  const errors: Partial<Record<keyof ReviewConditions, string>> = {};
  for (const {name, min, max, optional} of conditionFields) {
    const value = conditions[name];
    if (optional && value === null) continue;
    if (value === null || !Number.isInteger(value) || value < min || value > max) {
      errors[name] = `${min}~${max} 사이의 정수를 입력하세요.`;
    }
  }
  const limit = Math.min(conditions.activeTtlSeconds, conditions.observationTimeoutSeconds);
  if (!errors.activeTtlSeconds && !errors.observationTimeoutSeconds && conditions.observationWindowSeconds > limit) {
    errors.observationWindowSeconds = `원복 기준과 관측 기한에 맞춰 집계 구간을 ${limit}초 이하로 줄이세요.`;
  }
  return errors;
}

export function rollbackSummary(conditions: ReviewConditions) {
  const {activeTtlSeconds, observationWindowSeconds, observationTimeoutSeconds, minimumSamples,
    errorThresholdBps, conflictThreshold} = conditions;
  const required = [];
  if (errorThresholdBps !== null) required.push('최소 표본을 채운 집계 구간이');
  if (conflictThreshold !== null) required.push('EIE 판정이');
  const deadline = observationTimeoutSeconds > activeTtlSeconds
    ? `관측 기한 ${observationTimeoutSeconds}초 전에 적용 기한(TTL) 만료`
    : `${observationTimeoutSeconds}초까지 ${required.join(' 없거나 ')} 없으면 원복`;
  let errorRate = '사용 안 함';
  if (errorThresholdBps !== null) {
    // The worker compares errors * 10_000 > threshold * samples, strictly.
    const firstBreach = Math.floor(errorThresholdBps * minimumSamples / 10_000) + 1;
    const example = firstBreach > minimumSamples ? ' 불가' : ` · ${minimumSamples}건 중 ${firstBreach}건부터`;
    errorRate = `구간당 ${minimumSamples}건 이상에서 ${errorThresholdBps / 100}% 초과${example}`;
  }
  return {
    ttl: `적용 시작 ${activeTtlSeconds}초 후 만료`,
    observation: required.length ? `${observationWindowSeconds}초씩 집계 · ${deadline}` : '사용 안 함 · 시간 만료 시 원복',
    errorRate,
    conflict: conflictThreshold === null ? '사용 안 함' : `구간당 ${conflictThreshold + 1}건부터 · 규정 일치·충돌 판정만 집계`,
  };
}

const kst = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
});

export function approvalTime(value: string) {
  return kst.format(new Date(value));
}

export function appliedDuration(start: string | null, end: string | null) {
  if (!start || !end) return null;
  const elapsed = Date.parse(end) - Date.parse(start);
  if (!Number.isFinite(elapsed) || elapsed < 0) return null;
  if (elapsed < 1000) return '1초 미만';
  const seconds = Math.round(elapsed / 1000);
  const minutes = Math.floor(seconds / 60);
  const parts = [minutes && `${minutes}분`, seconds % 60 && `${seconds % 60}초`].filter(Boolean);
  return (elapsed % 1000 ? '약 ' : '') + parts.join(' ');
}

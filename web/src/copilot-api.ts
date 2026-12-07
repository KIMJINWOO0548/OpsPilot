const root = '/api/v2';

export type Operation = {
  assetId: string;
  targetRef: string;
  claimKeys: string[];
} & (
  | {kind: 'CONFIG'; operationId: 'set_alert_interval'; params: {minutes: number}}
  | {kind: 'SQL'; operationId: 'set_fixture_service_tier'; params: {tier: 'standard' | 'enhanced'}}
  | {kind: 'PERMISSION'; operationId: 'set_fixture_role_read'; params: {roleRef: string; allowed: boolean}}
);

export type ChangeSpec = Operation & {reason: string};
export type ChangeInput = ChangeSpec & {effectiveAt: string; knownAsOf: string};
export type Capabilities = {phase: number; version: string | number; enabledActions: string[]};

export type Count = {
  unit: string;
  value: number | null;
  estimateKind: 'EXACT_IN_SNAPSHOT' | 'ESTIMATE' | 'UNKNOWN';
  lowerBound?: number | null;
  upperBound?: number | null;
};

export type SourcePin = {
  pinId: string;
  evidenceId: string;
  sourceId: string;
  sourceVersion: string | number;
  locator: string;
  checksum: string;
};

export type Source = SourcePin & {text: string};

export type DryRun = {
  simulationId: string;
  simulationDigest: string;
  coverage: string;
  counts: Count[];
  diff: {targetRef: string; category: string; before: unknown; after: unknown}[];
  scenarioFindings: {
    scenarioId: string;
    claimKey: string;
    effectiveAt: string;
    assumption: string;
    state: string;
    baselineState: string;
    reason: string;
    pins: SourcePin[];
  }[];
  history: {matchedCount: number; successful: number; failed: number; recovered: number; periodDays: number; status: string};
};

export type CopilotRow = {id: string; state: string; createdAt: string; spec: ChangeSpec};
export type CopilotDetail = CopilotRow & {
  effectiveAt: string;
  knownAsOf: string;
  requestRevision: number;
  reviewVersion: number;
  dryRun: DryRun | null;
  dryRunStatus: string;
  reviewGate: string;
  allowedActions: string[];
  reasonCodes: string[];
};

type ObservedCitation = {evidence_id: string; source_id: string; source_version: number | string; locator: string};
type ObservedAnalysis = {state: string; effective_at: string; known_as_of: string; recommended_action?: string};
export type Comparison = {items: {
  claimKey: string;
  before: ObservedAnalysis;
  after: ObservedAnalysis;
  changed: boolean;
  changes: {added_citations: ObservedCitation[]; removed_citations: ObservedCitation[]};
}[]};

export class CopilotApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function read<T>(path: string, signal: AbortSignal, csrfToken: string, write?: {key: string; body: unknown}) {
  const response = await fetch(`${root}${path}`, {
    signal,
    credentials: 'same-origin',
    cache: 'no-store',
    method: write ? 'POST' : 'GET',
    headers: write ? {
      'Content-Type': 'application/json',
      'X-CSRF-Token': csrfToken,
      'Idempotency-Key': write.key,
    } : undefined,
    body: write ? JSON.stringify(write.body) : undefined,
  });
  const data = await response.json().catch(() => null);
  if (response.ok && data !== null) return data as T;
  const message = ({
    401: '세션이 만료되었습니다. 다시 로그인하세요.',
    403: '현재 계정으로 이 작업을 수행할 수 없습니다.',
    404: '현재 열람할 수 없는 요청 또는 근거입니다.',
    409: '저장 상태가 바뀌었습니다. 최신 상태를 다시 열었습니다.',
    422: '변경 조건과 관측 시점을 확인하세요.',
  } as Record<number, string>)[response.status] ?? '서버 응답을 확인할 수 없습니다. 다시 조회하세요.';
  throw new CopilotApiError(response.status, message);
}

export function capabilities(signal: AbortSignal) {
  return read<Capabilities>('/capabilities', signal, '');
}

export function copilotClient(csrfToken: string) {
  const collection = '/change-requests';
  const route = (id: string) => `${collection}/${encodeURIComponent(id)}`;
  const get = <T>(path: string, signal: AbortSignal) => read<T>(path, signal, csrfToken);
  const post = <T>(path: string, body: unknown, key: string, signal: AbortSignal) => (
    read<T>(path, signal, csrfToken, {body, key})
  );
  return {
    catalog: (signal: AbortSignal) => get<{items: Operation[]}>('/catalog', signal),
    list: (signal: AbortSignal, cursor?: string) => get<{items: CopilotRow[]; nextCursor: string | null}>(
      cursor ? `${collection}?${new URLSearchParams({cursor})}` : collection, signal,
    ),
    detail: (id: string, signal: AbortSignal) => get<CopilotDetail>(route(id), signal),
    create: (body: ChangeInput, key: string, signal: AbortSignal) => post<CopilotDetail>(collection, body, key, signal),
    dryRun: (id: string, requestRevision: number, key: string, signal: AbortSignal) => (
      post<DryRun>(`${route(id)}/dry-runs`, {requestRevision}, key, signal)
    ),
    source: (id: string, pinId: string, signal: AbortSignal) => (
      get<Source>(`${route(id)}/sources/${encodeURIComponent(pinId)}`, signal)
    ),
    comparison: (id: string, knownAsOf: string, signal: AbortSignal) => (
      get<Comparison>(`${route(id)}/comparison?${new URLSearchParams({knownAsOf})}`, signal)
    ),
  };
}

export function createRequestScope() {
  const lanes = new Map<string, AbortController>();
  return {
    begin(lane: string) {
      lanes.get(lane)?.abort();
      const controller = new AbortController();
      lanes.set(lane, controller);
      return {
        signal: controller.signal,
        current: () => lanes.get(lane) === controller && !controller.signal.aborted,
      };
    },
    cancel(lane: string) {
      lanes.get(lane)?.abort();
      lanes.delete(lane);
    },
    reset() {
      for (const controller of lanes.values()) controller.abort();
      lanes.clear();
    },
  };
}

type DetailRevision = Pick<CopilotDetail, 'id' | 'requestRevision' | 'reviewVersion'>;

export function canRefreshDetail(current: DetailRevision, next: DetailRevision) {
  return current.id === next.id && next.requestRevision >= current.requestRevision && next.reviewVersion >= current.reviewVersion;
}

export type WriteAttempt = {payload: string; key: string};

export function retryableWrite(previous: WriteAttempt | null, body: unknown): WriteAttempt {
  const payload = JSON.stringify(body);
  return previous?.payload === payload ? previous : {payload, key: crypto.randomUUID()};
}

const units: Record<string, {label: string; suffix: string}> = {
  settings: {label: '설정', suffix: '건'}, jobs: {label: '작업', suffix: '개'},
  rows: {label: '행', suffix: '개'}, permissions: {label: '권한 조합', suffix: '개'},
};

export function countText({unit, value, estimateKind}: Count) {
  const {label, suffix} = units[unit] ?? {label: unit, suffix: '건'};
  if (value === null || estimateKind === 'UNKNOWN') return `${label} 수 미확인`;
  return `${value.toLocaleString('ko-KR')}${suffix} ${label}${estimateKind === 'ESTIMATE' ? ' · 추정' : ''}`;
}

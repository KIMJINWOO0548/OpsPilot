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

export type PolicyPin = SourcePin & {
  instruction: string;
  recordedAt: string;
  validFrom: string;
  validTo: string | null;
  cycleMember: boolean;
};

export type PolicyPoint = {
  effectiveAt: string;
  knownAsOf: string;
  state: string;
  action: string | null;
  reasonCode: 'CONSISTENT' | 'CONTRADICTORY_ACTIONS' | 'PRECEDENCE_CYCLE' | 'STALE' | 'INSUFFICIENT';
  pins: PolicyPin[];
};
export type PolicyTrace = {requested: PolicyPoint; reobserved: PolicyPoint; current: PolicyPoint};

export type DryRun = {
  simulationId: string;
  computedAt: string;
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
export type QueueSearch = {
  q: string;
  state?: 'REVIEW_PENDING' | 'DEFERRED' | 'APPROVED' | 'REJECTED' | 'CANCELED';
  assignedToMe: boolean;
};
type QueuePage = {items: CopilotRow[]; nextCursor: string | null};
export type RiskAssessment = {
  riskLevel: 'Low' | 'Medium' | 'High';
  recommendation: 'APPROVE' | 'APPROVE_WITH_CONDITIONS' | 'HOLD';
  keyEvidence: {reasonCode: string; description: string; pin: SourcePin | null}[];
  reasonCodes: string[];
  requiredConditions: string[];
  reviewGate: string;
  policyVersion: string;
};

export type ReviewConditions = {
  activeTtlSeconds: number;
  observationWindowSeconds: number;
  observationTimeoutSeconds: number;
  minimumSamples: number;
  errorThresholdBps: number | null;
  conflictThreshold: number | null;
};

export type ReviewBinding = {
  requestRevision: number;
  reviewVersion: number;
  simulationId: string;
  simulationDigest: string;
};

type ReviewVersion = Pick<ReviewBinding, 'requestRevision' | 'reviewVersion'>;

export type ImpactTraceNode = {
  ref: string;
  parentRef: string | null;
  depth: number;
  unit: string;
  critical: boolean;
};

export type ReviewEvent = {
  reviewVersion: number;
  occurredAt: string;
  kind: 'HANDOVER' | 'CANCEL' | 'REOPEN' | 'REJECT' | 'DEFER' | 'APPROVE' | 'APPROVE_WITH_CONDITIONS';
  actorRef?: string;
  assigneeRef?: string;
  approvalRevoked?: boolean;
  reason?: string;
  approval?: Pick<Approval, 'action' | 'conditions' | 'createdAt' | 'expiresAt'> & {revokedAt: string | null};
};

export type ReviewCommand =
  | {path: 'checklist'; payload: {checklistDefinitionId: string; itemId: string; conditions?: ReviewConditions}}
  | {path: 'decision'; payload: {action: 'APPROVE'}}
  | {path: 'decision'; payload: {action: 'APPROVE_WITH_CONDITIONS'; conditions: ReviewConditions}}
  | {path: 'decision'; payload: {action: 'REJECT' | 'DEFER'; reason: string}}
  | {path: 'handover'; payload: {assigneeRef: string; reason: string}}
  | {path: 'cancel' | 'reopen' | 'restart-review'; payload: {reason: string}};

export type Approval = {
  id: string;
  action: 'APPROVE' | 'APPROVE_WITH_CONDITIONS';
  approvalDigest: string;
  reviewedVersion: number;
  reviewVersion: number;
  approverRef: string;
  createdAt: string;
  expiresAt: string;
  conditions: ReviewConditions;
};

export type PinnedApproval = Pick<Approval, 'id' | 'approvalDigest' | 'reviewVersion'>;
export type ReceiptSummary = {id: string; kind: 'APPLY' | 'ROLLBACK'; reportStatus: 'PENDING' | 'READY' | 'FAILED'};
export type ConflictEvidence = {
  version: 1;
  occurredAt: string;
  recordedAt: string;
  windowEnd: string;
  ordinal: number;
  reasonCode: 'CONTRADICTORY_ACTIONS' | 'PRECEDENCE_CYCLE';
  pins: SourcePin[];
};
export type CanaryObservation = {
  evaluatedAt: string;
  activeUntil: string;
  observationDeadline: string;
  reasons: string[];
  conditions: ReviewConditions;
  closedWindows: number;
  omittedWindows: number;
  errorObserved: boolean;
  conflictObserved: boolean;
  observations?: 'OBSERVATION_BUDGET_EXCEEDED' | 'OBSERVATION_INVALID';
  conflictEvidence?: ConflictEvidence;
  windows: {
    start: string; end: string; samples: number; errors: number; conflicts: number; supported: number;
    errorExceeded: boolean; conflictExceeded: boolean;
  }[];
};
export type Execution = {
  executionId: string;
  approvalId: string;
  requestId: string;
  state: string;
  revision: number;
  createdAt: string;
  activatedAt: string | null;
  rolledBackAt: string | null;
  reason: string | null;
  conditions: ReviewConditions | null;
  observation?: CanaryObservation | null;
  receipts: ReceiptSummary[];
};

export type Receipt = {
  receiptId: string;
  executionId: string;
  kind: ReceiptSummary['kind'];
  occurredAt: string;
  recordedAt: string;
  actorRef: string;
  inputDigest: string;
  previousRevision: number;
  resultingRevision: number;
};

export type CopilotDetail = CopilotRow & {
  requesterRef?: string;
  effectiveAt: string;
  knownAsOf: string;
  requestRevision: number;
  reviewVersion: number;
  dryRun: DryRun | null;
  dryRunStatus: string;
  reviewGate: string;
  allowedActions: string[];
  reasonCodes: string[];
  riskAssessment?: RiskAssessment | null;
  impactTrace?: ImpactTraceNode[] | null;
  reviewHistory?: {items: ReviewEvent[]; truncated: boolean};
  policyTrace?: PolicyTrace | null;
  checklist?: {
    definitionId: string;
    items: {id: string; confirmed: boolean}[];
    confirmedConditions?: ReviewConditions | null;
  };
  approval?: Approval | null;
  assigneeRef?: string | null;
  executionId?: string | null;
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
  readonly code: string | null;

  constructor(status: number, message: string, code: string | null = null) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const errors: Record<number, string> = {
  401: '세션이 만료되었습니다. 다시 로그인하세요.',
  403: '현재 계정으로 이 작업을 수행할 수 없습니다.',
  404: '현재 열람할 수 없는 요청 또는 근거입니다.',
  409: '저장 상태가 바뀌었습니다. 최신 상태를 다시 열었습니다.',
  422: '변경 조건과 관측 시점을 확인하세요.',
};

function apiError(status: number, data: unknown) {
  const detail = data && typeof data === 'object' && 'detail' in data ? data.detail : null;
  const code = detail && typeof detail === 'object' && 'code' in detail && typeof detail.code === 'string' ? detail.code : null;
  const message = code === 'TARGET_CANARY_LOCKED' ? '같은 대상의 이전 실행이 아직 종료되지 않았습니다. 원복 결과를 확인하세요.' :
    code === 'APPROVAL_STALE' ? '승인 기한이나 검토 기준이 달라졌습니다. 승인 기록과 현재 대상을 대조하세요.' :
    code === 'ASSIGNED_REVIEW_REQUIRED' ? '담당 정보가 변경되었습니다. 현재 담당자를 확인하세요.' :
    code === 'ROLLBACK_CONFIRMATION_REQUIRED' ? '마지막으로 확인한 원복 조건과 다릅니다. 값을 검토하고 원복 항목을 다시 확인하세요.' :
    code === 'CHECKLIST_REQUIRED' ? '현재 검토에서 아직 확인하지 않은 항목이 있습니다.' :
    code === 'EXECUTION_REVIEW_REQUIRED' ? '3단계 작업공간에서 기존 실행 상태를 확인하세요.' :
    code === 'REPORT_NOT_READY' ? 'PDF를 준비하고 있습니다.' :
    code === 'RECEIPT_UNVERIFIED' ? '영수증의 저장 기록을 검증할 수 없습니다.' :
      errors[status] ?? '서버 응답을 확인할 수 없습니다. 다시 조회하세요.';
  return new CopilotApiError(status, message, code);
}

async function read<T>(path: string, signal: AbortSignal, csrfToken: string, post?: {key?: string; body: unknown}) {
  const response = await fetch(`${root}${path}`, {
    signal,
    credentials: 'same-origin',
    cache: 'no-store',
    method: post ? 'POST' : 'GET',
    headers: post ? {
      'Content-Type': 'application/json',
      'X-CSRF-Token': csrfToken,
      ...(post.key ? {'Idempotency-Key': post.key} : {}),
    } : undefined,
    body: post ? JSON.stringify(post.body) : undefined,
  });
  const data = await response.json().catch(() => null);
  if (response.ok && data !== null) return data as T;
  throw apiError(response.status, data);
}

export function capabilities(signal: AbortSignal) {
  return read<Capabilities>('/capabilities', signal, '');
}

export function copilotClient(csrfToken: string) {
  const collection = '/change-requests';
  const route = (id: string) => `${collection}/${encodeURIComponent(id)}`;
  const executionRoute = (id: string) => `/executions/${encodeURIComponent(id)}`;
  const receiptRoute = (id: string, receiptId: string) => `${executionRoute(id)}/receipts/${encodeURIComponent(receiptId)}`;
  const get = <T>(path: string, signal: AbortSignal) => read<T>(path, signal, csrfToken);
  const post = <T>(path: string, body: unknown, key: string, signal: AbortSignal) => (
    read<T>(path, signal, csrfToken, {body, key})
  );
  return {
    catalog: (signal: AbortSignal) => get<{items: Operation[]}>('/catalog', signal),
    list: (signal: AbortSignal, cursor?: string, search?: QueueSearch) => {
      if (search?.q) {
        return read<QueuePage>(`${collection}/search`, signal, csrfToken, {body: {...search, cursor}});
      }
      const params = new URLSearchParams();
      if (cursor) params.set('cursor', cursor);
      if (search?.state) params.set('state', search.state);
      if (search?.assignedToMe) params.set('assignedToMe', 'true');
      return get<QueuePage>(params.size ? `${collection}?${params}` : collection, signal);
    },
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
    review: (id: string, binding: ReviewBinding | ReviewVersion, command: ReviewCommand, key: string, signal: AbortSignal) => (
      post<CopilotDetail>(`${route(id)}/${command.path}`, {...binding, ...command.payload}, key, signal)
    ),
    startExecution: (id: string, approval: PinnedApproval, key: string, signal: AbortSignal) => (
      post<Execution>(`${route(id)}/executions`, {
        approvalId: approval.id, reviewVersion: approval.reviewVersion, approvalDigest: approval.approvalDigest,
      }, key, signal)
    ),
    execution: (id: string, signal: AbortSignal) => get<Execution>(executionRoute(id), signal),
    async conflictSource(id: string, receiptId: string, pin: SourcePin, signal: AbortSignal) {
      const path = `${receiptRoute(id, receiptId)}/sources/${encodeURIComponent(pin.pinId)}`;
      const source = await get<Source>(path, signal);
      if (source.pinId !== pin.pinId || source.evidenceId !== pin.evidenceId || source.sourceId !== pin.sourceId ||
          source.sourceVersion !== pin.sourceVersion || source.locator !== pin.locator || source.checksum !== pin.checksum) {
        throw apiError(409, {detail: {code: 'RECEIPT_UNVERIFIED'}});
      }
      return source;
    },
    async receipt(id: string, receiptId: string, signal: AbortSignal) {
      const response = await fetch(`${root}${receiptRoute(id, receiptId)}`, {signal, credentials: 'same-origin', cache: 'no-store'});
      if (!response.ok) throw apiError(response.status, await response.json().catch(() => null));
      const bytes = await response.arrayBuffer();
      const receipt = JSON.parse(new TextDecoder().decode(bytes)) as Receipt;
      const hash = await crypto.subtle.digest('SHA-256', bytes);
      const checksum = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');
      return {receipt, bytes, checksum};
    },
    async receiptPdf(id: string, receiptId: string, signal: AbortSignal) {
      const response = await fetch(`${root}${receiptRoute(id, receiptId)}/pdf`, {signal, credentials: 'same-origin', cache: 'no-store'});
      if (!response.ok || !response.headers.get('Content-Type')?.toLowerCase().startsWith('application/pdf')) {
        throw apiError(response.status, await response.json().catch(() => null));
      }
      return response.blob();
    },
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

export function policyChanges(before: PolicyPoint, after: PolicyPoint) {
  const changes: ('state' | 'action' | 'reason' | 'pins')[] = [];
  if (before.state !== after.state) changes.push('state');
  if (before.action !== after.action) changes.push('action');
  if (before.reasonCode !== after.reasonCode) changes.push('reason');
  const ids = new Set(before.pins.map(pin => pin.pinId));
  if (after.pins.length !== ids.size || after.pins.some(pin => !ids.has(pin.pinId))) changes.push('pins');
  return changes;
}

export function policySource(trace: PolicyTrace | null | undefined, source: SourcePin) {
  if (!trace) return;
  for (const point of [trace.current, trace.reobserved, trace.requested]) {
    const pin = point.pins.find(item => item.pinId === source.pinId && item.checksum === source.checksum);
    if (pin) return pin;
  }
}

export function canDisplaySource(view: Pick<CopilotDetail, 'dryRun' | 'riskAssessment' | 'policyTrace'>, source: SourcePin) {
  const matches = (pin: SourcePin | null) => pin?.pinId === source.pinId && pin.checksum === source.checksum;
  return Boolean(view.dryRun?.scenarioFindings.some(item => item.pins.some(matches)) ||
    view.riskAssessment?.keyEvidence.some(item => matches(item.pin)) || policySource(view.policyTrace, source));
}

export function comparisonCutoff(input: string, requested: string) {
  const chosen = Date.parse(input + '+09:00');
  const firstSecond = Math.floor(Date.parse(requested) / 1000) * 1000;
  if (!Number.isFinite(chosen) || chosen < firstSecond) {
    throw new Error('요청의 관측 시점(KST)과 같거나 이후인 시각을 선택하세요.');
  }
  // The second picker cannot represent the server's fractional request time.
  return chosen === firstSecond ? requested : new Date(chosen).toISOString();
}

type ReviewInput = Pick<CopilotDetail, 'requestRevision' | 'reviewVersion' | 'dryRun' | 'allowedActions'>;

export function reviewBinding(detail: ReviewInput, path?: ReviewCommand['path']): ReviewBinding | ReviewVersion | null {
  if (path === 'restart-review') {
    if (detail.dryRun || !detail.allowedActions.includes('RESTART_REVIEW')) return null;
    return {requestRevision: detail.requestRevision, reviewVersion: detail.reviewVersion};
  }
  if (!detail.dryRun) return null;
  const {simulationId, simulationDigest} = detail.dryRun;
  return {requestRevision: detail.requestRevision, reviewVersion: detail.reviewVersion, simulationId, simulationDigest};
}

export function reviewActionAvailable(detail: ReviewInput, action: string) {
  const path = action === 'RESTART_REVIEW' ? 'restart-review' : undefined;
  return detail.allowedActions.includes(action) && !!reviewBinding(detail, path);
}

export function executionNeedsRefresh(execution: Pick<Execution, 'state' | 'receipts'>) {
  return !['ROLLED_BACK', 'NEEDS_REVIEW', 'CANCELED'].includes(execution.state) ||
    execution.receipts.some(receipt => receipt.reportStatus === 'PENDING');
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

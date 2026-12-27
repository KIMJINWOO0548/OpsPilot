import {useEffect, useMemo, useRef, useState, type FormEvent, type MouseEvent} from 'react';
import {actionLabel, formatTime, kstInput, label, reasonLabel, toIso} from './helpers';
import {ReviewIcon} from './review-icons';
import {CopilotReview, ReviewBriefs} from './copilot-review';
import {ImpactTrace, ReviewHistory} from './copilot-review-trace';
import {CopilotExecution} from './copilot-execution';
import {PolicyTimeline, PolicySourceDetails} from './copilot-policy-trace';
import {approvalTime} from './copilot-conditions';
import {
  canDisplaySource, canRefreshDetail, comparisonCutoff, copilotClient, CopilotApiError, countText, createRequestScope, retryableWrite, reviewBinding,
  type Capabilities, type ChangeInput, type Comparison, type CopilotDetail, type CopilotRow,
  type DryRun, type Operation, type QueueSearch, type ReviewCommand, type Source, type SourcePin, type WriteAttempt,
} from './copilot-api';
import './copilot-workspace.css';
import './copilot-briefs.css';

type Account = {user_id: string; tenant: string; team: string; role: string; csrf_token: string};
type Props = {
  account: Account;
  capability: Capabilities;
  onNavigate: (page: 'investigation' | 'approval') => void;
  onSignOut: () => void;
  onSessionExpired: () => void;
};

const kindNames = {CONFIG: '설정', SQL: '데이터', PERMISSION: '권한'};
const operationIcon = {CONFIG: 'settings', SQL: 'database', PERMISSION: 'key'} as const;
const queueFilters = {all: '전체', REVIEW_PENDING: '검토 대기', DEFERRED: '보류', APPROVED: '승인 완료'};
const stateNames: Record<string, string> = {
  REVIEW_PENDING: '검토 대기', READY: '계산 완료', COMPLETE: '계산 완료',
  PARTIAL: '부분 확인', UNKNOWN: '미확인', HOLD: '검토 보류', REVIEW_REFRESH_REQUIRED: '이전 계산 열람 제한',
  CANCELED: '요청 취소', DEFERRED: '담당자 보류', REJECTED: '반려',
  CONFIG: '설정', SQL: '데이터', PERMISSION: '권한',
};
const reviewReasons: Record<string, string> = {
  EIE_REVIEW_REQUIRED: '선택한 시점의 유효 규정을 확인하세요.',
  IMPACT_BUDGET_EXCEEDED: '계산 범위를 초과해 일부 영향이 미확인입니다.',
  REVIEW_REFRESH_REQUIRED: '현재 권한으로 이전 계산 결과를 볼 수 없습니다.',
  SIMULATION_EXPIRED: '저장된 영향도 결과가 만료되었습니다. 현재 시점에서 새 요청을 검토하세요.',
  SIMULATED_CONFLICT: '변경을 가정한 상태에서 규정 충돌 가능성을 확인했습니다.',
  UNKNOWN_TARGET_VALUE: '대상 값을 확인할 수 없어 효과를 계산하지 못했습니다.',
  TARGET_CANARY_LOCKED: '같은 대상의 진행 중인 변경이 있어 새 실행이 잠겼습니다.',
  NO_CHANGE: '기존 값과 요청 값이 같습니다. 변경할 내용이 없어 적용할 수 없습니다.',
  EXECUTION_REVIEW_REQUIRED: '실행 기록이 있습니다. 3단계 작업공간에서 적용 및 원복 상태를 확인하세요.',
};
const stateLabel = (state: string) => stateNames[state] ?? label(state);
const openRequest = /^#copilot\/([^/]+)$/;

function requestFromUrl() {
  const value = location.hash.match(openRequest)?.[1];
  try { return value ? decodeURIComponent(value) : null; } catch { return null; }
}

function operationKey(operation: Operation) {
  return `${operation.kind}:${operation.assetId}:${operation.targetRef}`;
}

function operationName(operation: Operation) {
  const name = {
    set_alert_interval: '점검 알림 간격',
    set_fixture_service_tier: '서비스 등급',
    set_fixture_role_read: '읽기 권한',
  }[operation.operationId];
  return `${operation.assetId} · ${name}`;
}

function Moment({value}: {value: string}) {
  return <time dateTime={value} className="review-mono">{formatTime(value)} KST</time>;
}

function CopyValue({value, label}: {value: string; label: string}) {
  const [result, setResult] = useState<'done' | 'error'>();
  useEffect(() => {
    if (!result) return;
    const timeout = window.setTimeout(() => setResult(undefined), 1800);
    return () => window.clearTimeout(timeout);
  }, [result]);
  return <button type="button" className="copilot-copy copilot-quiet" aria-label={`${label} 복사`} title={`${label} 복사`}
    onClick={() => {void navigator.clipboard?.writeText(value).then(() => setResult('done'), () => setResult('error'));
      if (!navigator.clipboard) setResult('error');}}>
    <ReviewIcon name={result === 'done' ? 'check' : 'copy'} size={14}/>
    <span role="status">{result === 'done' ? '복사됨' : result === 'error' ? '복사 실패' : ''}</span>
  </button>;
}

function comparisonInput(at: Date) {
  return kstInput(at) + ':' + String(at.getUTCSeconds()).padStart(2, '0');
}

function ChangeFields({operation}: {operation: Operation}) {
  if (operation.kind === 'CONFIG') return <label htmlFor="copilot-minutes">알림 간격(분)
    <input id="copilot-minutes" name="minutes" type="number" min={5} max={60} required defaultValue={operation.params.minutes}/>
  </label>;
  if (operation.kind === 'SQL') return <label htmlFor="copilot-tier">서비스 등급
    <select id="copilot-tier" name="tier" defaultValue={operation.params.tier}>
      <option value="standard">표준</option><option value="enhanced">강화</option>
    </select>
  </label>;
  return <label htmlFor="copilot-grant">읽기 권한 · {operation.params.roleRef}
    <select id="copilot-grant" name="grant" defaultValue={String(operation.params.allowed)}>
      <option value="true">허용</option><option value="false">회수</option>
    </select>
  </label>;
}

function inputFor(operation: Operation, form: FormData): ChangeInput {
  const common = {
    reason: String(form.get('reason') ?? '').trim(),
    effectiveAt: toIso(String(form.get('effectiveAt') ?? '')),
    knownAsOf: toIso(String(form.get('knownAsOf') ?? '')),
  };
  switch (operation.kind) {
    case 'CONFIG': return {...operation, ...common, params: {minutes: Number(form.get('minutes'))}};
    case 'SQL': return {...operation, ...common, params: {tier: form.get('tier') === 'enhanced' ? 'enhanced' : 'standard'}};
    case 'PERMISSION': return {...operation, ...common, params: {...operation.params, allowed: form.get('grant') === 'true'}};
  }
}

function displayValue(value: unknown) {
  if (value == null) return '미확인';
  if (typeof value === 'boolean') return value ? '허용' : '회수';
  if (typeof value === 'object') {
    if ('minutes' in value && typeof value.minutes === 'number') return `${value.minutes}분`;
    if ('tier' in value) return value.tier === 'enhanced' ? '강화' : '표준';
    if ('allowed' in value && typeof value.allowed === 'boolean') {
      const role = 'roleRef' in value && typeof value.roleRef === 'string' ? <code className="review-mono">{value.roleRef}</code> : null;
      return <span>{value.allowed ? '허용' : '허용 안 함'}{role}</span>;
    }
    return JSON.stringify(value);
  }
  return String(value);
}

function Impact({result, trace, onSource}: {result: DryRun; trace: CopilotDetail['impactTrace']; onSource: (event: MouseEvent<HTMLButtonElement>, pin: SourcePin) => void}) {
  const history = result.history;
  return <>
    <section className="copilot-card" aria-labelledby="copilot-impact-title">
      <header className="copilot-card-heading"><h2 id="copilot-impact-title"><ReviewIcon name="branches" size={18}/>변경 영향도</h2>
        <span className="copilot-coverage" data-complete={result.coverage === 'COMPLETE'}>
          <ReviewIcon name={result.coverage === 'COMPLETE' ? 'ring' : 'alert'} size={15}/>{stateLabel(result.coverage)}
        </span></header>
      {result.diff.length > 0 && <div className="copilot-diff" aria-label="변경 전후">
        {result.diff.map((change, index) => <div key={`${change.targetRef}-${change.category}-${index}`}>
          <div className="copilot-target"><code className="review-mono">{change.targetRef}</code><span>{stateLabel(change.category)}</span></div>
          <dl><div><dt>변경 전</dt><dd>{displayValue(change.before)}</dd></div>
            <div><dt>변경 후</dt><dd>{displayValue(change.after)}</dd></div>
          </dl>
        </div>)}
      </div>}
      <dl className="copilot-impact-facts">
        <div><dt>영향 범위</dt><dd>{result.counts.map(count => <span key={count.unit}>{countText(count)}</span>)}</dd></div>
        {history && <div><dt>최근 {history.periodDays}일</dt><dd>{history.status === 'NO_HISTORY' ? '확인 가능한 이력 없음' :
          <><span>성공 {history.successful}</span><span>실패 {history.failed}</span><span>복구 {history.recovered}</span></>}</dd></div>}
      </dl>
      <ImpactTrace nodes={trace}/>
    </section>
    <section className="copilot-card" aria-labelledby="copilot-scenarios-title">
      <header className="copilot-card-heading"><h2 id="copilot-scenarios-title"><ReviewIcon name="shield" size={18}/>규정 시뮬레이션</h2><span className="copilot-note">점검 우선순위</span></header>
      {!result.scenarioFindings.length && <p className="copilot-note"><span className="copilot-missing">근거 없음</span> 이 범위에서 검증한 시나리오가 없습니다.</p>}
      <ul className="copilot-scenarios policy-forecast">{result.scenarioFindings.map(finding => <li key={finding.scenarioId}>
        <div className="forecast-point"><strong>{finding.scenarioId.startsWith('next-shift-') ? '다음 교대' : '요청 시점'}</strong>
          <Moment value={finding.effectiveAt}/></div>
        <div className="forecast-assessment" data-valid={finding.state === 'SUPPORTED'}>
          <ReviewIcon name={finding.state === 'SUPPORTED' ? 'ring' : 'alert'} size={15}/>
          {finding.baselineState !== finding.state && <>{stateLabel(finding.baselineState)}<ReviewIcon name="arrow" size={13}/></>}
          {stateLabel(finding.state)}
        </div>
        {finding.state !== 'SUPPORTED' && <p className="copilot-note">{finding.assumption} · {finding.reason === 'Cyclic precedence among current approved instructions'
          ? '규정 대체 관계가 순환합니다.' : reasonLabel(finding.reason)}</p>}
        <div className="forecast-citations">
        {!finding.pins.length && <span className="copilot-missing">근거 없음</span>}
        {finding.pins.map(pin => <button key={pin.pinId} className="copilot-quiet" type="button"
          onClick={event => onSource(event, pin)} aria-label={`원문 열기 ${pin.sourceId} · v${pin.sourceVersion}`}>
          <ReviewIcon name="file" size={15}/>{pin.sourceId} · v{pin.sourceVersion}
        </button>)}</div>
      </li>)}</ul>
    </section>
  </>;
}

function ObservedChanges({comparison}: {comparison: Comparison}) {
  return <ul className="copilot-scenarios">{comparison.items.map(item => <li key={item.claimKey}>
    <strong>{item.claimKey === 'inspection_priority' ? '점검 우선순위' : item.claimKey}</strong>
    {[item.before, item.after].map((point, index) => <p key={index}>
      <time dateTime={point.known_as_of} className="review-mono">{approvalTime(point.known_as_of)} KST</time> · {stateLabel(point.state)} · {actionLabel(point.recommended_action)}
    </p>)}
    <p className="copilot-note">{item.changed ? '관측 시점에 따라 판정, 조치 또는 인용이 달라졌습니다.' : '판정과 인용의 변화가 없습니다.'}</p>
    {item.changes.added_citations.map(citation => <p key={`add:${citation.evidence_id}`} className="copilot-observed-add">+ {citation.source_id} · {citation.locator}</p>)}
    {item.changes.removed_citations.map(citation => <p key={`del:${citation.evidence_id}`} className="copilot-observed-remove">− {citation.source_id} · {citation.locator}</p>)}
  </li>)}</ul>;
}

export function CopilotWorkspace({account, capability, onNavigate, onSignOut, onSessionExpired}: Props) {
  const [catalog, setCatalog] = useState<Operation[]>([]);
  const [rows, setRows] = useState<CopilotRow[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [operationId, setOperationId] = useState('');
  const [detail, setDetail] = useState<CopilotDetail | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [source, setSource] = useState<Source | null>(null);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [error, setError] = useState('');
  const [status, setStatus] = useState('');
  const [writing, setWriting] = useState(false);
  const [loading, setLoading] = useState(false);
  const [editing, setEditing] = useState(false);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<keyof typeof queueFilters>('all');
  const [mine, setMine] = useState(false);
  const [composing, setComposing] = useState(false);
  const [queueRevision, setQueueRevision] = useState(0);
  const criteria = useMemo<QueueSearch>(() => ({
    q: query.trim(), state: filter === 'all' ? undefined : filter, assignedToMe: mine,
  }), [query, filter, mine]);
  const searchBox = useRef<HTMLInputElement>(null);
  const [listing, setListing] = useState(true);
  const focusRequest = useRef(false);
  const requestTitle = useRef<HTMLHeadingElement>(null);
  const queue = useRef<HTMLElement>(null);
  const comparisonAt = useRef('');
  const selected = useRef<string | null>(null);
  const sourceTrigger = useRef<{button: HTMLButtonElement; pin: SourcePin} | null>(null);
  const sourceHeading = useRef<HTMLHeadingElement>(null);
  const content = useRef<HTMLElement>(null);
  const createAttempt = useRef<WriteAttempt | null>(null);
  const dryAttempt = useRef<WriteAttempt | null>(null);
  const reviewAttempt = useRef<WriteAttempt | null>(null);
  const global = useMemo(createRequestScope, []);
  const local = useMemo(createRequestScope, []);
  const client = useMemo(() => copilotClient(account.csrf_token), [account.csrf_token]);
  const operation = catalog.find(item => operationKey(item) === operationId) ?? catalog[0];

  useEffect(() => {
    if (!status || writing) return;
    const timeout = window.setTimeout(() => setStatus(''), 4500);
    return () => window.clearTimeout(timeout);
  }, [status, writing]);

  function failure(cause: unknown, scope = false) {
    if (cause instanceof CopilotApiError) {
      if ([401, 403, 404].includes(cause.status)) {
        local.cancel('source');
        local.cancel('comparison');
        setSource(null);
        setComparison(null);
        if (scope) {
          local.reset();
          setDetail(null);
          setLoading(false);
          setWriting(false);
          setRows(rows => cause.status === 401 ? [] : rows.filter(row => row.id !== selected.current));
        }
      }
      if (cause.status === 401) onSessionExpired();
      setError(cause.message);
    } else {
      setError(cause instanceof Error && cause.message.includes('KST') ? cause.message : '연결을 확인하고 다시 시도하세요.');
    }
  }

  async function loadList(after?: string) {
    const request = global.begin('list');
    setListing(true);
    try {
      const page = await client.list(request.signal, after, criteria);
      if (!request.current()) return;
      setRows(old => after ? [...new Map([...old, ...page.items].map(row => [row.id, row])).values()] : page.items);
      setCursor(page.nextCursor);
      if (!after && !selected.current && page.items.length && !editing &&
          window.matchMedia('(min-width: 1081px)').matches) {
        void open(page.items[0].id);
      }
    } catch (cause) {
      if (!request.current()) return;
      if (after && cause instanceof CopilotApiError && cause.code === 'INVALID_CURSOR') {
        setStatus('목록이 변경되어 첫 페이지부터 다시 불러옵니다.');
        setQueueRevision(value => value + 1);
      } else failure(cause, true);
    }
    finally { if (request.current()) setListing(false); }
  }

  function syncRow(next: CopilotDetail) {
    // Preserve the operator's page and search when a review or a poll finishes.
    setRows(rows => rows.map(row => row.id === next.id ? {...row, state: next.state} : row));
  }

  async function open(id: string, refresh = false, background = false) {
    const changed = id !== selected.current;
    if (!refresh || changed) {
      local.reset();
      setWriting(false);
      setDetail(null);
      dryAttempt.current = null;
      reviewAttempt.current = null;
      history.replaceState(null, '', `#copilot/${encodeURIComponent(id)}`);
    }
    selected.current = id;
    setSelectedId(id);
    if (!background) {
      local.cancel('source');
      local.cancel('comparison');
      setSource(null);
      setComparison(null);
      setError('');
      setLoading(true);
    }
    const request = local.begin('detail');
    try {
      const next = await client.detail(id, request.signal);
      if (!request.current() || selected.current !== next.id) return;
      if (background) {
        const same = detail?.reviewVersion === next.reviewVersion &&
          detail.requestRevision === next.requestRevision && next.dryRun &&
          detail.dryRun?.simulationDigest === next.dryRun.simulationDigest &&
          detail.approval?.approvalDigest === next.approval?.approvalDigest;
        if (!same) {
          local.cancel('source');
          local.cancel('comparison');
          setSource(null);
          setComparison(null);
        }
        if (same && comparison) {
          const recheck = local.begin('comparison');
          try {
            const result = await client.comparison(id, comparisonAt.current, recheck.signal);
            if (recheck.current()) setComparison(result);
          } catch (cause) {
            if (recheck.current()) {
              setComparison(null);
              failure(cause, true);
            }
          }
        }
        if (!request.current()) return;
        // A source lookup may still be in flight when the refreshed ACL arrives.
        if (sourceTrigger.current && !canDisplaySource(next, sourceTrigger.current.pin)) {
          local.cancel('source');
          setSource(null);
          sourceTrigger.current = null;
        }
      }
      setDetail(old => old && !canRefreshDetail(old, next) ? old : next);
      syncRow(next);
    } catch (cause) { if (request.current()) failure(cause, true); }
    finally { if (request.current()) setLoading(false); }
  }

  useEffect(() => {
    const request = global.begin('catalog');
    void client.catalog(request.signal).then(result => {
      if (request.current()) setCatalog(result.items);
    }).catch(cause => { if (request.current()) failure(cause); });
    const selectFromUrl = () => {
      const id = requestFromUrl();
      if (id && id !== selected.current) void open(id);
    };
    selectFromUrl();
    window.addEventListener('hashchange', selectFromUrl);
    return () => {
      window.removeEventListener('hashchange', selectFromUrl);
      selected.current = null;
      global.reset();
      local.reset();
    };
  }, [client, global, local]);

  useEffect(() => {
    setRows([]);
    setCursor(null);
    setListing(true);
    // Wait for the input method to commit the full Korean syllable before searching.
    if (composing) return;
    const timer = window.setTimeout(() => void loadList(), criteria.q ? 220 : 0);
    return () => {
      window.clearTimeout(timer);
      global.cancel('list');
    };
  }, [criteria, composing, queueRevision, client, global]);

  useEffect(() => {
    function search(event: KeyboardEvent) {
      if (event.key !== '/' || event.ctrlKey || event.altKey || event.metaKey || event.isComposing ||
          (event.target instanceof HTMLElement && event.target.closest('input, textarea, select, [contenteditable]'))) return;
      event.preventDefault();
      searchBox.current?.focus();
    }
    window.addEventListener('keydown', search);
    return () => window.removeEventListener('keydown', search);
  }, []);

  useEffect(() => {
    if (source) {
      sourceHeading.current?.scrollIntoView({block: 'nearest'});
      sourceHeading.current?.focus({preventScroll: true});
    }
  }, [source]);

  useEffect(() => {
    if (!selectedId || listing || !queue.current) return;
    const row = queue.current.querySelector<HTMLElement>('[aria-current]');
    if (!row) return;
    const list = queue.current;
    const offset = row.getBoundingClientRect().top - list.getBoundingClientRect().top;
    const toolsHeight = list.querySelector('.copilot-queue-tools')?.clientHeight ?? 0;
    if (offset < toolsHeight || offset + row.clientHeight > list.clientHeight) {
      list.scrollTop += offset - toolsHeight - 4;
    }
  }, [selectedId, listing]);

  useEffect(() => {
    if (!detail || !focusRequest.current) return;
    focusRequest.current = false;
    requestTitle.current?.focus({preventScroll: true});
    if (window.matchMedia('(max-width: 1080px)').matches) {
      requestTitle.current?.closest('.copilot-results')?.scrollIntoView({block: 'start'});
    } else {
      requestTitle.current?.closest('.copilot-analysis')?.scrollTo({top: 0});
      window.scrollTo({top: 0});
    }
  }, [detail]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!operation || writing) return;
    setError('');
    const request = global.begin('create');
    const selectionAtSubmit = selected.current;
    setWriting(true);
    try {
      const body = inputFor(operation, new FormData(event.currentTarget));
      const attempt = retryableWrite(createAttempt.current, body);
      createAttempt.current = attempt;
      const next = await client.create(body, attempt.key, request.signal);
      if (!request.current()) return;
      createAttempt.current = null;
      setEditing(false);
      setFilter('all');
      setQuery('');
      setMine(false);
      setQueueRevision(value => value + 1);
      setStatus('검토 요청을 등록했습니다.');
      if (selectionAtSubmit === selected.current) {
        focusRequest.current = true;
        await open(next.id);
      }
    } catch (cause) { if (request.current()) failure(cause); }
    finally { if (request.current()) setWriting(false); }
  }

  async function calculate() {
    if (!detail || writing || !detail.allowedActions.includes('RUN_DRY_RUN')) return;
    const {id, requestRevision} = detail;
    const attempt = retryableWrite(dryAttempt.current, {id, requestRevision});
    dryAttempt.current = attempt;
    setWriting(true);
    setError('');
    setStatus('영향도를 계산하고 있습니다.');
    local.cancel('source');
    local.cancel('comparison');
    setSource(null);
    setComparison(null);
    const request = local.begin('dry-run');
    try {
      await client.dryRun(id, requestRevision, attempt.key, request.signal);
      if (!request.current()) return;
      dryAttempt.current = null;
      await open(id, true);
      if (request.current()) setStatus('영향도 계산이 끝났습니다.');
    } catch (cause) {
      if (!request.current()) return;
      const reassigned = cause instanceof CopilotApiError && cause.code === 'ASSIGNED_REVIEW_REQUIRED';
      if (reassigned || (cause instanceof CopilotApiError && cause.status === 409)) {
        dryAttempt.current = null;
        setStatus('');
        await open(id, true);
      }
      if (request.current()) failure(cause, !reassigned);
    } finally { if (request.current()) setWriting(false); }
  }

  async function openSource(event: MouseEvent<HTMLButtonElement>, pin: SourcePin) {
    if (!detail) return;
    sourceTrigger.current = {button: event.currentTarget, pin};
    const request = local.begin('source');
    setSource(null);
    setError('');
    try {
      const result = await client.source(detail.id, pin.pinId, request.signal);
      if (!request.current()) return;
      if (result.pinId !== pin.pinId || result.checksum !== pin.checksum) {
        setError('인용 정보가 변경되었습니다. 요청을 다시 조회하세요.');
        return;
      }
      setSource(result);
    } catch (cause) { if (request.current()) failure(cause, true); }
  }

  async function review(command: ReviewCommand) {
    if (!detail || writing || loading) return;
    const binding = reviewBinding(detail, command.path);
    if (!binding) return;
    const {id} = detail;
    const request = local.begin('review');
    const attempt = retryableWrite(reviewAttempt.current, {id, binding, command});
    reviewAttempt.current = attempt;
    setWriting(true);
    setError('');
    setStatus('');
    try {
      const next = await client.review(id, binding, command, attempt.key, request.signal);
      if (!request.current() || selected.current !== next.id) return;
      reviewAttempt.current = null;
      local.cancel('source');
      local.cancel('comparison');
      setSource(null);
      setComparison(null);
      setDetail(old => old && canRefreshDetail(old, next) ? next : old);
      setStatus(command.path === 'checklist' ? '체크리스트에 반영했습니다.' :
        command.path === 'restart-review' ? '검토를 재개했습니다. 영향도를 다시 계산하세요.' : '독립 검토 기록을 저장했습니다.');
      syncRow(next);
      if (command.path !== 'checklist' && (mine || criteria.state || criteria.q)) setQueueRevision(value => value + 1);
    } catch (cause) {
      if (!request.current()) return;
      if (cause instanceof CopilotApiError && cause.status === 409) {
        reviewAttempt.current = null;
        await open(id, true);
      }
      if (request.current()) failure(cause, true);
    } finally { if (request.current()) setWriting(false); }
  }

  function closeSource() {
    local.cancel('source');
    setSource(null);
    sourceTrigger.current?.button.focus();
    sourceTrigger.current = null;
  }

  async function compare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!detail) return;
    const request = local.begin('comparison');
    setComparison(null);
    setError('');
    try {
      const knownAsOf = comparisonCutoff(String(new FormData(event.currentTarget).get('comparisonKnownAt') ?? ''), detail.knownAsOf);
      comparisonAt.current = knownAsOf;
      const result = await client.comparison(detail.id, knownAsOf, request.signal);
      if (request.current()) setComparison(result);
    } catch (cause) { if (request.current()) failure(cause, true); }
  }

  const canCreate = account.role !== 'viewer' && capability.enabledActions.includes('CREATE_REQUEST');
  const filtered = !!query || filter !== 'all' || mine;
  const canCalculate = detail?.allowedActions.includes('RUN_DRY_RUN');
  const refreshHint = canCalculate ? '현재 권한으로 영향도를 다시 계산하세요.' :
    detail?.allowedActions.includes('RESTART_REVIEW') ? '검토를 재개한 뒤 영향도를 다시 계산하세요.' :
    reviewReasons.REVIEW_REFRESH_REQUIRED;
  const requestList = () => {
    const target = queue.current?.querySelector<HTMLButtonElement>('[aria-current]') ?? queue.current;
    target?.focus({preventScroll: true});
    target?.scrollIntoView({block: 'center'});
  };
  return <div className="copilot-shell">
    <a className="skip" href="#copilot-content" onClick={event => {
      event.preventDefault();
      content.current?.focus();
    }}>본문으로 이동</a>
    <header className="copilot-topbar">
      <button type="button" className="copilot-brand copilot-quiet" onClick={() => onNavigate('investigation')} aria-label="OpsPilot-X 근거 조사">
        <span><ReviewIcon name="layers" size={17}/></span>OpsPilot-X
      </button>
      <nav aria-label="워크스페이스">
        <button className="copilot-quiet" type="button" onClick={() => onNavigate('investigation')}><ReviewIcon name="search"/>근거 조사</button>
        <button className="copilot-quiet" type="button" onClick={() => onNavigate('approval')}><ReviewIcon name="inbox"/>승인함</button>
        <h1 aria-current="page"><ReviewIcon name="spark"/>운영 코파일럿</h1>
      </nav>
      <span className="copilot-environment"><ReviewIcon name="layers" size={14}/>로컬 모의 환경</span>
      {canCreate && <button type="button" className={editing || detail ? 'copilot-quiet copilot-new' : 'copilot-primary copilot-new'}
        aria-expanded={editing} onClick={() => setEditing(value => !value)}>
        <ReviewIcon name={editing ? 'x' : 'plus'}/>
        {editing ? '등록 닫기' : '새 변경 요청'}
      </button>}
      <span className="copilot-account">
        <b aria-hidden="true">{account.user_id.slice(0, 1).toUpperCase()}</b>
        <span>{account.user_id}<small>{account.role === 'approver' ? '승인자' : account.role === 'viewer' ? '열람자' : '요청자'} · {account.tenant} / {account.team}</small></span>
      </span>
      <button type="button" className="copilot-quiet copilot-logout" aria-label="로그아웃" title="로그아웃" onClick={onSignOut}><ReviewIcon name="logout"/></button>
    </header>
    <main ref={content} id="copilot-content" className="copilot-content" tabIndex={-1}>
      <div role="status" className="copilot-announcement">{status}</div>
      {error && <p role="alert" className="copilot-error">{error}</p>}
      {editing && canCreate && <form className="copilot-card copilot-form" onSubmit={create} aria-labelledby="copilot-form-title">
        <header className="copilot-card-heading"><h2 id="copilot-form-title">변경 요청 등록</h2></header>
        {operation ? <>
          <div className="copilot-fields">
            <label htmlFor="copilot-operation">변경 대상<select id="copilot-operation" value={operationKey(operation)} onChange={event => setOperationId(event.target.value)}>
              {catalog.map(item => <option key={operationKey(item)} value={operationKey(item)}>{kindNames[item.kind]} · {operationName(item)}</option>)}
            </select></label>
            <ChangeFields key={operationKey(operation)} operation={operation}/>
            <label htmlFor="copilot-effective">유효 시점 (KST)<input id="copilot-effective" name="effectiveAt" type="datetime-local" defaultValue={kstInput()} required/></label>
            <label htmlFor="copilot-known">관측 시점 (KST)<input id="copilot-known" name="knownAsOf" type="datetime-local" defaultValue={kstInput()} required/></label>
            <label htmlFor="copilot-reason" className="copilot-wide">변경 사유<textarea id="copilot-reason" name="reason" maxLength={500} rows={2} required/></label>
          </div>
          <div className="copilot-form-footer"><button className="copilot-primary" type="submit" disabled={writing}>요청 등록</button></div>
        </> : <p className="copilot-note">현재 등록할 수 있는 모의 변경 대상이 없습니다.</p>}
      </form>}
      <div className="copilot-layout">
        <aside className="copilot-queue" ref={queue} tabIndex={-1} aria-labelledby="copilot-list-title" aria-busy={listing}>
          <div className="copilot-queue-tools">
            <header className="copilot-card-heading">
              <h2 id="copilot-list-title">변경 요청 <span>{rows.length}{cursor && '+'}</span></h2>
              {account.role === 'approver' && capability.phase >= 2 &&
                <button type="button" className="copilot-quiet copilot-mine" aria-pressed={mine} onClick={() => setMine(value => !value)}><ReviewIcon name="user" size={14}/>내 담당</button>}
              <button type="button" className="copilot-quiet" aria-label="목록 갱신" title="목록 갱신" onClick={() => setQueueRevision(value => value + 1)}><ReviewIcon name="refresh"/></button>
            </header>
            <div className="copilot-search"><ReviewIcon name="search" size={15}/>
              <input ref={searchBox} type="search" aria-label="변경 요청 검색" aria-keyshortcuts="/" maxLength={200}
                placeholder="ID, 대상, 사유 검색" value={query} onChange={event => setQuery(event.target.value)}
                onCompositionStart={() => setComposing(true)} onCompositionEnd={() => setComposing(false)}/>
              {!query && <kbd aria-hidden="true">/</kbd>}
            </div>
            <div role="group" aria-label="요청 상태" className="copilot-filter">
              {(Object.keys(queueFilters) as (keyof typeof queueFilters)[]).map(key =>
                <button type="button" key={key} aria-pressed={filter === key} onClick={() => setFilter(key)}>{queueFilters[key]}</button>)}
            </div>
          </div>
          {!rows.length && <p className="copilot-note" role="status">{listing ? '요청을 불러오는 중입니다.' : filtered ? '조건에 맞는 요청이 없습니다.' : '현재 열람할 수 있는 요청이 없습니다.'}</p>}
          {!rows.length && !listing && filtered && <p className="copilot-note">검색어를 지우고 {mine && '‘내 담당’을 해제한 뒤 '}‘전체’를 선택하세요.</p>}
          {rows.map(row => <button type="button" className="copilot-queue-row" aria-current={row.id === selectedId || undefined}
            key={row.id} onClick={() => {setStatus(''); focusRequest.current = true; void open(row.id);}}>
            <small><span data-state={row.state}>{stateLabel(row.state)}</span><code className="review-mono">#{row.id.slice(0, 8)}</code></small>
            <strong><ReviewIcon name={operationIcon[row.spec.kind]} size={15}/>{operationName(row.spec)}</strong><span>{row.spec.reason}</span>
          </button>)}
          {cursor && <button type="button" className="copilot-quiet copilot-more" disabled={listing} onClick={() => void loadList(cursor)}>요청 더 보기</button>}
        </aside>
        <div className="copilot-results" aria-busy={loading || writing}>
          {detail && <nav className="copilot-quicknav" aria-label="요청 내 이동">
            <button className="copilot-quiet" type="button" onClick={requestList}><ReviewIcon name="arrowLeft"/>목록으로 돌아가기</button>
            <button className="copilot-quiet" type="button" onClick={() => {
              requestTitle.current?.focus({preventScroll: true});
              requestTitle.current?.closest('.copilot-results')?.scrollIntoView({block: 'start'});
            }}>요청 상세</button>
            {capability.phase >= 2 && <button className="copilot-quiet" type="button" onClick={() => {
              const review = document.getElementById('copilot-review-title');
              review?.focus({preventScroll: true});
              review?.scrollIntoView({block: 'start'});
            }}>{detail.approval ? '승인 기록' : '승인 검토'}</button>}
          </nav>}
          {!detail && <section className="copilot-card copilot-placeholder"><ReviewIcon name="inbox" size={26}/>
            <h2>{loading || listing ? '요청 확인 중' : rows.length ? '검토할 요청을 선택하세요' : filtered ? '검색 결과가 없습니다' : '열람할 변경 요청이 없습니다'}</h2>
            {!loading && !listing && <p className="copilot-note">{rows.length ? '변경 전후와 적용 규정, 원복 조건을 함께 확인할 수 있습니다.' : filtered ? '검색어나 상태 필터를 변경하세요.' : canCreate ? '새 변경 요청을 등록하면 승인 전에 영향도를 계산할 수 있습니다.' : '새 요청이 등록되면 목록을 갱신하세요.'}</p>}
          </section>}
          {detail && <>
            <div className="copilot-analysis">
            <section className="copilot-card copilot-request">
              <div className="copilot-briefs">
              <section className="decision-card decision-summary">
              <header className="copilot-context">
                <div><h3><ReviewIcon name={operationIcon[detail.spec.kind]}/>요청 요약</h3>
                  <span className="copilot-context-sep">/</span>
                  <code className="review-mono" title={detail.id}>#{detail.id.slice(0, 8)}</code>
                  <CopyValue key={detail.id} label="요청 ID" value={detail.id}/>
                </div>
                {canCalculate && <button className={detail.dryRun ? 'copilot-quiet' : 'copilot-primary'} type="button" disabled={writing || loading} onClick={() => void calculate()}><ReviewIcon name={detail.dryRun ? 'refresh' : 'layers'}/>영향도 계산</button>}
              </header>
              <h2 ref={requestTitle} tabIndex={-1} id="copilot-request-title">{detail.spec.reason.trim() || operationName(detail.spec)}</h2>
              <div className="copilot-byline">
                <span data-state={detail.state}>{stateLabel(detail.state)}</span>
                <span>{operationName(detail.spec)}</span>
                {detail.dryRun?.counts.map(count => <span key={count.unit}>{countText(count)}</span>)}
              </div>
              {detail.dryRun?.diff.length === 1 && <div className="decision-change">
                {displayValue(detail.dryRun.diff[0].before)}<ReviewIcon name="arrow" size={16}/>{displayValue(detail.dryRun.diff[0].after)}
              </div>}
              </section>
              <ReviewBriefs detail={detail} onSource={(event, pin) => void openSource(event, pin)}/>
              </div>
              {!detail.dryRun && detail.dryRunStatus !== 'REVIEW_REFRESH_REQUIRED' && <p className="copilot-note">아직 계산 결과가 없습니다.</p>}
              {detail.state === 'REVIEW_PENDING' && !canCalculate &&
                <p className="copilot-note">인계된 요청은 작성자와 현재 담당자만 영향도를 다시 계산할 수 있습니다.</p>}
              {detail.dryRun && detail.reviewGate === 'HOLD' && detail.state === 'REVIEW_PENDING' && <p className="copilot-note">승인 요건을 충족하지 않아 적용이 잠겼습니다.</p>}
              {detail.reasonCodes.some(code => reviewReasons[code]) && <ul className="copilot-notes">
                {detail.reasonCodes.flatMap(code => reviewReasons[code] ?
                  [<li key={code}>{code === 'REVIEW_REFRESH_REQUIRED' ? refreshHint : reviewReasons[code]}</li>] : [])}
              </ul>}
              <dl className="copilot-clocks"><div><dt>유효 시점</dt><dd><Moment value={detail.effectiveAt}/></dd></div>
                <div><dt>관측 시점</dt><dd><Moment value={detail.knownAsOf}/></dd></div></dl>
              {detail.policyTrace && <PolicyTimeline key={detail.id} trace={detail.policyTrace}
                permission={detail.spec.kind === 'PERMISSION'} approved={!!detail.approval}
                selectedPin={source?.pinId} onSource={(event, pin) => void openSource(event, pin)}/>}
              <ReviewHistory key={`${detail.id}:${detail.reviewVersion}`} detail={detail}/>
            </section>
            {capability.phase >= 3 && <CopilotExecution key={detail.approval?.id ?? detail.id} detail={detail} client={client} busy={writing || loading}
              onRefreshDetail={id => {void open(id, true, true);}} onAccessLost={cause => failure(cause, true)}/>}
            {detail.dryRun && <Impact key={detail.dryRun.simulationId} result={detail.dryRun} trace={detail.impactTrace} onSource={(event, pin) => void openSource(event, pin)}/>}
            <section className="copilot-card">
              <header className="copilot-card-heading"><h2><ReviewIcon name="history" size={18}/>관측 시점 비교</h2></header>
              <p className="copilot-note">요청의 유효 시점을 고정하고 관측 시점만 바꿔 비교합니다.</p>
              <form className="copilot-comparison" onSubmit={compare} key={detail.id}>
                <label htmlFor="copilot-compare-known">비교 관측 시점 (KST)<input id="copilot-compare-known" name="comparisonKnownAt" type="datetime-local" step="1"
                  min={comparisonInput(new Date(detail.knownAsOf))}
                  defaultValue={comparisonInput(new Date(Math.max(Date.now(), Date.parse(detail.knownAsOf))))}
                  onChange={() => {local.cancel('comparison'); setComparison(null);}} required/></label>
                <button className="copilot-quiet" type="submit">관측 비교</button>
              </form>
              {comparison && <ObservedChanges comparison={comparison}/>}
            </section>
            </div>
            {(source || capability.phase >= 2) && <div className="copilot-inspector">
            {source && <section className="copilot-card" aria-labelledby="copilot-source-heading" onKeyDown={event => {if (event.key === 'Escape') closeSource();}}>
              <header className="copilot-card-heading"><h2 ref={sourceHeading} tabIndex={-1} id="copilot-source-heading"><ReviewIcon name="file" size={18}/>원문 발췌</h2>
                <button className="copilot-quiet" type="button" onClick={closeSource}>원문 닫기</button></header>
              <div className="copilot-source-meta"><strong>{source.sourceId}</strong><span>v{source.sourceVersion} · {source.locator}</span></div>
              <PolicySourceDetails trace={detail.policyTrace} source={source}/>
              <blockquote className="copilot-source"><mark>{source.text}</mark></blockquote>
              <div className="copilot-hash">SHA-256 <CopyValue key={source.checksum} value={source.checksum} label="원문 해시"/><code className="review-mono">{source.checksum}</code></div>
            </section>}
            {capability.phase >= 2 && <CopilotReview detail={detail} phase={capability.phase} busy={writing || loading}
              onCommand={command => void review(command)} onSource={(event, pin) => void openSource(event, pin)}/>}
            </div>}
          </>}
        </div>
      </div>
    </main>
  </div>;
}

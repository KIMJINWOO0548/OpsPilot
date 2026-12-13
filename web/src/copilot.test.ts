// @ts-expect-error Node's built-in runner does not require browser type declarations.
import assert from 'node:assert/strict';
// @ts-expect-error Node's built-in runner does not require browser type declarations.
import test from 'node:test';
import {countText, createRequestScope, canRefreshDetail, executionNeedsRefresh, retryableWrite, reviewActionAvailable, reviewBinding, type DryRun} from './copilot-api.ts';
import {canDisplaySource, comparisonCutoff, policyChanges, type PolicyPoint} from './copilot-api.ts';

test('ignores detail and citation results after selection or session changes', () => {
  const scope = createRequestScope();
  const previousDetail = scope.begin('detail');
  const previousCitation = scope.begin('source');
  scope.reset();
  const currentDetail = scope.begin('detail');
  assert.equal(previousDetail.current(), false);
  assert.equal(previousCitation.signal.aborted, true);
  assert.equal(previousCitation.current(), false);
  assert.equal(currentDetail.current(), true);
  scope.reset();
  assert.equal(currentDetail.signal.aborted, true);
  assert.equal(currentDetail.current(), false);
});

test('supersedes a request by lane and rejects stale detail revisions', () => {
  const scope = createRequestScope();
  const detail = scope.begin('detail');
  const citation = scope.begin('source');
  scope.begin('source');
  assert.equal(detail.current(), true);
  assert.equal(citation.current(), false);
  const selected = {id: 'r1', requestRevision: 1, reviewVersion: 3};
  assert.equal(canRefreshDetail(selected, {...selected, reviewVersion: 2}), false);
  assert.equal(canRefreshDetail(selected, {...selected, id: 'r2'}), false);
  assert.equal(canRefreshDetail(selected, {...selected, reviewVersion: 4}), true);
});

test('renders unknown impact with unit and no numeric zero', () => {
  assert.equal(countText({unit: 'jobs', value: null, estimateKind: 'UNKNOWN'}), '작업 수 미확인');
  assert.equal(countText({unit: 'jobs', value: 0, estimateKind: 'EXACT_IN_SNAPSHOT'}), '0개 작업');
  assert.equal(countText({unit: 'rows', value: 4, estimateKind: 'ESTIMATE'}), '4개 행 · 추정');
});

test('retries a write with the same input key and uses a new key for edited input', () => {
  const first = retryableWrite(null, {reason: '등록'});
  assert.equal(retryableWrite(first, {reason: '등록'}).key, first.key);
  assert.notEqual(retryableWrite(first, {reason: '수정'}).key, first.key);
});

test('a recorded high-risk check uses the server review binding and cannot enable approval locally', () => {
  const detail = {requestRevision: 1, reviewVersion: 3,
    dryRun: {simulationId: 'dry-run', simulationDigest: 'digest'} as DryRun, allowedActions: ['CHECKLIST']};
  assert.deepEqual(reviewBinding(detail), {
    requestRevision: 1, reviewVersion: 3, simulationId: 'dry-run', simulationDigest: 'digest',
  });
  assert.equal(reviewActionAvailable(detail, 'APPROVE_WITH_CONDITIONS'), false);
  assert.equal(reviewActionAvailable({...detail, allowedActions: ['APPROVE_WITH_CONDITIONS']}, 'APPROVE_WITH_CONDITIONS'), true);
  assert.equal(reviewActionAvailable({...detail, dryRun: null}, 'CHECKLIST'), false);
});

test('execution status still refreshes until the final receipt PDF is ready', () => {
  assert.equal(executionNeedsRefresh({state: 'CANARY_ACTIVE', receipts: []}), true);
  assert.equal(executionNeedsRefresh({state: 'ROLLED_BACK', receipts: [{id: 'receipt', kind: 'ROLLBACK', reportStatus: 'PENDING'}]}), true);
  assert.equal(executionNeedsRefresh({state: 'ROLLED_BACK', receipts: [{id: 'receipt', kind: 'ROLLBACK', reportStatus: 'READY'}]}), false);
});

import {conditionErrors, rollbackSummary, approvalTime} from './copilot-conditions.ts';

const policy = {
  activeTtlSeconds: 600, observationWindowSeconds: 60, observationTimeoutSeconds: 180,
  minimumSamples: 20, errorThresholdBps: 500, conflictThreshold: 0,
};

test('a closed window must fit both the TTL and the observation deadline, including equality', () => {
  assert.match(conditionErrors({...policy, activeTtlSeconds: 30}).observationWindowSeconds, /30초/);
  assert.match(conditionErrors({...policy, observationTimeoutSeconds: 17}).observationWindowSeconds, /17초/);
  assert.deepEqual(conditionErrors({...policy, activeTtlSeconds: 60, observationTimeoutSeconds: 60}), {});
  assert.deepEqual(conditionErrors({...policy, activeTtlSeconds: 30, observationWindowSeconds: 30}), {});
});

test('invalid numbers identify their own fields before the decision request', () => {
  for (const [name, value] of Object.entries({
    activeTtlSeconds: 29, observationWindowSeconds: 0, observationTimeoutSeconds: 3601,
    minimumSamples: 200.5, errorThresholdBps: NaN, conflictThreshold: -1,
  })) {
    assert.ok(name in conditionErrors({...policy, [name]: value}), name);
  }
});

test('rollback preview distinguishes strict thresholds from disabled metrics', () => {
  assert.match(rollbackSummary(policy).errorRate, /20건.*5% 초과/);
  assert.match(rollbackSummary(policy).conflict, /1건부터/);
  assert.match(rollbackSummary({...policy, errorThresholdBps: 1}).errorRate, /0\.01% 초과/);
  assert.match(rollbackSummary({...policy, errorThresholdBps: 0}).errorRate, /0% 초과/);
  const conflictsOnly = rollbackSummary({...policy, errorThresholdBps: null});
  assert.match(conflictsOnly.errorRate, /사용 안 함/);
  assert.doesNotMatch(conflictsOnly.observation, /20건/);
  const ttlOnly = rollbackSummary({...policy, errorThresholdBps: null, conflictThreshold: null});
  assert.match(ttlOnly.conflict, /사용 안 함/);
  assert.match(ttlOnly.observation, /사용 안 함/);
  assert.match(ttlOnly.ttl, /600초/);
});

test('approval expiry uses Korean local time and retains seconds for short TTLs', () => {
  assert.match(approvalTime('2026-12-07T15:00:30Z'), /00:00:30/);
});

test('preview shows the first error count over the limit at the minimum sample size', () => {
  assert.match(rollbackSummary(policy).errorRate, /20건 중 2건/);
  assert.match(rollbackSummary({...policy, minimumSamples: 19}).errorRate, /19건 중 1건/);
  assert.match(rollbackSummary({...policy, errorThresholdBps: 10_000}).errorRate, /초과 불가/);
});

test('preview distinguishes an early TTL from timeout on a missing closed sample window', () => {
  const earlyTtl = {...policy, activeTtlSeconds: 30, observationWindowSeconds: 10};
  assert.match(rollbackSummary(earlyTtl).observation, /180초.*TTL/);
  assert.match(rollbackSummary(policy).observation, /180초.*최소 표본을 채운 집계 구간이 없거나 EIE 판정이 없으면 원복/);
});

test('timeout checks each enabled signal and requires an EIE verdict even with service samples', () => {
  const both = rollbackSummary(policy);
  assert.match(both.observation, /표본.*없거나 EIE.*없으면 원복/);
  const eie = rollbackSummary({...policy, errorThresholdBps: null});
  assert.match(eie.observation, /EIE.*없으면 원복/);
  assert.match(eie.conflict, /일치.*충돌.*판정만/);
  assert.doesNotMatch(eie.observation, /표본/);
  const service = rollbackSummary({...policy, conflictThreshold: null});
  assert.doesNotMatch(service.observation, /EIE/);
  assert.match(service.observation, /표본.*없으면 원복/);
});

const atRequest: PolicyPoint = {
  effectiveAt: '2026-12-01T08:00:00Z', knownAsOf: '2026-12-01T08:00:00Z',
  action: 'manual_inspection', state: 'SUPPORTED', reasonCode: 'CONSISTENT',
  pins: ['a', 'b'].map(id => ({
    evidenceId: id, sourceId: 'SOP', sourceVersion: '2', locator: 'p1', checksum: id, pinId: id,
    instruction: 'manual_inspection', recordedAt: '2026-11-10T07:00:00Z',
    validFrom: '2026-11-10T07:00:00Z', validTo: null, cycleMember: false,
  })),
};

test('separates a later observation from the effect of advancing the business clock', () => {
  const reobserved = {...atRequest, knownAsOf: '2026-12-01T09:00:00Z', pins: [...atRequest.pins].reverse()};
  const current = {...reobserved, effectiveAt: reobserved.knownAsOf, pins: reobserved.pins.slice(1)};
  assert.deepEqual(policyChanges(atRequest, reobserved), []);
  assert.deepEqual(policyChanges(reobserved, current), ['pins']);
  assert.deepEqual(policyChanges(current, {...current, reasonCode: 'PRECEDENCE_CYCLE',
    state: 'CONFLICT', action: null}), ['state', 'action', 'reason']);
});

test('keeps an intermediate source only while a refreshed view still exposes the same pin and hash', () => {
  const pin = atRequest.pins[0];
  const empty = {...atRequest, pins: []};
  const detail = {dryRun: null, policyTrace: {requested: empty, reobserved: atRequest, current: empty}};
  assert.equal(canDisplaySource(detail, pin), true);
  assert.equal(canDisplaySource(detail, {...pin, checksum: 'different'}), false);
  assert.equal(canDisplaySource({...detail, policyTrace: null}, pin), false);
});

test('an observation within the request second preserves the server cutoff including fractional seconds', () => {
  const requested = '2026-12-01T08:00:17.902317Z';
  assert.equal(comparisonCutoff('2026-12-01T17:00:17', requested), requested);
  assert.equal(comparisonCutoff('2026-12-01T17:00:18', requested), '2026-12-01T08:00:18.000Z');
  assert.equal(comparisonCutoff('2026-12-01T17:01', requested), '2026-12-01T08:01:00.000Z');
  assert.throws(() => comparisonCutoff('2026-12-01T17:00:16', requested), /KST/);
});

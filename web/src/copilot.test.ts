// @ts-expect-error Node's built-in runner does not require browser type declarations.
import assert from 'node:assert/strict';
// @ts-expect-error Node's built-in runner does not require browser type declarations.
import test from 'node:test';
import {countText, createRequestScope, canRefreshDetail, executionNeedsRefresh, retryableWrite, reviewActionAvailable, reviewBinding, type DryRun} from './copilot-api.ts';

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

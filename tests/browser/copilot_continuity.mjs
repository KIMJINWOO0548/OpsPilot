import assert from 'node:assert/strict';
import {browser, capture, errors, pageFor, registerAndCalculate, responseFor} from './copilot_session.mjs';

const previous = process.env.OPSPILOT_BROWSER_CONFLICT_REQUEST;
const sourceName = process.env.OPSPILOT_BROWSER_CONFLICT_SOURCE;
const successor = process.env.OPSPILOT_BROWSER_SUCCESSOR;
const note = '교대 후 알림 작업의 전파 범위와 원복 시간을 다시 확인해 주세요.';
const reason = '야간 점검 알림 간격을 15분으로 단축';
const byName = (page, name) => page.getByRole('button', {name, exact: true});

async function reviewAction(page, requestId, path, label, message) {
  const actions = page.locator('.copilot-review-actions');
  await actions.locator('summary').filter({hasText: new RegExp(`^${label}$`)}).click();
  await actions.getByLabel(`${label} 사유`, {exact: true}).fill(message);
  if (path === 'handover') await actions.getByLabel('인계 담당자 ID').fill(successor);
  const result = responseFor(page, `/api/v2/change-requests/${requestId}/${path}`, 'POST');
  await byName(actions, `${label} 기록`).click();
  const response = await result;
  assert.equal(response.status(), 200, await response.text());
  return response.json();
}

async function checkLayout(page, width) {
  await page.setViewportSize({width, height: width < 600 ? 740 : 900});
  await page.waitForFunction(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
}

try {
  assert.ok(previous && successor && sourceName, 'Run the isolated continuity fixture first');
  const reviewer = await pageFor('REVIEWER');
  await reviewer.getByRole('button', {name: new RegExp(previous.slice(0, 8))}).click();
  await reviewer.getByRole('heading', {name: '충돌 임계치를 넘긴 관측'}).waitFor();
  const source = reviewer.getByRole('button', {name: new RegExp(`^충돌 원문 열기 ${sourceName} `)});
  const lookup = reviewer.waitForResponse(response => {
    const path = new URL(response.url()).pathname;
    return path.startsWith('/api/v2/executions/') && path.includes('/receipts/') && path.includes('/sources/');
  });
  await source.click();
  const evidence = await (await lookup).json();
  assert.equal(evidence.sourceId, sourceName);
  const citation = reviewer.getByRole('region', {name: '충돌 임계치를 넘긴 관측'});
  await citation.getByText(evidence.text, {exact: true}).waitFor();
  assert.equal(await citation.getByText(evidence.checksum, {exact: true}).count(), 1);
  await checkLayout(reviewer, 1440);
  await citation.evaluate(node => node.scrollIntoView({block: 'center'}));
  await capture(reviewer, 'conflict');
  await checkLayout(reviewer, 320);
  await citation.evaluate(node => node.scrollIntoView({block: 'center'}));
  await capture(reviewer, 'conflict-narrow');
  await reviewer.keyboard.press('Escape');
  assert.ok(await source.evaluate(button => button === document.activeElement));
  await checkLayout(reviewer, 1280);
  console.log('Verified independent rollback evidence, keyboard return and responsive layout.');

  const author = await pageFor('AUTHOR');
  const request = await registerAndCalculate(author, /알림|alert-interval/i, reason,
    page => page.getByLabel('알림 간격(분)', {exact: true}).fill('15'));
  await byName(reviewer, '목록 갱신').click();
  const queueItem = page => page.getByRole('button', {name: new RegExp(reason)});
  await queueItem(reviewer).click();
  const paused = await reviewAction(reviewer, request.id, 'decision', '보류', '점검 일정 대조 필요');
  assert.equal(paused.state, 'DEFERRED');
  await reviewer.getByText('점검 일정 대조 필요', {exact: true}).waitFor();
  const reopened = await reviewAction(reviewer, request.id, 'reopen', '검토 재개', '야간 점검 일정 확인');
  assert.equal(reopened.state, 'REVIEW_PENDING');
  // A second session can still be looking at the old, editable review after handover.
  const stale = await pageFor('REVIEWER');
  await queueItem(stale).click();
  await byName(stale, '영향도 계산').waitFor();
  const approved = responseFor(reviewer, `/api/v2/change-requests/${request.id}/decision`, 'POST');
  await byName(reviewer, '조건부 승인').click();
  assert.equal((await (await approved).json()).state, 'APPROVED');
  await byName(reviewer, '카나리 시작').waitFor();
  const transferred = await reviewAction(reviewer, request.id, 'handover', '담당 인계', note);
  assert.equal(transferred.approval, null);
  assert.ok(!JSON.stringify(transferred.reviewHistory).includes(note));
  assert.ok(!transferred.allowedActions.includes('START_EXECUTION'));
  assert.ok(!transferred.allowedActions.includes('RUN_DRY_RUN'));
  await reviewer.getByText(/작성자와 현재 담당자만 영향도를/).waitFor();
  assert.equal(await byName(reviewer, '영향도 계산').count(), 0);
  const denied = responseFor(stale, `/api/v2/change-requests/${request.id}/dry-runs`, 'POST');
  await byName(stale, '영향도 계산').click();
  assert.equal((await denied).status(), 403);
  await stale.getByRole('alert').filter({hasText: /담당 정보가 변경/}).waitFor();
  assert.equal(await byName(stale, '영향도 계산').count(), 0);
  assert.equal(await stale.getByText(note, {exact: true}).count(), 0);
  await stale.context().close();

  const next = await pageFor('SUCCESSOR');
  const assigned = next.waitForResponse(response => new URL(response.url()).searchParams.get('assignedToMe') === 'true');
  await byName(next, '내 담당').click();
  assert.deepEqual((await (await assigned).json()).items.map(item => item.id), [request.id]);
  await queueItem(next).click();
  const history = next.getByRole('list', {name: '검토 이력'});
  await history.getByText(note, {exact: true}).waitFor();
  assert.equal(await byName(next, '영향도 계산').isEnabled(), true);
  assert.equal(await history.getByRole('listitem').count(), 4);
  assert.equal(await history.getByText('기존 승인 회수', {exact: true}).count(), 1);
  await history.getByText('승인 당시 원복 조건', {exact: true}).click();
  await history.getByText('적용 시작 600초 후 만료', {exact: true}).waitFor();
  assert.equal(await byName(next, '카나리 시작').count(), 0);
  assert.equal(await byName(next, '조건부 승인').isEnabled(), true);
  await history.getByText('승인 당시 원복 조건', {exact: true}).click();
  await checkLayout(next, 1440);
  await capture(next, 'handover');
  await checkLayout(next, 390);
  await history.evaluate(node => node.scrollIntoView({block: 'center'}));
  await capture(next, 'handover-narrow');
  await checkLayout(next, 320);
  await queueItem(author).click();
  await author.locator('.review-events > summary').click();
  assert.equal(await byName(author, '영향도 계산').isEnabled(), true);
  assert.equal(await author.getByText(note, {exact: true}).count(), 0);
  assert.equal(await author.getByText('승인 당시 원복 조건', {exact: true}).count(), 0);
  console.log('Verified defer, reopen, pre-apply revocation, assignment search and private handover.');
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}

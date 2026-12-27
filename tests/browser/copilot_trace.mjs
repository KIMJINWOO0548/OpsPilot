import assert from 'node:assert/strict';
import {browser, capture, errors, pageFor, responseFor} from './copilot_session.mjs';

const traceId = process.env.OPSPILOT_BROWSER_TRACE_REQUEST;
const permissionId = process.env.OPSPILOT_BROWSER_PERMISSION_REQUEST;

async function dockPosition(bar) {
  const {width, height} = bar.page().viewportSize();
  const bounds = await bar.boundingBox();
  assert.ok(bounds && bounds.x >= 0 && bounds.x + bounds.width <= width + 1);
  const gap = height - bounds.y - bounds.height;
  assert.ok(gap >= -1 && gap <= 40, `Decision bar is ${gap}px from viewport bottom`);
  return bounds.y;
}

try {
  assert.ok(traceId && permissionId, 'Run the isolated trace fixture first');
  const page = await pageFor('REVIEWER');
  const row = id => page.getByRole('button', {name: new RegExp(id.slice(0, 8))});
  const approve = page.getByRole('button', {name: '조건부 승인', exact: true});
  await page.setViewportSize({width: 1440, height: 960});
  const loading = responseFor(page, `/api/v2/change-requests/${traceId}`, 'GET');
  await row(traceId).click();
  const {policyTrace, reviewGate} = await (await loading).json();
  assert.equal(reviewGate, 'HOLD');
  assert.equal(policyTrace.requested.effectiveAt, policyTrace.reobserved.effectiveAt);
  assert.equal(policyTrace.reobserved.knownAsOf, policyTrace.current.knownAsOf);
  const history = page.getByRole('list', {name: '점검 우선순위의 판정 변화'});
  const items = history.getByRole('listitem');
  await items.nth(2).waitFor();
  assert.equal(await items.count(), 3);
  const instructions = ['센서 진단 우선', '수동 점검', '현장 점검 우선'];
  for (const [index, instruction] of instructions.entries()) {
    assert.ok((await items.nth(index).innerText()).includes(instruction));
  }
  await page.getByText('보류 권고', {exact: true}).waitFor();
  assert.equal(await approve.count(), 0);
  const pin = policyTrace.reobserved.pins[0];
  const reading = responseFor(page, `/api/v2/change-requests/${traceId}/sources/${pin.pinId}`, 'GET');
  const reference = items.nth(1).getByRole('button', {name: /원문 열기 SOP-A103 · v3/});
  await reference.click();
  const source = await (await reading).json();
  assert.equal(source.checksum, pin.checksum);
  await page.getByText(source.text, {exact: true}).waitFor();
  await capture(page, 'trace');
  await page.setViewportSize({width: 390, height: 844});
  await page.getByRole('heading', {name: '원문 발췌'}).evaluate(node => node.scrollIntoView({block: 'start'}));
  await capture(page, 'trace-mobile');
  await page.keyboard.press('Escape');
  assert.ok(await reference.evaluate(node => document.activeElement === node));

  await page.setViewportSize({width: 1280, height: 860});
  const permission = responseFor(page, `/api/v2/change-requests/${permissionId}`, 'GET');
  await row(permissionId).click();
  const detail = await (await permission).json();
  await approve.waitFor();
  assert.equal(await approve.isDisabled(), true);
  const cards = page.locator('.copilot-briefs .decision-card');
  assert.equal(await cards.count(), 3);
  for (const [index, name] of ['요청 요약', '근거 문서', '위험도'].entries()) {
    assert.ok(await cards.nth(index).getByRole('heading', {name, exact: true}).isVisible(), name);
  }
  assert.ok((await cards.first().innerText()).includes(detail.spec.reason));
  assert.ok(await cards.nth(1).getByRole('button').first().isVisible());
  assert.match(await cards.last().innerText(), /고위험/);
  const audit = page.locator('.review-events');
  const log = await audit.innerText();
  for (const label of ['감사 로그', '등록', '영향도']) assert.ok(log.includes(label), label);
  const times = await audit.locator('time[datetime]').evaluateAll(nodes => nodes.map(node => Date.parse(node.dateTime)));
  assert.deepEqual(times, [Date.parse(detail.dryRun.computedAt), Date.parse(detail.createdAt)]);
  const bar = page.locator('.copilot-decision-bar');
  const reject = bar.getByRole('button', {name: '반려', exact: true});
  assert.ok(await reject.isEnabled());
  assert.ok(await bar.getByRole('button', {name: '조건부 승인', exact: true}).isVisible());
  const top = await dockPosition(bar);
  for (const panel of ['.copilot-analysis', '.copilot-inspector']) {
    const bounds = await page.locator(panel).boundingBox();
    assert.ok(bounds.y + bounds.height <= top, `${panel} must scroll above the decision bar`);
  }
  await capture(page, 'permission');
  const ttl = page.locator('[name=activeTtlSeconds]');
  const windowField = page.locator('[name=observationWindowSeconds]');
  await ttl.fill('30');
  assert.equal(await windowField.getAttribute('aria-invalid'), 'true');
  await windowField.fill('10');
  assert.equal(await windowField.getAttribute('aria-invalid'), 'false');
  assert.equal(await ttl.inputValue(), '30');
  assert.equal(await approve.isDisabled(), true);
  await reject.click();
  const reason = page.getByRole('textbox', {name: '반려 사유'});
  await reason.fill('취소할 반려 사유');
  assert.ok(await page.getByRole('button', {name: '반려 기록', exact: true}).isVisible());
  await reason.press('Escape');
  await reason.waitFor({state: 'hidden'});
  assert.equal(await ttl.inputValue(), '30');
  assert.equal(await windowField.inputValue(), '10');
  assert.ok(await approve.isDisabled());
  await page.setViewportSize({width: 390, height: 844});
  await ttl.evaluate(node => node.scrollIntoView({block: 'center'}));
  await capture(page, 'permission-mobile');
  const dock = await dockPosition(bar);
  await page.locator('#copilot-review-title').evaluate(node => node.scrollIntoView({block: 'center'}));
  assert.ok(Math.abs(await dockPosition(bar) - dock) <= 1, 'Actions stay docked when scrolling');
  assert.ok(await approve.isDisabled());
  assert.ok(await reject.isEnabled());
  await reject.click();
  await reason.fill('  ');
  const record = page.getByRole('button', {name: '반려 기록', exact: true});
  assert.ok(await record.isDisabled());
  await reason.fill('필요한 열람 범위를 다시 지정해 주세요.');
  const rejected = responseFor(page, `/api/v2/change-requests/${permissionId}/decision`, 'POST');
  await record.click();
  assert.equal((await (await rejected).json()).state, 'REJECTED');
  await bar.waitFor({state: 'detached'});
  await audit.getByText('반려', {exact: true}).waitFor();
  assert.deepEqual(errors, []);
  console.log('Verified policy changes, source pins, decision cards, audit times, docked actions and input recovery.');
} finally {
  await browser.close();
}

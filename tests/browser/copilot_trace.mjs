import assert from 'node:assert/strict';
import {browser, capture, errors, pageFor, responseFor} from './copilot_session.mjs';

const traceId = process.env.OPSPILOT_BROWSER_TRACE_REQUEST;
const permissionId = process.env.OPSPILOT_BROWSER_PERMISSION_REQUEST;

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
  await row(permissionId).click();
  await approve.waitFor();
  assert.equal(await approve.isDisabled(), true);
  await capture(page, 'permission');
  const ttl = page.locator('[name=activeTtlSeconds]');
  const windowField = page.locator('[name=observationWindowSeconds]');
  await ttl.fill('30');
  assert.equal(await windowField.getAttribute('aria-invalid'), 'true');
  await windowField.fill('10');
  assert.equal(await windowField.getAttribute('aria-invalid'), 'false');
  assert.equal(await ttl.inputValue(), '30');
  assert.equal(await approve.isDisabled(), true);
  await page.setViewportSize({width: 390, height: 844});
  await ttl.evaluate(node => node.scrollIntoView({block: 'center'}));
  await capture(page, 'permission-mobile');
  assert.deepEqual(errors, []);
  console.log('Verified correction vs new effective rule, held approval, pin resolution and input recovery.');
} finally {
  await browser.close();
}

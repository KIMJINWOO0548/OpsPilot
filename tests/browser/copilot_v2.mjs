import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';

const playwright = await import(process.env.OPSPILOT_BROWSER_PLAYWRIGHT || 'playwright');
const baseUrl = new URL(process.env.OPSPILOT_BROWSER_URL);
assert.equal(baseUrl.hostname, '127.0.0.1', 'Use a provisioned loopback fixture workspace');

const browser = await playwright.chromium.launch({ channel: 'chrome' });
const errors = [];
const phase = Number(process.env.COPILOT_VERIFY_PHASE || '1');

async function capture(page, name) {
  if (process.env.OPSPILOT_VERIFY_DIR) {
    await page.screenshot({path: `${process.env.OPSPILOT_VERIFY_DIR}/${name}.png`});
  }
}

async function pageFor(account) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 860 } });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(baseUrl.href);
  await page.getByLabel('사용자 이름').fill(process.env[`OPSPILOT_BROWSER_${account}`]);
  await page.getByLabel('비밀번호').fill(process.env[`OPSPILOT_BROWSER_${account}_PASSWORD`]);
  await page.getByRole('button', { name: '로그인', exact: true }).click();
  await page.getByRole('button', { name: '코파일럿', exact: true }).click();
  await page.getByRole('heading', { name: '운영 코파일럿' }).waitFor();
  return page;
}

function responseFor(page, path, method) {
  return page.waitForResponse(response =>
    new URL(response.url()).pathname === path && response.request().method() === method,
  );
}

async function registerAndCalculate(page, target, reason, setParameter) {
  await page.getByRole('button', { name: '새 변경 요청', exact: true }).click();
  const catalog = page.getByLabel('변경 대상');
  const option = catalog.locator('option').filter({ hasText: target }).first();
  await option.waitFor({ state: 'attached' });
  await catalog.selectOption(await option.getAttribute('value'));
  await setParameter(page);
  await page.getByLabel('변경 사유', { exact: true }).fill(reason);

  const registering = responseFor(page, '/api/v2/change-requests', 'POST');
  await page.getByRole('button', { name: '요청 등록', exact: true }).click();
  const registration = await registering;
  assert.equal(registration.status(), 201, await registration.text());
  const { id } = await registration.json();

  const calculating = responseFor(page, `/api/v2/change-requests/${id}/dry-runs`, 'POST');
  const calculate = page.getByRole('button', { name: '영향도 계산', exact: true });
  await calculate.focus();
  await page.keyboard.press('Enter');
  const impact = await calculating;
  assert.equal(impact.status(), 201, await impact.text());
  return { id, impact: await impact.json() };
}

try {
  const author = await pageFor('AUTHOR');
  const reason = `점검 지연 방지를 위해 알림 간격을 20분으로 단축 · ${crypto.randomUUID().slice(0, 6)}`;
  const { id, impact } = await registerAndCalculate(author, /알림|alert-interval/i, reason, page =>
    page.getByLabel('알림 간격(분)', { exact: true }).fill('20'),
  );
  assert.ok(impact.counts.length >= 2);

  const cite = author.getByRole('button', { name: /원문 열기/ }).first();
  await cite.click();
  await author.getByRole('heading', { name: '원문 발췌' }).waitFor();
  await author.getByRole('button', { name: '원문 닫기', exact: true }).click();

  const comparing = responseFor(author, `/api/v2/change-requests/${id}/comparison`, 'GET');
  await author.getByRole('button', { name: '관측 비교', exact: true }).click();
  const comparison = await comparing;
  assert.equal(comparison.status(), 200, await comparison.text());

  const reviewer = await pageFor('REVIEWER');
  await reviewer.getByRole('button', { name: new RegExp(reason) }).click();
  await reviewer.getByRole('button', { name: '영향도 계산', exact: true }).waitFor();
  await reviewer.reload();
  const entry = reviewer.getByRole('button', { name: '코파일럿', exact: true });
  const workspace = reviewer.getByRole('heading', { name: '운영 코파일럿' });
  await workspace.or(entry).first().waitFor();
  if (!(await workspace.isVisible())) {
    await entry.click();
  }
  await reviewer.getByRole('button', { name: new RegExp(reason) }).waitFor();
  await reviewer.setViewportSize({ width: 390, height: 680 });
  await reviewer.waitForFunction(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
  const selection = reviewer.getByRole('button', { name: new RegExp(reason) });
  await selection.focus();
  await reviewer.keyboard.press('Enter');
  await reviewer.waitForFunction(() => document.activeElement?.id === 'copilot-request-title');
  await reviewer.getByRole('button', { name: '목록으로 돌아가기' }).click();
  assert.equal(await selection.evaluate(row => row === document.activeElement), true);

  if (phase >= 2) {
    const highRiskReason = `교대 근무 중 점검 이력 조회를 위한 임시 읽기 권한 · ${crypto.randomUUID().slice(0, 6)}`;
    const permission = await registerAndCalculate(author, /권한|permission/i, highRiskReason, page =>
      page.locator('#copilot-grant').selectOption('true'),
    );
    await reviewer.setViewportSize({ width: 1280, height: 860 });
    await reviewer.reload();
    await reviewer.getByRole('heading', { name: '운영 코파일럿' }).waitFor();
    await reviewer.keyboard.press('/');
    const queueSearch = reviewer.getByRole('searchbox', {name: '불러온 요청 검색'});
    assert.ok(await queueSearch.evaluate(el => el === document.activeElement));
    const filters = reviewer.getByRole('group', {name: '불러온 요청 상태'});
    await filters.getByRole('button', {name: '승인 완료'}).click();
    assert.equal(await reviewer.getByRole('button', {name: new RegExp(highRiskReason)}).count(), 0);
    await filters.getByRole('button', {name: '전체'}).click();
    await reviewer.getByRole('button', { name: new RegExp(highRiskReason) }).click();
    const approve = reviewer.getByRole('button', { name: '조건부 승인', exact: true });
    await approve.waitFor();
    assert.equal(await approve.isEnabled(), false);
    await reviewer.getByText('최대 10분 후 원복', {exact: true}).waitFor();
    const trace = reviewer.locator('.copilot-policy-trace');
    await trace.locator('summary').click();
    assert.equal(await trace.getByRole('listitem').count(), 3);
    const pin = trace.getByRole('button', {name: /원문 열기/}).first();
    await pin.click();
    await reviewer.getByRole('heading', {name: '원문 발췌'}).waitFor();
    await reviewer.keyboard.press('Escape');
    assert.ok(await pin.evaluate(el => el === document.activeElement));
    await trace.locator('summary').click();
    await capture(reviewer, 'review');
    for (const label of ['영향 대상과 전파 범위 확인', '현재 규정과 인용 근거 확인', '원복 범위와 조건 확인']) {
      // Checked state belongs to the server. A click alone cannot attest a review.
      const checkbox = reviewer.getByLabel(label, { exact: true });
      const [attesting] = await Promise.all([
        responseFor(reviewer, `/api/v2/change-requests/${permission.id}/checklist`, 'POST'),
        checkbox.click(),
      ]);
      assert.equal(attesting.status(), 200, await attesting.text());
      await reviewer.waitForFunction(input => input.checked && input.disabled, await checkbox.elementHandle());
    }
    const ttl = reviewer.locator('[name=activeTtlSeconds]');
    const windowField = reviewer.locator('[name=observationWindowSeconds]');
    await ttl.fill('30');
    assert.equal(await windowField.getAttribute('aria-invalid'), 'true');
    assert.equal(await approve.isEnabled(), false);
    await windowField.fill('10');
    assert.equal(await approve.isEnabled(), true);
    await reviewer.getByText('최대 30초 후 원복', {exact: true}).waitFor();
    await reviewer.locator('[name=errorThresholdBps]').fill('');
    await reviewer.setViewportSize({ width: 390, height: 680 });
    await reviewer.getByRole('button', {name: '승인 검토', exact: true}).click();
    await reviewer.waitForFunction(() => document.activeElement?.id === 'copilot-review-title');
    await windowField.scrollIntoViewIfNeeded();
    await capture(reviewer, 'narrow');
    assert.equal(await reviewer.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), true);
    await reviewer.setViewportSize({ width: 1280, height: 860 });
    const approving = responseFor(reviewer, `/api/v2/change-requests/${permission.id}/decision`, 'POST');
    await approve.click();
    const decision = await approving;
    assert.equal(decision.status(), 200, await decision.text());
    assert.equal((await decision.json()).state, 'APPROVED');
    console.log('Copilot browser: high-risk controls locked until independent reviewer confirmed every item');
    if (phase === 3) {
      const started = responseFor(reviewer, `/api/v2/change-requests/${permission.id}/executions`, 'POST');
      await reviewer.getByRole('button', { name: '카나리 시작', exact: true }).click();
      const run = await started;
      assert.equal(run.status(), 202, await run.text());
      const {executionId} = await run.json();
      await reviewer.getByText('카나리 활성', {exact: true}).waitFor({timeout: 90000});
      await reviewer.getByRole('button', {name: /원문 열기/}).first().click();
      await reviewer.getByRole('heading', { name: '원문 발췌' }).waitFor();
      await reviewer.getByText('원복 완료', {exact: true}).waitFor({timeout: 120000});
      await reviewer.getByText('원복 판정 근거', {exact: true}).waitFor();
      await reviewer.getByRole('button', {name: '원복 영수증 PDF 받기'}).waitFor({timeout: 90000});
      assert.equal(await reviewer.getByText('로컬 카나리 시작 요청을 접수했습니다.').count(), 0);
      await reviewer.getByRole('heading', {name: '승인 기록'}).waitFor();
      assert.equal(await reviewer.getByText(/보류 권고/).isVisible(), false);
      assert.equal(await reviewer.getByRole('heading', {name: '원문 발췌'}).isVisible(), true);
      await reviewer.getByText('원복 판정 근거', {exact: true}).scrollIntoViewIfNeeded();
      await capture(reviewer, 'rollback');
      const json = reviewer.waitForResponse(response => {
        const path = new URL(response.url()).pathname;
        return path.startsWith(`/api/v2/executions/${executionId}/receipts/`) && !path.endsWith('/pdf');
      });
      await reviewer.getByRole('button', {name: '원복 영수증 JSON 보기'}).click();
      const receipt = await (await json).json();
      assert.equal(receipt.trigger.reason, 'TTL_EXPIRED');
      assert.equal(receipt.trigger.conditions.activeTtlSeconds, 30);
      assert.equal(receipt.trigger.conflictObserved, true);
      assert.equal(await reviewer.getByText('승인된 활성 시간이 지났습니다.', {exact: true}).isVisible(), true);
      async function download(kind) {
        const [file] = await Promise.all([
          reviewer.waitForEvent('download'),
          reviewer.getByRole('button', {name: `원복 영수증 ${kind} 받기`}).click(),
        ]);
        return readFile(await file.path());
      }
      const bytes = await download('JSON');
      const checksum = createHash('sha256').update(bytes).digest('hex');
      await reviewer.getByText(checksum, {exact: true}).waitFor();
      assert.deepEqual(JSON.parse(bytes), receipt);
      const pdf = await download('PDF');
      assert.ok(pdf.includes(checksum.slice(0, 56)) && pdf.includes(checksum.slice(56)));
      // Use the real cursor endpoint with a single first row to exercise pagination.
      await reviewer.route('**/api/v2/change-requests', async route => {
        const url = new URL(route.request().url());
        url.searchParams.set('limit', '1');
        await route.continue({url: url.href});
      });
      await reviewer.getByRole('button', {name: '목록 갱신'}).click();
      await reviewer.getByRole('button', {name: '요청 더 보기'}).click();
      const search = reviewer.getByRole('searchbox', {name: '불러온 요청 검색'});
      await search.fill(highRiskReason);
      const row = reviewer.getByRole('button', {name: new RegExp(highRiskReason)});
      await row.click();
      await reviewer.getByText('원복 판정 근거', {exact: true}).waitFor();
      await reviewer.setViewportSize({width: 390, height: 680});
      await reviewer.getByRole('button', {name: '목록으로 돌아가기'}).click();
      assert.ok(await row.evaluate(element => document.activeElement === element && element.hasAttribute('aria-current')));
      assert.equal(await search.inputValue(), highRiskReason);
      console.log('Copilot browser: separate start, EIE observation, evidence retained, TTL and rollback receipt verified');
    }
  }

  assert.deepEqual(errors, []);
  console.log('Copilot browser: register, keyboard dry-run, source, comparison, reviewer and narrow layout passed');
} finally {
  await browser.close();
}

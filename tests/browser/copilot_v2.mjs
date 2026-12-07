import assert from 'node:assert/strict';

const playwright = await import(process.env.OPSPILOT_BROWSER_PLAYWRIGHT || 'playwright');
const baseUrl = new URL(process.env.OPSPILOT_BROWSER_URL);
assert.equal(baseUrl.hostname, '127.0.0.1', 'Use a provisioned loopback fixture workspace');

const browser = await playwright.chromium.launch({ channel: 'chrome' });
const errors = [];
const phase = Number(process.env.COPILOT_VERIFY_PHASE || '1');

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
  const reason = `브라우저 수용 ${Date.now()}`;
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

  if (phase >= 2) {
    const highRiskReason = `고위험 승인 수용 ${Date.now()}`;
    const permission = await registerAndCalculate(author, /권한|permission/i, highRiskReason, page =>
      page.locator('#copilot-grant').selectOption('true'),
    );
    await reviewer.setViewportSize({ width: 1280, height: 860 });
    await reviewer.reload();
    await reviewer.getByRole('heading', { name: '운영 코파일럿' }).waitFor();
    await reviewer.getByRole('button', { name: new RegExp(highRiskReason) }).click();
    const approve = reviewer.getByRole('button', { name: '조건부 승인', exact: true });
    await approve.waitFor();
    assert.equal(await approve.isEnabled(), false);
    for (const label of ['영향 대상과 전파 범위 확인', '현재 규정과 인용 근거 확인', '원복 범위와 조건 확인']) {
      const attesting = responseFor(reviewer, `/api/v2/change-requests/${permission.id}/checklist`, 'POST');
      await reviewer.getByLabel(label, { exact: true }).check();
      assert.equal((await attesting).status(), 200);
    }
    const approving = responseFor(reviewer, `/api/v2/change-requests/${permission.id}/decision`, 'POST');
    await approve.click();
    const decision = await approving;
    assert.equal(decision.status(), 200, await decision.text());
    assert.equal((await decision.json()).state, 'APPROVED');
    console.log('Copilot browser: high-risk controls locked until independent reviewer confirmed every item');
  }

  assert.deepEqual(errors, []);
  console.log('Copilot browser: register, keyboard dry-run, source, comparison, reviewer and narrow layout passed');
} finally {
  await browser.close();
}

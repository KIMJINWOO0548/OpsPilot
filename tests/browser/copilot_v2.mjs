import assert from 'node:assert/strict';

const playwright = await import(process.env.OPSPILOT_BROWSER_PLAYWRIGHT || 'playwright');
const baseUrl = new URL(process.env.OPSPILOT_BROWSER_URL);
assert.equal(baseUrl.hostname, '127.0.0.1', 'Use a provisioned loopback fixture workspace');

const browser = await playwright.chromium.launch({ channel: 'chrome' });
const errors = [];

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

try {
  const author = await pageFor('AUTHOR');
  await author.getByRole('button', { name: '새 변경 요청', exact: true }).click();
  const catalog = author.getByLabel('변경 대상');
  const config = catalog.locator('option').filter({ hasText: /알림|alert-interval/i }).first();
  await config.waitFor({ state: 'attached' });
  await catalog.selectOption(await config.getAttribute('value'));
  await author.getByLabel('알림 간격(분)', { exact: true }).fill('20');
  const reason = `브라우저 수용 ${Date.now()}`;
  await author.getByLabel('변경 사유', { exact: true }).fill(reason);

  const registering = responseFor(author, '/api/v2/change-requests', 'POST');
  await author.getByRole('button', { name: '요청 등록', exact: true }).click();
  const registration = await registering;
  assert.equal(registration.status(), 201, await registration.text());
  const { id } = await registration.json();

  const calculating = responseFor(author, `/api/v2/change-requests/${id}/dry-runs`, 'POST');
  const calculate = author.getByRole('button', { name: '영향도 계산', exact: true });
  await calculate.focus();
  await author.keyboard.press('Enter');
  const impact = await calculating;
  assert.equal(impact.status(), 201, await impact.text());
  assert.ok((await impact.json()).counts.length >= 2);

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
  await entry.waitFor();
  if (!(await reviewer.getByRole('heading', { name: '운영 코파일럿' }).isVisible())) {
    await entry.click();
  }
  await reviewer.getByRole('button', { name: new RegExp(reason) }).waitFor();
  await reviewer.setViewportSize({ width: 390, height: 680 });
  await reviewer.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth);
  assert.deepEqual(errors, []);
  console.log('Copilot browser: register, keyboard dry-run, source, comparison, reviewer and narrow layout passed');
} finally {
  await browser.close();
}

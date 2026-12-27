import assert from 'node:assert/strict';

const playwright = await import(process.env.OPSPILOT_BROWSER_PLAYWRIGHT || 'playwright');
const baseUrl = new URL(process.env.OPSPILOT_BROWSER_URL);
assert.equal(baseUrl.hostname, '127.0.0.1', 'Use a provisioned loopback fixture workspace');

export const browser = await playwright.chromium.launch({ channel: 'chrome' });
export const errors = [];

export async function capture(page, name) {
  const issues = await page.locator('.copilot-shell').evaluate(async root => {
    await document.fonts.ready;
    const small = matchMedia('(max-width: 760px)').matches;
    const hit = small || matchMedia('(any-pointer: coarse)').matches ? 44 * 96 / 72 : 44;
    const failures = new Set();
    for (const element of root.querySelectorAll('*')) {
      if (!element.checkVisibility() || element.closest('[aria-hidden="true"], svg, .skip')) continue;
      const id = element.tagName.toLowerCase() + '.' + element.className;
      const isField = element.matches('input:not([type=checkbox]), select, textarea');
      const text = [...element.childNodes].some(node => node.nodeType === Node.TEXT_NODE && node.textContent.trim());
      const size = parseFloat(getComputedStyle(element).fontSize);
      if ((text || isField) && size < (small ? 15 : 13)) failures.add(`${id} text ${size}px`);
      if (isField || element.matches('button, summary, .copilot-checklist label')) {
        const {width, height} = element.getBoundingClientRect();
        if (Math.min(width, height) + 0.02 < hit) failures.add(`${id} target ${width}×${height}`);
      }
      if (element.matches('.copilot-queue, .copilot-inspector, .copilot-analysis, .copilot-shell') &&
          element.scrollWidth > element.clientWidth) failures.add(`${id} horizontal scroll`);
    }
    if (document.documentElement.scrollWidth > innerWidth) failures.add('document horizontal scroll');
    return [...failures];
  });
  errors.push(...issues.map(issue => `${name}: ${issue}`));
  if (process.env.OPSPILOT_VERIFY_DIR) {
    await page.screenshot({path: `${process.env.OPSPILOT_VERIFY_DIR}/${name}.png`});
  }
}

export async function pageFor(account) {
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

export function responseFor(page, path, method) {
  return page.waitForResponse(response =>
    new URL(response.url()).pathname === path && response.request().method() === method,
  );
}

export async function registerAndCalculate(page, target, reason, setParameter) {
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

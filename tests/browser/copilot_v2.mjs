import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {browser, capture, errors, pageFor, registerAndCalculate, responseFor} from './copilot_session.mjs';

const phase = Number(process.env.COPILOT_VERIFY_PHASE || '1');
// The isolated runner creates an empty workspace. Distinguish runs on a shared local DB.
const suffix = process.env.OPSPILOT_BROWSER_FRESH === '1' ? '' : ` · ${crypto.randomUUID().slice(0, 6)}`;

try {
  const author = await pageFor('AUTHOR');
  const reason = `점검 지연 방지를 위해 알림 간격을 20분으로 단축${suffix}`;
  const { id, impact } = await registerAndCalculate(author, /알림|alert-interval/i, reason, page =>
    page.getByLabel('알림 간격(분)', { exact: true }).fill('20'),
  );
  assert.ok(impact.counts.length >= 2);
  if (phase >= 2) {
    const paths = author.getByRole('list', {name: '요청 시점의 영향 경로'});
    await paths.getByText('job-notify', {exact: true}).waitFor();
    assert.equal(await paths.getByRole('listitem').count(), 2);
    assert.match(await paths.getByRole('listitem').last().innerText(), /job-monitor.*job-notify/s);
    await capture(author, 'dependencies');
  }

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
  if (phase < 3 && process.env.OPSPILOT_BROWSER_FRESH === '1') {
    const capabilities = await reviewer.request.get(new URL('/api/v2/capabilities', reviewer.url()).href);
    assert.equal(capabilities.status(), 200);
    const enabled = await capabilities.json();
    assert.equal(enabled.phase, phase);
    assert.equal(enabled.enabledActions.includes('REVIEW'), phase === 2);
    assert.ok(!enabled.enabledActions.includes('START_EXECUTION'));
    if (phase === 1) {
      assert.equal(await reviewer.locator('.copilot-review-panel').count(), 0);
      assert.equal(await reviewer.getByRole('button', {name: '조건부 승인', exact: true}).count(), 0);
      await capture(reviewer, 'impact-only');
    }
  }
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
    const highRiskReason = `교대 근무 중 점검 이력 조회를 위한 임시 읽기 권한${suffix}`;
    const permission = await registerAndCalculate(author, /권한|permission/i, highRiskReason, page =>
      page.locator('#copilot-grant').selectOption('true'),
    );
    await reviewer.setViewportSize({ width: 1280, height: 860 });
    await reviewer.reload();
    await reviewer.getByRole('heading', { name: '운영 코파일럿' }).waitFor();
    await reviewer.keyboard.press('/');
    const queueSearch = reviewer.getByRole('searchbox', {name: '변경 요청 검색'});
    assert.ok(await queueSearch.evaluate(el => el === document.activeElement));
    const filters = reviewer.getByRole('group', {name: '요청 상태'});
    const searched = responseFor(reviewer, '/api/v2/change-requests/search', 'POST');
    await queueSearch.fill(highRiskReason);
    assert.equal((await searched).status(), 200);
    await reviewer.getByRole('button', { name: new RegExp(highRiskReason) }).waitFor();
    assert.equal(await reviewer.getByRole('button', { name: new RegExp(reason) }).count(), 0);
    const filtered = responseFor(reviewer, '/api/v2/change-requests/search', 'POST');
    await filters.getByRole('button', {name: '승인 완료'}).click();
    assert.equal((await filtered).status(), 200);
    await reviewer.getByText('조건에 맞는 요청이 없습니다.').waitFor();
    await reviewer.getByText('검색어를 지우고 ‘전체’를 선택하세요.', {exact: true}).waitFor();
    assert.equal(await reviewer.getByRole('button', {name: new RegExp(highRiskReason)}).count(), 0);
    await queueSearch.fill('');
    await filters.getByRole('button', {name: '전체'}).click();
    await reviewer.getByRole('button', { name: new RegExp(highRiskReason) }).click();
    const approve = reviewer.getByRole('button', { name: '조건부 승인', exact: true });
    await approve.waitFor();
    assert.equal(await approve.isEnabled(), false);
    await reviewer.getByText('원복 기준 10분', {exact: true}).waitFor();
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
    async function attest(label) {
      // Checked state belongs to the server. A click alone cannot attest a review.
      const checkbox = reviewer.getByLabel(label, { exact: true });
      const [attesting] = await Promise.all([
        responseFor(reviewer, `/api/v2/change-requests/${permission.id}/checklist`, 'POST'),
        checkbox.click(),
      ]);
      assert.equal(attesting.status(), 200, await attesting.text());
      await reviewer.waitForFunction(input => input.checked && input.disabled, await checkbox.elementHandle());
      return (await attesting.json()).checklist;
    }
    for (const label of ['영향 대상과 전파 범위 확인', '현재 규정과 인용 근거 확인', '원복 범위와 조건 확인']) {
      await attest(label);
    }
    assert.equal(await approve.isEnabled(), true);
    const ttl = reviewer.locator('[name=activeTtlSeconds]');
    const windowField = reviewer.locator('[name=observationWindowSeconds]');
    await ttl.fill('30');
    assert.equal(await windowField.getAttribute('aria-invalid'), 'true');
    assert.equal(await approve.isEnabled(), false);
    await windowField.fill('10');
    assert.equal(await approve.isEnabled(), false);
    assert.equal(await reviewer.getByLabel('원복 범위와 조건 확인', { exact: true }).isChecked(), false);
    await reviewer.getByText(/조건이 바뀌었습니다/).waitFor();
    assert.equal(await reviewer.getByRole('checkbox', { checked: true }).count(), 2);
    await reviewer.getByText('원복 기준 30초', {exact: true}).waitFor();
    await reviewer.locator('[name=errorThresholdBps]').fill('');
    await reviewer.setViewportSize({ width: 390, height: 844 });
    await reviewer.getByRole('button', {name: '승인 검토', exact: true}).click();
    await reviewer.waitForFunction(() => document.activeElement?.id === 'copilot-review-title');
    await reviewer.getByText(/조건이 바뀌었습니다/).evaluate(el => el.scrollIntoView({block: 'center', behavior: 'instant'}));
    await capture(reviewer, 'narrow');
    assert.equal(await reviewer.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), true);
    await reviewer.setViewportSize({ width: 1280, height: 860 });
    const finalChecks = await attest('원복 범위와 조건 확인');
    assert.equal(finalChecks.confirmedConditions.activeTtlSeconds, 30);
    assert.equal(finalChecks.confirmedConditions.observationWindowSeconds, 10);
    assert.equal(finalChecks.confirmedConditions.errorThresholdBps, null);
    assert.equal(await approve.isEnabled(), true);
    const approving = responseFor(reviewer, `/api/v2/change-requests/${permission.id}/decision`, 'POST');
    await approve.click();
    const decision = await approving;
    assert.equal(decision.status(), 200, await decision.text());
    assert.equal((await decision.json()).state, 'APPROVED');
    console.log('Copilot browser: high-risk controls locked until independent reviewer confirmed every item');
    if (phase === 2) {
      await reviewer.getByText('이 환경은 승인까지 지원합니다. 카나리는 Phase 3에서 별도로 시작합니다.').waitFor();
      assert.equal(await reviewer.getByRole('button', {name: '카나리 시작', exact: true}).count(), 0);
      await reviewer.locator('.copilot-inspector').evaluate(panel => panel.scrollTo(0, 0));
      const times = await reviewer.locator('.copilot-approval time').all();
      assert.equal(times.length, 2);
      for (const time of times) {
        assert.ok(await time.evaluate(el => el.offsetHeight < parseFloat(getComputedStyle(el).lineHeight) * 1.1));
      }
      await capture(reviewer, 'approval-only');
    }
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
      await reviewer.getByText('원복 완료 시각', {exact: true}).waitFor();
      await reviewer.getByText('실제 적용 시간', {exact: true}).waitFor();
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
      const completion = reviewer.locator('dt:text-is("원복 완료 시각") + dd time');
      assert.equal(await completion.getAttribute('datetime'), receipt.occurredAt);
      await reviewer.getByText('실제 적용 시간', {exact: true}).waitFor();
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
      const more = reviewer.getByRole('button', {name: '요청 더 보기'});
      await more.waitFor();
      const row = reviewer.getByRole('button', {name: new RegExp(highRiskReason)});
      assert.equal(await row.count(), 0);
      await queueSearch.fill(highRiskReason);
      await row.waitFor();
      assert.equal(await more.count(), 0);
      await row.click();
      await reviewer.getByText('원복 판정 근거', {exact: true}).waitFor();
      await reviewer.setViewportSize({width: 390, height: 680});
      await reviewer.getByRole('button', {name: '목록으로 돌아가기'}).click();
      assert.ok(await row.evaluate(element => document.activeElement === element && element.hasAttribute('aria-current')));
      assert.equal(await queueSearch.inputValue(), highRiskReason);
      await queueSearch.fill('');
      await more.click();
      await row.waitFor();
      console.log('Copilot browser: separate start, EIE observation, evidence retained, TTL and rollback receipt verified');
    }
  }

  assert.deepEqual(errors, []);
  console.log('Copilot browser: register, keyboard dry-run, source, comparison, reviewer and narrow layout passed');
} finally {
  await browser.close();
}

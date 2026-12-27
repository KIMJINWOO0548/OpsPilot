// Drive the authored Stageshow loop by virtual time. The preview never calls the API.
import assert from 'node:assert/strict';
import {mkdir, mkdtemp, readFile, writeFile} from 'node:fs/promises';
import {stripTypeScriptTypes} from 'node:module';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {execFileSync} from 'node:child_process';

const {chromium} = await import(process.env.OPSPILOT_BROWSER_PLAYWRIGHT || 'playwright');
const url = new URL(process.env.OPSPILOT_DEMO_URL || 'http://127.0.0.1:5192/demo/');
assert.equal(url.hostname, '127.0.0.1');
const destination = process.argv.slice(2).find(arg => arg !== '--film');
const output = destination ? resolve(destination) : await mkdtemp(join(tmpdir(), 'opspilot-film-'));
console.log('Output', output);
const film = process.argv.includes('--film');
const fps = 24;
const marks = ['compare', 'source', 'impact', 'verified', 'changed', 'checked', 'approved', 'active', 'due', 'rollback', 'export', 'complete'];
const source = await readFile(new URL('./stageshow/clock.ts', import.meta.url), 'utf8');
const clock = stripTypeScriptTypes(source).replace(/^export /gm, '');
const browser = await chromium.launch({channel: 'chrome'});
const errors = [];

async function rehearse(width, height, compact) {
  const record = film && !compact;
  const page = await browser.newPage({viewport: {width, height}, reducedMotion: 'no-preference'});
  page.setDefaultTimeout(60000);
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', msg => {
    if (msg.type() === 'error' || msg.text().includes('[stageshow]')) errors.push(msg.text());
  });
  page.on('request', req => {
    if (req.url().startsWith('http') && (new URL(req.url()).origin !== url.origin || new URL(req.url()).pathname.startsWith('/api/'))) errors.push(req.url());
  });
  await page.addInitScript({content: clock + '\ninstallVirtualClock({fps: ' + fps + '});'});
  await page.goto(url.href, {waitUntil: 'networkidle'});
  await page.bringToFront();
  const stage = page.locator('.ss-stage');
  await stage.waitFor({state: 'visible'});
  await page.evaluate(async () => {
    await document.fonts.ready;
    await window.__stageshow.clock.settle();
  });
  // The native intersection observer can still be pending after the virtual clock settles.
  await page.locator('.ss-stage:not([data-offscreen])').waitFor({state: 'visible'});
  const clip = await stage.boundingBox();
  assert.ok(clip && clip.width <= width && clip.height <= height);
  const frames = join(output, 'frames');
  if (record) await mkdir(frames);
  const timeline = {};
  let actionBottom;
  for (let frame = 0; frame < fps * 40; frame++) {
    const mark = await stage.getAttribute('data-mark');
    if (mark && !Object.hasOwn(timeline, mark)) {
      timeline[mark] = +(frame / fps).toFixed(3);
      const state = await stage.evaluate(el => {
        const panel = el.querySelector('.pilot');
        const rect = panel.getBoundingClientRect();
        const footer = panel.querySelector('footer').getBoundingClientRect();
        const overflow = [...panel.querySelectorAll('*')].filter(node => {
          const b = node.getBoundingClientRect();
          return b.width && b.height && (b.right > rect.right + 1 || b.left < rect.left - 1 || b.bottom > rect.bottom + 1 ||
            (node.closest('.pd-workspace') && b.bottom > footer.top + 1) ||
            (node.clientWidth && node.scrollWidth > node.clientWidth + 1));
        });
        return {
          overflow: overflow.map(node => [node.outerHTML.slice(0, 60), node.clientWidth, node.scrollWidth, node.getBoundingClientRect().bottom]),
          cards: [...panel.querySelectorAll('.pd-cards h3')].map(heading => heading.innerText.trim()),
          bottom: panel.querySelector('.pd-actions')?.getBoundingClientRect().bottom,
          locked: panel.querySelector('[data-target="approve"]')?.disabled,
          checked: panel.querySelectorAll('[aria-checked="true"]').length,
          ttl: panel.querySelector('[data-target="ttl"]')?.textContent,
          permission: panel.querySelector('.pd-review .pd-list div:last-child dd')?.textContent,
          text: panel.innerText,
        };
      });
      if (mark !== 'complete') await page.screenshot({clip, path: join(output, width + '-' + mark + '.png')});
      assert.deepEqual(state.overflow, [], mark + ' overflow ' + JSON.stringify(state.overflow));
      if (['impact', 'verified', 'changed', 'checked'].includes(mark)) {
        assert.equal(state.cards.length, 3);
        assert.match(state.cards[0], /요청 요약/);
        assert.deepEqual(state.cards.slice(1), ['근거 문서', '위험도']);
        assert.match(state.text, /감사 로그/);
        assert.match(state.text, /반려/);
        assert.ok(state.bottom);
        actionBottom ??= state.bottom;
        assert.equal(state.bottom, actionBottom);
      }
      if (mark === 'source') {
        assert.match(state.text, /수동으로 점검/);
        assert.match(state.text, /보류 권고/);
        assert.equal(state.locked, undefined);
      }
      if (mark === 'impact') {
        assert.equal(state.checked, 0);
        assert.equal(state.locked, true);
      }
      if (mark === 'verified' || mark === 'checked') {
        assert.equal(state.checked, 3);
        assert.equal(state.locked, false);
        assert.equal(state.ttl, mark === 'verified' ? '60' : '30');
      }
      if (mark === 'changed') {
        assert.equal(state.checked, 2);
        assert.equal(state.locked, true);
        assert.equal(state.ttl, '30');
        assert.match(state.text, /재확인 필요/);
      }
      if (mark === 'approved') assert.match(state.text, /카나리 시작/);
      if (mark === 'active') assert.match(state.text, /카나리 활성/);
      if (mark === 'due') {
        assert.equal(state.permission, '허용');
        assert.match(state.text, /워커 처리 대기/);
        assert.doesNotMatch(state.text, /원복 영수증|원복 완료/);
      }
      if (mark === 'rollback') {
        assert.equal(state.permission, '허용 안 함');
        assert.match(state.text, /실제 적용 32초/);
        assert.match(state.text, /원복 영수증/);
      }
      if (mark === 'export') assert.match(state.text, /PDF 저장 완료/);
    }
    if (mark === 'complete') break;
    if (record) await page.screenshot({clip, path: join(frames, String(frame).padStart(4, '0') + '.png')});
    const advanced = await page.evaluate(async ({mark, record}) => {
      const stage = document.querySelector('.ss-stage');
      let n = 0;
      do {
        await window.__stageshow.clock.step();
        n++;
      } while (!record && n < 48 && stage.getAttribute('data-mark') === mark);
      return n;
    }, {mark, record});
    frame += advanced - 1;
  }
  assert.deepEqual(errors, []);
  if (!timeline.complete) {
    const position = await stage.evaluate(el => ({
      width: innerWidth, hidden: document.hidden, offscreen: el.hasAttribute('data-offscreen'),
      frame: window.__stageshow.clock.frame, step: el.querySelector('.pilot')?.dataset.step,
      checks: el.querySelectorAll('[aria-checked=true]').length,
    }));
    throw new Error(`Incomplete Stageshow timeline ${JSON.stringify({timeline, position})}`);
  }
  assert.deepEqual(Object.keys(timeline), marks);
  console.log({width, timeline});
  await page.emulateMedia({reducedMotion: 'reduce'});
  await page.reload({waitUntil: 'networkidle'});
  await page.evaluate(async () => { await document.fonts.ready; await window.__stageshow.clock.settle(); });
  await page.locator('.pilot[data-step="source"]').waitFor({state: 'visible'});
  await page.screenshot({clip, path: join(output, 'opspilot-web-preview' + (compact ? '-mobile' : '') + '.png')});
  assert.deepEqual(errors, []);
  await page.close();
  return timeline;
}

await mkdir(output, {recursive: true});
try {
  await rehearse(390, 800, true);
  const timeline = await rehearse(1080, 648, false);
  await writeFile(join(output, 'timeline.json'), JSON.stringify({fps, timeline}, null, 2));
} finally {
  await browser.close();
}

if (film) {
  const encode = (...args) => execFileSync('ffmpeg', ['-nostdin', '-v', 'error', '-n', '-framerate', String(fps),
    '-i', 'frames/%04d.png', ...args], {cwd: output, stdio: 'inherit'});
  encode('-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', 'opspilot-web-demo.mp4');
  encode('-filter_complex', 'fps=12,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle',
    '-loop', '0', 'opspilot-web-demo.gif');
}

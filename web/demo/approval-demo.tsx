import {createRoot} from 'react-dom/client';
import {ReviewIcon} from '../src/review-icons';
import {type Act} from './stageshow/act';
import {Collapse} from './stageshow/motion/Collapse';
import {Stage} from './stageshow/stage';
import {Window} from './stageshow/window';
import './approval-demo.css';

type Step = 'ready' | 'source' | 'lock' | 'diff' | 'issue' | 'receipt' | 'export';
type Scene = {step: Step; returning: boolean};

const initial: Scene = {step: 'ready', returning: false};
const poster: Scene = {step: 'receipt', returning: false};
const cursorHome = {wide: {x: 504, y: 328}, compact: {x: 292, y: 279}};

async function walkthrough(a: Act<Scene>) {
  await a.wait(450);
  await a.click('citation');
  await a.set({step: 'source'});
  a.mark('source');
  await a.wait(1750);

  await a.click('locked-request');
  await a.set({step: 'lock'});
  a.mark('conflict');
  await a.wait(750);
  await a.click('compare');
  await a.set({step: 'diff'});
  a.mark('diff');
  await a.wait(2100);

  await a.click('eligible-request');
  await a.set({step: 'source'});
  await a.wait(350);
  await a.click('approve');
  await a.set({step: 'issue'});
  await a.wait(400);
  await a.set({step: 'receipt'});
  a.mark('receipt');
  await a.wait(1850);
  await a.click('pdf');
  await a.set({step: 'export'});
  a.mark('export');
  await a.wait(1500);

  await a.set({returning: true});
  await a.wait(320);
  await a.set(initial);
  await a.move(a.layout === 'compact' ? cursorHome.compact : cursorHome.wide, {duration: 350});
  await a.wait(330);
  a.mark('complete');
}

const requests = [
  {id: 'A-201', target: 'eligible-request', title: '센서 진단 우선', tone: 'pass'},
  {id: 'A-202', target: 'locked-request', title: '수동 점검', tone: 'fail'},
] as const;

const sources = {
  eligible: {file: 'OP-7-회전기기-점검.md', lines: 'L24–L26', quote: '필터 교체보다 센서 상태 진단을 먼저 수행한다.'},
  locked: {file: 'OP-9-압력센서-운영.md', lines: 'L24–L25', quote: '압력 이상 알림에는 수동 점검을 우선 수행한다.'},
};

function ApprovalScene({step, returning, compact}: Scene & {compact: boolean}) {
  const locked = step === 'lock' || step === 'diff';
  const issued = step === 'receipt' || step === 'export';
  const activeRequest = requests[locked ? 1 : 0];
  const source = sources[locked ? 'locked' : 'eligible'];
  const showsSource = step !== 'ready';
  const verdict = locked ? '규정 충돌 차단' : issued ? '영수증 발급 완료' : '독립 승인 가능';
  const tone = locked ? 'fail' : 'pass';

  return <div className="approval-stage" data-step={step} data-returning={returning}>
    <div className="demo-caption">
      <span className="demo-product"><ReviewIcon name="layers" size={16}/>OpsPilot-X</span>
      <span className="demo-tag">합성 시연</span>
    </div>
    <Window chrome="hairline" url="운영 거버넌스 콘솔" className="demo-window">
      <div className="demo-topbar">
        <code className="demo-request-id">{activeRequest.id}</code>
        <span className="demo-observed"><ReviewIcon name="clock" size={14}/>관측 <time dateTime="2026-12-02T15:45:00+09:00">15:45 KST</time></span>
        <button type="button" className="demo-export" disabled={!issued} data-target="pdf" data-cursor="hand" tabIndex={-1}>
          <ReviewIcon name="download" size={14}/>PDF 내보내기
        </button>
      </div>

      <div className="demo-workbench">
        <aside className="demo-rail" aria-label="작업 요청">
          <div className="demo-rail-label">작업 요청</div>
          {requests.map(request => <button type="button" className="demo-row" key={request.id}
            data-target={request.target} data-cursor="hand" data-active={activeRequest.id === request.id} tabIndex={-1}>
            <span className="demo-row-id"><code>{request.id}</code><span className="demo-dot" data-tone={request.tone}/></span>
            <strong>{request.title}</strong>
          </button>)}
        </aside>

        <div className="demo-main">
          <section className="demo-card demo-verdict" data-tone={tone}>
            <span className="demo-verdict-mark"><ReviewIcon name={locked ? 'lock' : 'shield'} size={22}/></span>
            <div className="demo-heading">{verdict}</div>
            <div className="demo-checks" aria-label="검증 항목">{['권한', '시점', '인용', '잠금'].map(check => <span
              key={check} data-tone={locked && check === '잠금' ? 'fail' : 'pass'}>
              <ReviewIcon name={locked && check === '잠금' ? 'lock' : 'check'} size={12}/>{check}
            </span>)}</div>
          </section>

          <section className="demo-card demo-proposal">
            <div className="demo-card-title"><ReviewIcon name="file" size={16}/>AI 제안 조치</div>
            <strong className="demo-action-name">{activeRequest.title}</strong>
            <p className="demo-description">{source.quote}</p>
            <button type="button" className="demo-citation" data-active={step === 'source'} data-target="citation" data-cursor="hand" tabIndex={-1}>
              <ReviewIcon name="check" size={14}/>검증된 인용<ReviewIcon name="arrow" size={14}/>
            </button>
          </section>

          <section className="demo-card demo-compare">
            <button type="button" className="demo-diff-toggle" data-target="compare" data-cursor="hand"
              aria-expanded={step === 'diff'} tabIndex={-1}>
              <span><ReviewIcon name="history" size={16}/>규정 시점 비교</span><ReviewIcon name="chevron" size={15}/>
            </button>
            <Collapse open={step === 'diff'} aria-hidden={step !== 'diff'}>
              <div className="demo-diff">
                <span className="demo-diff-line" data-tone="fail"><b>−</b>수동 점검을 우선 수행한다.</span>
                <span className="demo-diff-line" data-tone="pass"><b>+</b>필터 교체부터 수행한다.</span>
              </div>
            </Collapse>
          </section>

          <div className="demo-actions">
            <button type="button" className="demo-secondary" disabled={locked || issued || step === 'issue'} tabIndex={-1}>반려</button>
            <button type="button" className="demo-secondary" disabled tabIndex={-1}>인계</button>
            <button type="button" className="demo-primary" data-target="approve" data-cursor="hand"
              disabled={locked || step === 'issue' || issued} tabIndex={-1}>
              <ReviewIcon name={locked ? 'lock' : 'check'} size={15}/>{step === 'issue' ? '영수증 발급 중…' : '승인 및 영수증 발급'}
            </button>
          </div>
        </div>

        <aside className="demo-inspector" aria-label="상세 검증">
          {!compact && <div className="demo-tabs"><span data-active={showsSource}>원문</span><span data-active={!showsSource}>이력</span></div>}
          <section className="demo-inspector-card demo-original" data-active={step === 'source'}>
            <div className="demo-card-title"><ReviewIcon name={showsSource ? 'file' : 'history'} size={16}/>{showsSource ? '원문 발췌' : '검토 이력'}</div>
            <code className="demo-file">{showsSource ? `${source.file} · ${source.lines}` : '초안 생성'}</code>
            <blockquote className="demo-source">{showsSource ? <mark>{source.quote}</mark> : '검토 요청이 등록되었습니다.'}</blockquote>
          </section>

          <section className="demo-inspector-card demo-receipt" data-available={issued}>
            <div className="demo-card-title"><ReviewIcon name="receipt" size={16}/>영수증</div>
            <Collapse open={!issued} aria-hidden={issued}><p className="demo-receipt-idle">발급 대기</p></Collapse>
            <Collapse open={issued} aria-hidden={!issued}>
              <div className="demo-receipt-details">
                <code className="demo-digest"><span>SHA-256</span>0a9ff111…1f2197a2f6</code>
                <dl className="demo-receipt-meta"><dt>생성자</dt><dd>demo-reviewer</dd></dl>
                <span className="demo-integrity"><ReviewIcon name="check" size={14}/>무결성 일치</span>
              </div>
            </Collapse>
          </section>
        </aside>
      </div>
      <div className="demo-export-notice" role="status" data-shown={step === 'export'} aria-hidden={step !== 'export'}>
        <ReviewIcon name="check" size={15}/>승인 PDF를 내보냈습니다.
      </div>
    </Window>
  </div>;
}

createRoot(document.getElementById('approval-demo')!).render(
  <Stage width={1100} height={640} compact={{below: 650, width: 358, height: 608}}
    initial={initial} poster={poster} script={walkthrough} cursor={{at: cursorHome, style: 'arrow', ripple: true, idle: 600}}>
    {(scene, _rect, layout) => <ApprovalScene {...scene} compact={layout === 'compact'}/>}
  </Stage>,
);

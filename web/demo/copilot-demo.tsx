import {createRoot} from 'react-dom/client';
import {ReviewIcon as Icon} from '../src/review-icons';
import type {Act} from './stageshow/act';
import {Stage} from './stageshow/stage';
import './copilot-demo.css';

const captions = {
  compare: '같은 요청을 세 시점에서 비교합니다.',
  source: '뒤늦게 기록된 정정으로 점검 순서가 달라졌습니다.',
  impact: '다른 요청에서 권한 변경 범위를 확인합니다.',
  verified: '검토자가 원복 기준 60초를 확인했습니다.',
  changed: '30초로 바꾸면 원복 조건을 다시 확인해야 합니다.',
  checked: '새 조건까지 확인하면 승인할 수 있습니다.',
  approved: '승인한 검토자가 카나리를 별도로 시작합니다.',
  active: '모의 역할에 읽기 권한을 잠시 부여합니다.',
  due: '30초가 지났습니다. 아직 권한이 남아 있습니다.',
  rollback: '워커가 권한을 회수했습니다. 실제 적용 시간은 32초입니다.',
  export: '원복 사유와 적용 조건을 PDF로 남깁니다.',
};
type Step = keyof typeof captions;
type Scene = {step: Step; checked: number; ttl: string; elapsed: number; leaving: boolean};
const initial: Scene = {step: 'compare', checked: 0, ttl: '60', elapsed: 0, leaving: false};
const home = {wide: {x: 586, y: 160}, compact: {x: 308, y: 131}};

async function walkthrough(a: Act<Scene>) {
  async function fadeOut() {
    await a.set({leaving: true});
    await a.wait(165);
  }
  async function show(step: Step, duration: number, rest?: {x: number; y: number}) {
    if (step === 'impact' || step === 'approved') await fadeOut();
    await a.set({step, leaving: false});
    if (rest) await a.move(rest, {duration: 320});
    else await a.wait(300);
    a.mark(step);
    await a.wait(duration);
  }
  await show('compare', 1500);
  await a.click('correction');
  await show('source', 2450, a.layout === 'compact' ? {x: 191, y: 321} : {x: 735, y: 338});
  await a.click('permission');
  await show('impact', 1950);
  for (let i = 1; i <= 3; i++) {
    await a.click('check-' + i);
    await a.set({checked: i});
    await a.wait(260);
  }
  await show('verified', 1150);
  await a.click('ttl', {double: true});
  await a.set({ttl: '', checked: 2, step: 'changed'});
  await a.type('ttl', '30', {interval: 150});
  await show('changed', 1680, a.layout === 'compact' ? {x: 294, y: 408} : {x: 753, y: 387});
  await a.click('check-3');
  await a.set({checked: 3});
  await show('checked', 1300);
  await a.click('approve');
  await show('approved', 1800);
  await a.click('start');
  await show('active', 420, a.layout === 'compact' ? {x: 306, y: 340} : {x: 606, y: 406});
  for (let elapsed = 1; elapsed <= 30; elapsed++) {
    await a.set({elapsed});
    await a.wait(72);
  }
  await show('due', 1690);
  await show('rollback', 2380);
  await a.click('pdf');
  await show('export', 1700, a.layout === 'compact' ? {x: 227, y: 399} : {x: 724, y: 492});
  await a.move(a.layout === 'compact' ? home.compact : home.wide, {duration: 510});
  await fadeOut();
  await a.set(initial);
  await a.wait(370);
  a.mark('complete');
}

const policies = [
  ['요청 당시', '센서 진단 우선', '유효·관측  09:00'],
  ['현재 근거로 본 요청 당시', '수동 점검', '유효  09:00\n관측  09:30'],
  ['현재 적용', '현장 점검 우선', '유효·관측  09:30'],
];
const checks = ['영향 대상과 전파 범위 확인', '현재 규정과 인용 근거 확인', '원복 범위와 조건 확인'];

function Trace({source}: {source: boolean}) {
  return <>
    <section className="pd-analysis">
      <div className="pd-context"><Icon name="settings"/> A-103 · 점검 알림 간격</div>
      <h2>교대 근무 중 설비 점검 주기 단축</h2>
      <div className="pd-sub"><Icon name="history"/>점검 우선순위 · 시점 비교<small>두 차례 변경</small></div>
      <ol className="pd-points">
        {policies.map(([title, action, times], i) => <li key={title} data-selected={source && i === 1}>
          <div><strong>{title}</strong><span>{action}</span></div>
          <div><code>{times}</code>
            <button tabIndex={-1} data-target={i === 1 ? 'correction' : undefined} data-cursor="hand">
              <Icon name="file" size={14}/>SOP-A103 · v{i + 2}
            </button>
          </div>
        </li>)}
      </ol>
    </section>
    <aside className="pd-review">
      {source ? <div className="pd-source">
        <h3><Icon name="file"/>원문 발췌 <code>SOP-A103 · v3</code></h3>
        <blockquote><cite>점검 규정 §2 · 14–16행</cite><mark>교대 시간에는 필터 교체 전에 설비 상태를 수동으로 점검한다.</mark></blockquote>
        <dl className="pd-meta"><dt>유효 시작</dt><dd><code>09:00</code></dd><dt>기록</dt><dd><code>09:12</code></dd></dl>
      </div> : <h3><Icon name="shield"/>승인 검토 <small>고위험</small></h3>}
      <h2 className="pd-hold"><Icon name="lock" size={20}/>보류 권고</h2>
      <p className="pd-reason">요청 당시와 현재의 규정 근거가 달라졌습니다.</p>
      {!source && <p className="pd-reason">변경의 영향을 받는 의존 작업이 2건입니다.</p>}
      <button className="pd-action" tabIndex={-1} disabled><Icon name="lock"/>승인 잠금</button>
    </aside>
  </>;
}

function Conditions({ttl, editable = false}: {ttl: string; editable?: boolean}) {
  return <div className="pd-conditions">
    <div className="pd-limit">
      <strong>원복 기준 시간</strong>
      <span>{editable ? <code data-target="ttl" data-cursor="ibeam">{ttl}</code> : ttl}초</span>
    </div>
    <div className="pd-track"><i/></div>
    <div className="pd-meta">10초마다 집계<span>규정 충돌 1건부터 원복</span></div>
  </div>;
}

function Review({checked, ttl, step}: Pick<Scene, 'checked' | 'ttl' | 'step'>) {
  function check(index: number) {
    return <button tabIndex={-1} role="checkbox" aria-checked={checked > index}
      data-target={'check-' + (index + 1)} data-cursor="hand">
      <span>{checked > index && <Icon name="check" size={13}/>}</span>{checks[index]}
    </button>;
  }
  return <>
    <section className="pd-analysis pd-brief">
      <div className="pd-cards">
        <article>
          <h3><Icon name="key"/>요청 요약 <code>A-103</code></h3>
          <h2>야간 점검 이력 조회를 위한 임시 읽기 권한</h2>
          <p><code>fixture-reader</code>허용 안 함 <Icon name="arrow"/> <strong>허용</strong></p>
        </article>
        <article>
          <h3><Icon name="file"/>근거 문서</h3>
          <strong>SOP-A103</strong>
          <p><Icon name="ring"/>점검 규정 일치</p>
        </article>
        <article>
          <h3><Icon name="shield"/>위험도</h3>
          <strong className="pd-high">고위험</strong>
          <p>권한 조합 1개 변경</p>
        </article>
      </div>
      <section className="pd-audit">
        <h3><Icon name="history"/>감사 로그</h3>
        <ol><li>요청 등록</li><li>영향도 계산 완료</li></ol>
      </section>
    </section>
    <aside className="pd-review pd-decision">
      <h3><Icon name="shield"/>승인 검토</h3>
      <h2><Icon name="spark" size={20}/>조건부 승인 권고</h2>
      <p className="pd-reason">모의 역할에 읽기 권한을 추가합니다.</p>
      <div className="pd-checks">
        <strong>승인 전 필수 확인 <code>{checked} / 3</code></strong>
        {check(0)}
        {check(1)}
        <Conditions ttl={ttl} editable/>
        <div className="pd-confirm" data-changed={step === 'changed'}>
          {check(2)}{step === 'changed' && <small>재확인 필요</small>}
        </div>
      </div>
      <div className="pd-actions">
        <button tabIndex={-1}>반려</button>
        <button className="pd-action" tabIndex={-1} disabled={checked < 3} data-target="approve" data-cursor="hand">
          <Icon name={checked === 3 ? 'check' : 'lock'}/>조건부 승인
        </button>
      </div>
    </aside>
  </>;
}

function Execution({step, elapsed, ttl}: Pick<Scene, 'step' | 'elapsed' | 'ttl'>) {
  const ready = step === 'approved';
  const done = step === 'rollback' || step === 'export';
  return <>
    <section className="pd-analysis">
      <div className="pd-context"><Icon name="key"/> A-103 · 읽기 권한</div>
      <h2>야간 점검 이력 조회를 위한 임시 읽기 권한</h2>
      <h3><Icon name="clock"/>모의 카나리 실행</h3>
      <div className="pd-run">
        <strong><Icon name={done ? 'ring' : 'clock'} size={20}/>{done ? '원복 완료' : ready ? '시작 대기' : '카나리 활성'}</strong>
        <p>{done ? '읽기 권한 회수 · 적용 기한 만료' : ready ? '승인한 조건으로 모의 대상에만 적용합니다.' :
          step === 'due' ? '원복 조건 충족 · 워커 처리 대기' : '읽기 권한 허용 중 · 시간 단축 재생'}</p>
        {ready ? <button tabIndex={-1} className="pd-action" data-target="start" data-cursor="hand">카나리 시작<Icon name="arrow"/></button> :
          <><div className="pd-track"><i style={{width: elapsed / Number(ttl) * 100 + '%'}}/></div>
            <div className="pd-meta"><code>09:45:00</code><strong>{done ? '실제 적용 32초' : `${elapsed}초 / ${ttl}초`}</strong><code>{done ? '09:45:32' : '09:45:30'}</code></div></>}
      </div>
      {done && <div className="pd-receipt">
        <strong><Icon name="receipt"/>원복 영수증</strong>
        <div><code>d95ff474…788b5</code><span>JSON 받기</span>
          <button tabIndex={-1} data-target="pdf" data-cursor="hand"><Icon name={step === 'export' ? 'check' : 'download'}/>{step === 'export' ? 'PDF 저장 완료' : 'PDF 받기'}</button>
        </div>
      </div>}
    </section>
    <aside className="pd-review">
      <h3><Icon name="file"/>승인 기록</h3>
      <h2><Icon name="ring" size={20}/>조건부 승인 완료</h2>
      <p>승인자 <code>approver-1</code></p>
      <Conditions ttl={ttl}/>
      <dl className="pd-list">
        <div><dt>대상 역할</dt><dd><code>fixture-reader</code></dd></div>
        <div><dt>승인 전 필수 확인</dt><dd>3 / 3</dd></div>
        <div><dt>현재 읽기 권한</dt><dd>{!ready && !done ? '허용' : '허용 안 함'}</dd></div>
      </dl>
    </aside>
  </>;
}

function CopilotScene(scene: Scene) {
  const {step} = scene;
  const trace = step === 'compare' || step === 'source';
  const reviewing = step === 'impact' || step === 'verified' || step === 'changed' || step === 'checked';
  const approved = !trace && !reviewing;
  const section = trace ? 0 : reviewing ? 1 : step === 'approved' || step === 'active' || step === 'due' ? 2 : 3;
  return <div className="pilot" data-step={step} data-leaving={scene.leaving}>
    <header><b><Icon name="layers" size={18}/></b>OpsPilot-X<span><Icon name="spark"/>운영 코파일럿</span><small>로컬 합성 시연</small></header>
    <div className="pd-workspace">
      <nav>
        <h3>변경 요청 <code>2</code></h3>
        <div className="pd-search"><Icon name="search"/>ID, 대상, 사유 검색</div>
        <div className="pd-requests">
        <button tabIndex={-1} aria-current={trace}>
          <span>검토 대기<code>#74df023d</code></span>
          <strong><Icon name="settings"/>점검 알림 간격</strong>
          <p>교대 근무 중 설비 점검 주기 단축</p>
        </button>
        <button tabIndex={-1} data-target="permission" data-cursor="hand" aria-current={!trace}>
          <span data-approved={approved}>{approved ? '승인 완료' : '검토 대기'}<code>#dbab2bda</code></span>
          <strong><Icon name="key"/>읽기 권한</strong>
          <p>야간 점검 이력 조회를 위한 임시 읽기 권한</p>
        </button>
        </div>
      </nav>
      {trace ? <Trace source={step === 'source'}/> : reviewing ? <Review {...scene}/> : <Execution {...scene}/>}
    </div>
    <footer><div>{['시점 비교', '승인 검토', '모의 실행', '원복 증빙'].map((label, i) =>
      <span key={label} data-active={section === i}>{label}</span>)}</div><strong>{captions[step]}</strong></footer>
  </div>;
}

createRoot(document.getElementById('copilot-demo')!).render(
  <Stage width={1080} height={648} compact={{below: 740, width: 360, height: 698}}
    initial={initial} poster={{...initial, step: 'source'}} script={walkthrough}
    cursor={{at: home, style: 'arrow', ripple: true, idle: 600}}>
    {scene => <CopilotScene {...scene}/>}
  </Stage>,
);

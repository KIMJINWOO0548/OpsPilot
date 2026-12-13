import {useId, type FormEvent, type ReactNode} from 'react';
import {ReviewIcon} from './review-icons';

export function Brand() {
  return <span className="brand">
    <span className="brand-mark"><ReviewIcon name="layers" size={18}/></span>OpsPilot-X
  </span>;
}

export function Connection({health}: {health: boolean | null}) {
  return <span className="connection" data-connected={health}>
    <i/>{health ? 'API 연결됨' : health === false ? '연결 확인 필요' : '연결 확인 중'}
  </span>;
}

// A schematic, not a live observation. The lower rail follows when the
// same change becomes visible to the system.
function ObservationDiagram() {
  const ticks = useId();
  return <svg className="observation-diagram" viewBox="0 0 424 126" aria-hidden="true">
    <defs>
      <pattern id={ticks} width="12" height="36" patternUnits="userSpaceOnUse" y="42">
        <path d="M.5 0v5" stroke="#d4d4d8"/>
      </pattern>
    </defs>
    <path d="M0 42.5h424M0 78.5h424" stroke="#e4e4e7"/>
    <rect width="424" height="48" y="42" fill={`url(#${ticks})`}/>
    <path d="M132.5 13v87M288.5 24v87" stroke="#a1a1aa" strokeDasharray="2 4"/>
    <path d="M0 78.5h132.5M288.5 42.5H424" stroke="#a1a1aa" strokeWidth="1.5"/>
    <path d="M0 42.5h132.5c42 0 43 36 85 36H424" stroke="currentColor" strokeWidth="1.8" fill="none"/>
    <path d="M132.5 42.5h156m-156 36h156" stroke="#a1a1aa" strokeDasharray="3 4"/>
    <g fill="white" stroke="currentColor" strokeWidth="1.5">
      <circle cx="132.5" cy="42.5" r="5"/>
      <circle cx="288.5" cy="78.5" r="5"/>
    </g>
    <circle cx="288.5" cy="78.5" r="2" fill="currentColor"/>
    <g fill="currentColor" fontWeight="600" fontSize="13">
      <text x="145" y="27">규정 발효</text>
      <text x="276" y="104" textAnchor="end">시스템 관측</text>
    </g>
  </svg>;
}

type SignInProps = {
  username: string;
  password: string;
  setUsername: (value: string) => void;
  setPassword: (value: string) => void;
  busy: string;
  error: string;
  health: boolean | null;
  onSubmit: (event: FormEvent) => void;
};

export function SignIn({username, password, setUsername, setPassword, busy, error, health, onSubmit}: SignInProps) {
  return <main className="login-shell">
    <header className="login-header">
      <Brand/><span className="login-product">운영 거버넌스 콘솔</span><Connection health={health}/>
    </header>
    <section className="login-body" aria-labelledby="sign-in-title">
      <div className="login-form">
        <ObservationDiagram/>
        <form onSubmit={onSubmit} aria-busy={!!busy}>
          <h1 id="sign-in-title">워크스페이스 로그인</h1>
          <p className="muted">이 워크스페이스에 등록된 계정으로 로그인하세요.</p>
          <label htmlFor="username">사용자 이름</label>
          <input id="username" autoComplete="username" autoCapitalize="none" spellCheck={false}
            required value={username} onChange={event=>setUsername(event.target.value)}/>
          <label htmlFor="password">비밀번호</label>
          <input id="password" type="password" autoComplete="current-password"
            required value={password} onChange={event=>setPassword(event.target.value)}/>
          {error && <div role="alert" className="message error"><ReviewIcon name="alert"/>{error}</div>}
          <button className="primary" disabled={!!busy}>
            {busy ? `${busy} 중…` : '로그인'}<ReviewIcon name="arrow"/>
          </button>
        </form>
      </div>
      <p className="login-note"><ReviewIcon name="shield" size={15}/>로컬 검증 환경 · 합성 자료 · 모의 실행</p>
    </section>
  </main>;
}

export function Empty({title, children}: {title: string; children: ReactNode}) {
  return <div className="empty">
    <ReviewIcon name="history" size={22}/>
    <div><h3>{title}</h3><p>{children}</p></div>
  </div>;
}

type ExamplesProps = {
  busy: boolean;
  onCurrent: () => void;
  onHistorical: () => void;
};

export function InvestigationStart({busy, onCurrent, onHistorical}: ExamplesProps) {
  return <section className="panel investigation-start">
    <div className="analysis-preview">
      <svg width="120" height="62" viewBox="0 0 120 62" fill="none" aria-hidden="true">
        <path d="M0 16.5h120M0 45.5h120" stroke="#d4d4d8" strokeDasharray="2 3"/>
        <g fill="white" stroke="#a1a1aa">
          <rect x="42.5" y="6.5" width="33" height="44" rx="4" transform="rotate(-12 60 31)"/>
          <rect x="45.5" y="8.5" width="33" height="44" rx="4" transform="rotate(9 60 31)"/>
        </g>
        <g stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
          <rect x="41" y="10" width="34" height="44" rx="4" fill="white"/>
          <path d="M49 20h18m-18 6h14m-14 6h8m20 13 8 8"/>
          <circle cx="70" cy="38" r="10" fill="white"/>
        </g>
      </svg>
      <h3>어떤 규정이 적용되는지 확인하세요</h3>
      <p>자산 ID와 시점을 지정한 뒤 ‘근거 분석’을 누르세요.</p>
    </div>
    <div className="example-row">
      <h3>합성 예시로 조사 조건 채우기</h3>
      <button type="button" disabled={busy} onClick={onCurrent}>
        <code>A-103</code>현재 근거<ReviewIcon name="arrow"/>
      </button>
      <button type="button" disabled={busy} onClick={onHistorical}>
        <code>A-104</code>과거 시점 재현<ReviewIcon name="arrow"/>
      </button>
    </div>
  </section>;
}

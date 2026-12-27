import {useEffect, useId, useRef, useState, type KeyboardEvent} from 'react';
import {formatTime, label} from './helpers';
import {ReviewIcon} from './review-icons';
import {findPdfReceipt, type ReviewAudit, type ReviewDocument} from './review-receipt';

export type {ReviewAudit, ReviewDocument} from './review-receipt';

type InspectorTab = 'source' | 'history';

type InspectorProps = {
  documents: ReviewDocument[];
  audits: ReviewAudit[];
  receiptId?: string | null;
  receiptVerified?: boolean | null;
  showReceipt: boolean;
  citationId: string | null;
  citationNavigation: number;
  onCopy: (text: string) => void;
};

const auditLabels: Record<string, string> = {
  APPROVED: '승인',
  REJECTED: '반려',
  PDF_CREATED: '승인 PDF 발급',
  SUCCEEDED: '영수증 발급 완료',
  RECEIPT_UNAVAILABLE: '영수증 확인 필요',
};

function InspectorTime({value}: {value: string}) {
  return Number.isFinite(Date.parse(value))
    ? <time className="review-mono" dateTime={value} title={value}>{formatTime(value)} KST</time>
    : <span>미확인</span>;
}

function CopyButton({value, title, onCopy}: {value: string; title: string; onCopy: (text: string) => void}) {
  return <button type="button" className="review-copy" onClick={() => onCopy(value)} aria-label={title} title={title}>
    <ReviewIcon name="copy" size={15}/>
  </button>;
}

function SourceExcerpt({document}: {document: ReviewDocument}) {
  const quote = document.quote ?? document.text;
  const offset = quote ? document.text.indexOf(quote) : -1;
  return <blockquote className="review-source-excerpt">
    {offset < 0 ? document.text : <>{document.text.slice(0, offset)}<mark>{quote}</mark>{document.text.slice(offset + quote.length)}</>}
  </blockquote>;
}

function SourceLocation({document}: {document: ReviewDocument}) {
  const locator = document.locator.startsWith(`${document.source_id}#`) ?
    document.locator.slice(document.source_id.length + 1) : document.locator;
  return <span title={document.locator}><span className="review-mono">v{document.source_version}</span> · {locator}</span>;
}

export function ReviewInspector({documents, audits, receiptId, receiptVerified, showReceipt, citationId, citationNavigation, onCopy}: InspectorProps) {
  const id = useId();
  const [selection, setSelection] = useState<{tab: InspectorTab; navigation: number}>({tab: 'source', navigation: citationNavigation});
  const sourceCards = useRef(new Map<string, HTMLElement>());
  const handledNavigation = useRef(0);
  const tab = selection.navigation === citationNavigation ? selection.tab : 'source';
  const pdfReceipt = showReceipt ? findPdfReceipt(audits, receiptId ?? undefined) : null;

  useEffect(() => {
    if (!citationId || tab !== 'source' || handledNavigation.current === citationNavigation) return;
    const target = sourceCards.current.get(citationId);
    if (!target) return;
    handledNavigation.current = citationNavigation;
    target.scrollIntoView({block: 'nearest'});
    target.focus({preventScroll: true});
  }, [citationId, citationNavigation, documents, tab]);

  function handleTabKey(event: KeyboardEvent<HTMLButtonElement>) {
    let next: InspectorTab;
    switch (event.key) {
      case 'ArrowLeft':
      case 'ArrowRight':
        next = tab === 'source' ? 'history' : 'source';
        break;
      case 'Home': next = 'source'; break;
      case 'End': next = 'history'; break;
      default: return;
    }
    event.preventDefault();
    setSelection({tab: next, navigation: citationNavigation});
    event.currentTarget.parentElement?.querySelector<HTMLButtonElement>(`[data-inspector-tab="${next}"]`)?.focus();
  }

  return <aside className="review-inspector" aria-label="상세 검증">
    <div className="review-inspector-tabs" role="tablist" aria-label="검증 자료">
      {(['source', 'history'] as const).map(item => <button
        key={item}
        id={`${id}-${item}`}
        type="button"
        role="tab"
        data-inspector-tab={item}
        aria-controls={`${id}-${item}-panel`}
        aria-selected={tab === item}
        tabIndex={tab === item ? 0 : -1}
        onKeyDown={handleTabKey}
        onClick={() => setSelection({tab: item, navigation: citationNavigation})}
      >
        <ReviewIcon name={item === 'source' ? 'file' : 'history'} size={15}/>
        {item === 'source' ? '원문' : '이력'}
      </button>)}
    </div>
    <div className="review-inspector-content">
      <div id={`${id}-source-panel`} role="tabpanel" aria-labelledby={`${id}-source`} hidden={tab !== 'source'}>
        {documents.length ? documents.map(document => <section
          key={document.evidence_id}
          className="review-card review-source-card"
          aria-label={`${document.source_id} 원문 발췌`}
          data-active={document.evidence_id === citationId}
          tabIndex={-1}
          ref={node => {
            if (node) sourceCards.current.set(document.evidence_id, node);
            else sourceCards.current.delete(document.evidence_id);
          }}
        >
          <header className="review-source-heading">
            <h2><ReviewIcon name="file" size={16}/>원문 발췌</h2>
            <CopyButton value={document.text} title={`${document.source_id} 원문 복사`} onCopy={onCopy}/>
          </header>
          <div className="review-source-meta">
            <strong>{document.source_id}</strong>
            <SourceLocation document={document}/>
          </div>
          <SourceExcerpt document={document}/>
        </section>) : <section className="review-card review-source-card">
          <header className="review-source-heading"><h2><ReviewIcon name="file" size={16}/>원문 발췌</h2></header>
          <p className="review-empty">열람할 수 있는 인용 원문이 없습니다.</p>
        </section>}
      </div>
      <div id={`${id}-history-panel`} role="tabpanel" aria-labelledby={`${id}-history`} hidden={tab !== 'history'}>
        <section className="review-card">
          <header className="review-source-heading"><h2><ReviewIcon name="history" size={16}/>검토 이력</h2></header>
          {audits.length ? <ol className="review-history audit-list">
            {audits.map((audit, index) => <li key={`${audit.kind}-${audit.logged_at}-${index}`} className="review-history-event">
              <strong>{auditLabels[audit.kind] ?? label(audit.kind)}</strong>
              <small>{typeof audit.actor === 'string' ? audit.actor : JSON.stringify(audit.actor)} · <InspectorTime value={audit.logged_at}/></small>
              {audit.kind === 'HANDOVER' && audit.details && <>
                <small>{audit.details.from_approver ?? '미지정'} → {audit.details.to_approver ?? '미지정'}</small>
                {audit.details.reason && <p>{audit.details.reason}</p>}
              </>}
              {audit.kind === 'APPROVED' && (audit.approved_documents?.length ? <details>
                <summary>승인 당시 문서 열기</summary>
                {audit.approved_documents.map(document => <div key={document.evidence_id}>
                  <p className="review-source-meta">
                    <strong>{document.source_id}</strong>
                    <SourceLocation document={document}/>
                    <code className="review-mono">{document.evidence_id}</code>
                  </p>
                  <SourceExcerpt document={document}/>
                  <small className="review-source-meta">문서 SHA-256 <code className="review-mono">{document.checksum}</code></small>
                </div>)}
              </details> : <small>열람할 수 있는 승인 당시 문서가 없습니다.</small>)}
            </li>)}
          </ol> : <p className="review-empty">기록된 검토 이력이 없습니다.</p>}
        </section>
      </div>
      {tab === 'source' && <section className="review-audit-timeline" aria-label="감사 로그">
        <header className="review-source-heading"><h2><ReviewIcon name="history"/>감사 로그</h2>
          {audits.length > 0 && <button type="button" className="review-link" onClick={event => {
            event.currentTarget.closest('.review-inspector')?.querySelector<HTMLButtonElement>('[data-inspector-tab="history"]')?.focus();
            setSelection({tab:'history', navigation:citationNavigation});
          }}>전체 이력 <ReviewIcon name="arrow"/></button>}</header>
        {audits.length > 0 ? <ol className="review-history">
          {audits.slice(-4).reverse().map((audit, index) => <li className="review-history-event" key={`${audit.logged_at}-${index}`}>
            <strong>{auditLabels[audit.kind] ?? label(audit.kind)}</strong>
            <small>{typeof audit.actor === 'string' && <>{audit.actor} · </>}<InspectorTime value={audit.logged_at}/></small>
          </li>)}
        </ol> : <p>표시할 감사 기록이 없습니다.</p>}
      </section>}
      <section className="review-card review-receipt-card" aria-label="영수증">
        <header className="review-source-heading"><h2><ReviewIcon name="receipt" size={16}/>영수증</h2></header>
        {showReceipt && receiptId ? <>
          <div className="review-receipt-value">
            <div>
              <span>{pdfReceipt ? 'SHA-256' : '영수증 ID'}</span>
              <code className="review-mono">{pdfReceipt?.sha256 ?? receiptId}</code>
            </div>
            <CopyButton value={pdfReceipt?.sha256 ?? receiptId} title={pdfReceipt ? 'SHA-256 해시 복사' : '영수증 ID 복사'} onCopy={onCopy}/>
          </div>
          {pdfReceipt && <>
            <dl className="review-receipt-meta">
              <dt>생성 일시</dt><dd><InspectorTime value={pdfReceipt.createdAt}/></dd>
              <dt>생성자</dt><dd>{pdfReceipt.createdBy ?? '미확인'}</dd>
            </dl>
            <span className="review-integrity" data-tone={receiptVerified === true ? 'pass' : receiptVerified === false ? 'fail' : 'warn'}>
              <ReviewIcon name={receiptVerified === true ? 'check' : 'alert'} size={14}/>
              {receiptVerified === true ? '무결성 일치' : receiptVerified === false ? '무결성 불일치' : '무결성 확인 필요'}
            </span>
          </>}
        </> : <p className="review-empty">조회할 수 있는 영수증이 없습니다.</p>}
      </section>
    </div>
  </aside>;
}

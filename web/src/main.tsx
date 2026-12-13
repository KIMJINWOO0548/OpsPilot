import {StrictMode,useEffect,useRef,useState,type FormEvent} from 'react';
import {createRoot} from 'react-dom/client';
import {readGuidance,label,actionLabel,kstInput,toIso,formatTime,permissions,reasonLabel,freshForProposal,reviewComparisonInput,currentAnalysisInput,sameDraftRequest,type DraftAttempt,type Input} from './helpers';
import './styles.css';
import './review-workspace.css';
import {ReviewWorkspace,queueMatches,type Citation,type Proposal,type ProposalRow,type ReviewQueue} from './review-workspace';
import {type ReviewAudit,type ReviewDocument} from './review-inspector';
import {changedLines,type DiffLine} from './review-diff';
import {findPdfReceipt} from './review-receipt';
import {ReviewIcon} from './review-icons';
import {Brand, Connection, Empty, InvestigationStart, SignIn} from './console-entry';
import {capabilities, type Capabilities} from './copilot-api';
import {CopilotWorkspace} from './copilot-workspace';
type Session={user_id:string;role:string;tenant:string;team:string;csrf_token:string};
type Evidence=Citation&{authority:string;text:string;value:string;valid_from:string;valid_to?:string;recorded_at:string;supersedes?:string[];score?:number;temporal_status:string};
type Analysis={state:string;recommended_action?:string;reason:string;citations:Citation[];effective_at:string;known_as_of:string};
type Comparison={before:Analysis;after:Analysis;changed:boolean;changes:{state_changed:boolean;action_changed:boolean;added_citations:Citation[];removed_citations:Citation[]}};
const hasAsset=(p:ProposalRow)=>typeof p.asset_id==='string'&&p.asset_id.length>0;
const privateRow=(row:ProposalRow):ProposalRow=>({proposal_id:row.proposal_id,state:row.state});
class ApiError extends Error {
 constructor(readonly status:number,message:string){super(message);}
}
const pages=[
 {id:'investigation',title:'근거 조사',icon:'file'},
 {id:'timeline',title:'근거 타임라인',icon:'history'},
 {id:'approval',title:'승인함',icon:'inbox'},
 {id:'copilot',title:'코파일럿',icon:'layers'},
] as const;
type Page=typeof pages[number]['id'];
const hasCopilotLocation=()=>/^#copilot(?:\/|$)/.test(location.hash);
const hasReviewDueFilter=(queue:ReviewQueue)=>queue==='overdue'||queue==='unscheduled';
function Badge({state}:{state:string}){return <span className={`badge ${['SUPPORTED','APPROVED','SUCCEEDED','current','VALID'].includes(state)?'good':['CONFLICT','CONFLICTING','REJECTED','FAILED'].includes(state)?'bad':'warn'}`}><i/>{label(state)}</span>}
function Details({data,title='원본 상세'}:{data:unknown;title?:string}){return <details className="raw"><summary>{title}</summary><pre>{JSON.stringify(data,null,2)}</pre></details>}
function Citations({items}:{items:Citation[]}) {
 if(!items.length)return <p className="inset muted">표시할 인용 근거가 없습니다.</p>;
 return <div className="table-wrap"><table>
  <thead><tr><th>근거 / 출처</th><th>버전</th><th>문서 위치</th><th>무결성</th></tr></thead>
  <tbody>{items.map(c=><tr key={c.evidence_id}>
   <td><strong>{c.evidence_id}</strong><small>{c.source_id}</small></td>
   <td data-label="버전"><span className="version">v{c.source_version}</span></td>
   <td data-label="문서 위치">{c.locator}</td>
   <td data-label="무결성"><code title={c.checksum}>{c.checksum?.slice(0,12)}…</code></td>
  </tr>)}</tbody>
 </table></div>;
}
function App(){
 const [session,setSession]=useState<Session|null>(null),[checking,setChecking]=useState(true),[busy,setBusy]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const [page,setPage]=useState<Page>(()=>hasCopilotLocation()?'copilot':'investigation'),[username,setUsername]=useState(''),[password,setPassword]=useState('');
 const [copilot,setCopilot]=useState<{session:Session;permissions:Capabilities|null}|null>(null);
 const copilotPermissions=session&&copilot?.session===session?copilot.permissions:null;
 const [asset,setAsset]=useState('A-103'),[query,setQuery]=useState(''),[effective,setEffective]=useState(()=>kstInput()),[known,setKnown]=useState(()=>kstInput()),[assets,setAssets]=useState<string[]>([]);
 const [analysis,setAnalysis]=useState<Analysis|null>(null),[analyzedInput,setAnalyzedInput]=useState<Input|null>(null),[evidence,setEvidence]=useState<Evidence[]>([]),[searched,setSearched]=useState(false);
 const [laterKnown,setLaterKnown]=useState(()=>kstInput()),[comparison,setComparison]=useState<Comparison|null>(null);
 const [inlineComparison,setInlineComparison]=useState<{changed:boolean;reason:string;observedAt:string;lines:DiffLine[]|null}|null>(null);
 const [comparisonRequestId,setComparisonRequestId]=useState<string|null>(null);
 const [proposals,setProposals]=useState<ProposalRow[]>([]),[selected,setSelected]=useState<Proposal|null>(null),[audit,setAudit]=useState<ReviewAudit[]>([]),[health,setHealth]=useState<boolean|null>(null);
 const [documents,setDocuments]=useState<ReviewDocument[]>([]),[receiptVerified,setReceiptVerified]=useState<boolean|null>(null);
 const [draftAttempt,setDraftAttempt]=useState<DraftAttempt|null>(null),[handoverReason,setHandoverReason]=useState('');
 const [reviewDue,setReviewDue]=useState(''),[reviewQueue,setReviewQueue]=useState<ReviewQueue>('all'),[queueAsOf,setQueueAsOf]=useState<string|null>(null);
 const [detailLoading,setDetailLoading]=useState(false);
 const queueFilter=useRef<ReviewQueue>('all');
 const proposalHeading=useRef<HTMLHeadingElement>(null);
 const reviewHeading=useRef<HTMLHeadingElement>(null);
 const returningToReview=useRef(false);
 const approvalFeedback=useRef<HTMLDivElement>(null);
 const historyHeading=useRef<HTMLHeadingElement>(null);
 const showHistory=useRef(false);
 const sessionGeneration=useRef(0), detailGeneration=useRef(0), listGeneration=useRef(0);
 const restrictedAt=useRef(new Map<string,number>()), disclosureSequence=useRef(0), selectedId=useRef<string|null>(null);
 function clearData(){restrictedAt.current.clear();selectedId.current=null;queueFilter.current='all';++sessionGeneration.current;++detailGeneration.current;++listGeneration.current;setAssets([]);setAnalysis(null);setAnalyzedInput(null);setSelected(null);setInlineComparison(null);setDetailLoading(false);setAudit([]);setDocuments([]);setReceiptVerified(null);setProposals([]);setEvidence([]);setSearched(false);setComparison(null);setComparisonRequestId(null);setDraftAttempt(null);setHandoverReason('');setReviewDue('');setReviewQueue('all');setQueueAsOf(null);}
 async function api<T>(path:string,body?:unknown,headers:Record<string,string>={}):Promise<T>{
  const generation=sessionGeneration.current;
  const r=await fetch(path,{credentials:'same-origin',method:body===undefined?'GET':'POST',headers:{...(body===undefined?{}:{'Content-Type':'application/json'}),...(session?.csrf_token?{'X-CSRF-Token':session.csrf_token}:{}),...headers},body:body===undefined?undefined:JSON.stringify(body)}).catch(()=>{
   throw new Error('API에 연결하지 못했습니다. 연결 상태를 확인하고 다시 조회하세요.');
  });
  const data=await r.json().catch(()=>{
   if(r.ok)throw new Error('서버 응답을 읽을 수 없습니다. 다시 조회하세요.');
   return {detail:'서버 응답을 읽을 수 없습니다.'};
  });
  if(generation!==sessionGeneration.current)throw new Error('세션이 변경되었습니다.');
  if(!r.ok){
   if(r.status===401){
    setSession(null);clearData();
    throw new ApiError(401,path==='/api/v1/auth/login'
     ?'로그인할 수 없습니다. 사용자 이름과 비밀번호를 확인하거나 잠시 후 다시 시도하세요.'
     :'세션이 만료되었습니다. 다시 로그인하세요.');
   }
   throw new ApiError(r.status,r.status===403?'이 작업을 수행할 권한이 없습니다.':typeof data?.detail==='string'?data.detail:`요청 실패 (${r.status}). 입력과 서버 상태를 확인하세요.`);
  }
  return data as T;
 }
 async function run(name:string,task:()=>Promise<unknown>){if(busy)return;setBusy(name);setError('');setNotice('');try{await task();}catch(e){setError(e instanceof Error?e.message:'연결에 실패했습니다. 서버 상태를 확인하세요.');}finally{setBusy('');}}
 useEffect(()=>{fetch('/api/v1/auth/me',{credentials:'same-origin'}).then(async r=>{if(r.ok)setSession(await r.json());else if(r.status!==401)setError('로그인 상태를 확인할 수 없습니다.');}).catch(()=>setError('API에 연결할 수 없습니다. 서버를 확인하세요.')).finally(()=>setChecking(false));fetch('/health').then(r=>r.json()).then(h=>setHealth(h.ok===true)).catch(()=>setHealth(false));},[]);
 useEffect(()=>{
  if(!session)return;
  const request=new AbortController();
  void capabilities(request.signal).then(permissions=>{
   if(!request.signal.aborted)setCopilot({session,permissions:permissions.phase>0?permissions:null});
  }).catch(()=>{if(!request.signal.aborted)setCopilot({session,permissions:null});});
  return ()=>request.abort();
 },[session]);
 useEffect(()=>{
  if(page==='copilot'&&session&&copilot?.session===session){
   if(!copilotPermissions){setPage(session.role==='approver'?'approval':'investigation');return;}
   if(!hasCopilotLocation())history.replaceState(null,'','#copilot');
  }else if(page!=='copilot'&&hasCopilotLocation())history.replaceState(null,'',`${location.pathname}${location.search}`);
 },[copilot,copilotPermissions,page,session]);
 useEffect(()=>{
  if(session)void run('목록 조회',async()=>{
   if(session.role==='approver'&&!hasCopilotLocation())setPage('approval');
   const [rows]=await Promise.all([
    loadProposals(),
    api<{assets:string[]}>('/api/v1/demo/scenarios').then(data=>setAssets(data.assets)),
    session.role==='engineer'?loadDraftAttempt():null,
   ]);
   if(session.role==='approver'&&!selectedId.current){
    const first=rows?.find(row=>queueMatches(row,'pending'))??rows?.[0];
    if(first)await openProposal(first.proposal_id);
   }
  });
 },[session]);
 useEffect(()=>{
  if(page==='approval'&&returningToReview.current){
   returningToReview.current=false;
   reviewHeading.current?.focus();
  }
  if(page==='timeline'&&showHistory.current){
   showHistory.current=false;
   historyHeading.current?.focus({preventScroll:true});
   historyHeading.current?.scrollIntoView({block:'start'});
  }
 },[page]);
 useEffect(()=>{
  const name=page==='timeline'&&comparisonRequestId?'초안 근거 비교':pages.find(item=>item.id===page)!.title;
  document.title='OpsPilot-X · '+(checking?'로컬 연결 준비':session?name:'로그인');
 },[checking,session,page,comparisonRequestId]);
 const input=():Input=>({asset_id:asset.trim(),claim_key:'inspection_priority',effective_at:toIso(effective),known_as_of:toIso(known)});
 function invalidate(){setAnalysis(null);setAnalyzedInput(null);setSearched(false);setEvidence([]);setComparison(null);setComparisonRequestId(null);setNotice('');}
 async function searchEvidence(req:Input){const params=new URLSearchParams({q:query,asset_id:req.asset_id,effective_at:req.effective_at,known_as_of:req.known_as_of});setEvidence((await api<{items:Evidence[]}>(`/api/v1/evidence?${params}`)).items);setSearched(true);}
 async function analyze(e:FormEvent){e.preventDefault();void run('근거 분석',async()=>{const req=input();setAnalysis(null);setAnalyzedInput(null);const result=await api<Analysis>('/api/v1/analysis',req);setAnalysis(result);setAnalyzedInput(req);await searchEvidence(req);setNotice('지정한 두 시점과 접근 권한을 기준으로 판정했습니다.');});}
 async function compareTimes(e:FormEvent){
  e.preventDefault();
  void run('시점 비교',async()=>{
   setComparison(null);
   const req=input(),afterKnown=toIso(laterKnown);
   if(!req.asset_id)throw new Error('조사 조건에서 자산 ID를 입력하세요.');
   if(Date.parse(req.known_as_of)>Date.parse(afterKnown))throw new Error('비교 관측 시점은 기준 관측 시점과 같거나 이후여야 합니다.');
   const result=await api<Comparison>('/api/v1/analysis/compare',{asset_id:req.asset_id,claim_key:req.claim_key,effective_at:req.effective_at,before_known_as_of:req.known_as_of,after_known_as_of:afterKnown});
   setComparison(result);
   setNotice('같은 업무 유효 시점에서 두 관측 시점의 판정을 비교했습니다. 비교는 읽기 전용입니다.');
  });
 }
 async function compareDraft(){
  if(!selected)return;
  const req=reviewComparisonInput(selected);
  if(!req)return;
  invalidate();setComparisonRequestId(selected.proposal_id);setAsset(req.asset_id);setQuery('');setEffective(kstInput(new Date(req.effective_at)));setKnown(kstInput(new Date(req.before_known_as_of)));setLaterKnown(kstInput(new Date(req.after_known_as_of)));setPage('timeline');
  const result=await api<Comparison>('/api/v1/analysis/compare',req);
  setComparison(result);setNotice('저장된 초안의 정확한 시점과 현재 관측을 비교했습니다. 승인 상태는 바뀌지 않았습니다.');
 }
 async function verifiedSource(citation:Citation,observedAt:string):Promise<ReviewDocument>{
  const query=new URLSearchParams({evidence_id:citation.evidence_id,known_as_of:observedAt});
  const source=await api<ReviewDocument>(`/api/v1/evidence/source?${query}`);
  if(source?.evidence_id!==citation.evidence_id||source.checksum!==citation.checksum||
     source.source_id!==citation.source_id||String(source.source_version)!==String(citation.source_version)||
     source.locator!==citation.locator||typeof source.text!=='string'){
   throw new Error('인용과 일치하는 원문을 확인할 수 없습니다.');
  }
  return source;
 }
 async function compareInPlace(){
  if(!selected)return;
  const req=reviewComparisonInput(selected);
  if(!req)return;
  const generation=detailGeneration.current,id=selected.proposal_id;
  setInlineComparison(null);
  try{
   const data=await api<Comparison>('/api/v1/analysis/compare',req);
   if(generation!==detailGeneration.current||selectedId.current!==id)return;
   if(!Array.isArray(data?.before?.citations)||!Array.isArray(data?.after?.citations))throw new Error('비교 응답을 확인할 수 없습니다. 다시 조회하세요.');
   const readSide=(citations:Citation[],at:string)=>Promise.all(citations.map(citation=>verifiedSource(citation,at)));
   const lines=await Promise.all([
    readSide(data.changes.removed_citations,req.before_known_as_of),
    readSide(data.changes.added_citations,req.after_known_as_of),
   ]).then(([before,after])=>changedLines(before,after)).catch(()=>null);
   if(generation!==detailGeneration.current||selectedId.current!==id)return;
   setInlineComparison({changed:data.changed,reason:data.after.reason,observedAt:req.after_known_as_of,lines});
  }catch(error){
   if(generation===detailGeneration.current){await refreshProposals(id).catch(()=>{});}
   throw error;
  }
 }
 function returnToReview(){
  if(!comparisonRequestId)return;
  returningToReview.current=true;
  setPage('approval');
  void run('요청 상태 조회',()=>refreshProposals(comparisonRequestId));
 }
 async function analyzeCurrent(){
  const req=currentAnalysisInput(asset);
  invalidate();setEffective(kstInput(new Date(req.effective_at)));setKnown(kstInput(new Date(req.known_as_of)));setQuery('');setPage('investigation');
  const result=await api<Analysis>('/api/v1/analysis',req);
  setAnalysis(result);setAnalyzedInput(req);setNotice('현재 시점으로 새로 분석했습니다. 초안 생성과 독립 승인은 별도 단계입니다.');
 }
 async function loadProposals(){
  const generation=++listGeneration.current, started=disclosureSequence.current, queue=queueFilter.current;
  const dueFilter=hasReviewDueFilter(queue);
  if(dueFilter){setQueueAsOf(null);setProposals([]);}
  let data:{items:ProposalRow[];as_of?:string};
  const query=new URLSearchParams({include_review_locks:'true'});
  if(dueFilter)query.set('review_queue',queue);
  try{data=await api<typeof data>(`/api/v1/proposals?${query}`);}
  catch(error){
   if(generation!==listGeneration.current)return;
   if(error instanceof ApiError && [403,404].includes(error.status)){
    selectedId.current=null;++detailGeneration.current;setSelected(null);setInlineComparison(null);setDetailLoading(false);
    setAudit([]);setDocuments([]);setReceiptVerified(null);setProposals([]);proposalHeading.current?.focus();
   }
   throw error;
  }
  if(generation!==listGeneration.current)return;
  if(!Array.isArray(data?.items))throw new Error('작업 요청 목록 응답을 확인할 수 없습니다. 다시 조회하세요.');
  if(dueFilter){
   const asOf=data.as_of;
   if(typeof asOf!=='string'||!Number.isFinite(Date.parse(asOf))||data.items.some(row=>
    !hasAsset(row)||row.state!=='PENDING_APPROVAL'||(queue==='unscheduled'?row.review_due_at!==null:
     typeof row.review_due_at!=='string'||!Number.isFinite(Date.parse(row.review_due_at))||row.review_due_at>=asOf))){
    throw new Error('검토 기한 목록 응답을 확인할 수 없습니다. 다시 조회하세요.');
   }
   const visible=data.items.filter(row=>(restrictedAt.current.get(row.proposal_id)??0)<=started);
   for(const row of visible)restrictedAt.current.delete(row.proposal_id);
   setProposals(visible);setQueueAsOf(asOf);
   return visible;
  }
  for(const row of data.items){
   if(!hasAsset(row)){
    restrictedAt.current.set(row.proposal_id,++disclosureSequence.current);
    if(selectedId.current===row.proposal_id){
     setSelected(prev=>prev&&hasAsset(prev)?null:prev);setAudit([]);setDocuments([]);setReceiptVerified(null);setInlineComparison(null);
    }
   }
  }
  const visible=data.items.map(row=>restrictedAt.current.has(row.proposal_id)?privateRow(row):row);
  setProposals(visible);
  return visible;
 }
 async function openProposal(id:string){
  const generation=++detailGeneration.current, started=disclosureSequence.current, dueFilter=hasReviewDueFilter(queueFilter.current);
  selectedId.current=id;
  setSelected(null);setInlineComparison(null);setDetailLoading(true);setAudit([]);setDocuments([]);setReceiptVerified(null);setHandoverReason('');
  const path=`/api/v1/proposals/${encodeURIComponent(id)}`;
  try {
   const detail=api<Proposal>(path).then(p=>{
    if(p?.proposal_id!==id)throw new Error('작업 요청 또는 감사 기록 응답을 확인할 수 없습니다. 다시 조회하세요.');
    if(generation===detailGeneration.current&&!hasAsset(p)){
     restrictedAt.current.set(id,++disclosureSequence.current);
     setProposals(rows=>dueFilter?rows.filter(row=>row.proposal_id!==id):rows.map(row=>row.proposal_id===id?privateRow(p):row));
     setAudit([]);
    }
    return p;
   });
   const [p,history]=await Promise.all([detail,api<{items:ReviewAudit[]}>(`${path}/audit`)]);
   if(generation!==detailGeneration.current)return;
   if(!Array.isArray(history?.items))throw new Error('작업 요청 또는 감사 기록 응답을 확인할 수 없습니다. 다시 조회하세요.');
   if(dueFilter&&!hasAsset(p)){selectedId.current=null;proposalHeading.current?.focus();return;}
   if(dueFilter&&p.state!=='PENDING_APPROVAL'){selectedId.current=null;setProposals(rows=>rows.filter(row=>row.proposal_id!==id));proposalHeading.current?.focus();return;}
   if(hasAsset(p)){
    if((restrictedAt.current.get(id)??0)>started)return;
    restrictedAt.current.delete(id);
    setProposals(rows=>rows.map(row=>row.proposal_id===id?{
     proposal_id:id,state:p.state,action:p.action,owner_user:p.owner_user,asset_id:p.asset_id,
     decided_by:p.decided_by,created_at:p.created_at,fingerprint:p.fingerprint,review_due_at:row.review_due_at,
     evidence_reviewable:p.evidence_reviewable,review_lock_reason:p.review_lock_reason,
    }:row));
   }
   setSelected(p);setAudit(hasAsset(p)?history.items:[]);
   if(hasAsset(p)){
    const observedAt=(p.review_context??p.comparison_context)?.known_as_of;
    const archived=history.items.flatMap(item=>item.approved_documents??[]);
    const sourceReads=(p.citations??[]).map(citation=>{
     const saved=archived.find(source=>source.evidence_id===citation.evidence_id&&source.checksum===citation.checksum);
     return saved ? Promise.resolve(saved) : observedAt ? verifiedSource(citation,observedAt).catch(()=>null) : Promise.resolve(null);
    });
    const receipt=findPdfReceipt(history.items,p.receipt_id);
    const pdfCheck=p.report_available&&receipt ? fetch(`${path}/report`,{credentials:'same-origin',cache:'no-store'}).then(async response=>{
     const matches=response.ok&&response.headers.get('ETag')===`"${receipt.sha256}"`;
     await response.body?.cancel().catch(()=>{});
     return response.ok ? matches : null;
    }).catch(()=>null) : null;
    const [sources,verified]=await Promise.all([Promise.all(sourceReads),pdfCheck]);
    if(generation!==detailGeneration.current||selectedId.current!==id||(restrictedAt.current.get(id)??0)>started)return;
    setDocuments(sources.filter(source=>source!==null));setReceiptVerified(verified);
   }
   return p;
  } catch(error) {
   if(generation!==detailGeneration.current)return;
   if(error instanceof ApiError && [401,403,404].includes(error.status)){
    selectedId.current=null;++detailGeneration.current;++listGeneration.current;setDetailLoading(false);setProposals([]);proposalHeading.current?.focus();
   }
   throw error;
  } finally {if(generation===detailGeneration.current)setDetailLoading(false);}
 }
 async function refreshProposals(id?:string){
  if(hasReviewDueFilter(queueFilter.current)){
   selectedId.current=null;++detailGeneration.current;setSelected(null);setInlineComparison(null);setDetailLoading(false);
   setAudit([]);setDocuments([]);setReceiptVerified(null);setHandoverReason('');
   const visible=await loadProposals();
   if(id&&visible?.some(row=>row.proposal_id===id))return openProposal(id);
   else if(id)proposalHeading.current?.focus();
   return;
  }
  const results=await Promise.allSettled([loadProposals(),...(id?[openProposal(id)]:[])]);
  const failed=results.find(result=>result.status==='rejected');
  if(failed?.status==='rejected')throw failed.reason;
  const detail=results[1];
  if(detail?.status==='fulfilled'&&id&&!restrictedAt.current.has(id))return detail.value as Proposal|undefined;
 }
 function chooseReviewQueue(queue:ReviewQueue){
  if(queueFilter.current===queue||busy)return;
  const previous=queueFilter.current;
  queueFilter.current=queue;setReviewQueue(queue);setQueueAsOf(null);
  selectedId.current=null;++detailGeneration.current;++listGeneration.current;
  setSelected(null);setInlineComparison(null);setDetailLoading(false);setAudit([]);setDocuments([]);setReceiptVerified(null);setHandoverReason('');
  if(hasReviewDueFilter(queue)||hasReviewDueFilter(previous)){
   setProposals([]);
   void run('승인함 조회',async()=>{await loadProposals();});
  }
 }
 async function mutateProposal(suffix:string,body:unknown,proposal=selected){
  if(!proposal)return;
  const id=proposal.proposal_id;
  let result:{state:string};
  try{result=await api(`/api/v1/proposals/${encodeURIComponent(id)}/${suffix}`,body);}
  catch(e){
   // A rejected or lost response may still have changed server state.
   // Refresh both views, retaining the original operation error if refresh also fails.
   await refreshProposals(id).catch(()=>{});
   approvalFeedback.current?.focus();
   throw e;
  }
  if(queueFilter.current!=='all'&&result?.state&&result.state!=='PENDING_APPROVAL'){
   queueFilter.current='all';setReviewQueue('all');setQueueAsOf(null);
  }
  setNotice(suffix==='handover'?'검토 담당을 인계했습니다.':suffix==='reconcile'?'저장된 영수증과 실행 상태를 확인했습니다.':`요청 상태가 갱신되었습니다. ${result?.state?label(result.state):''}`);
  try{return await refreshProposals(id);}
  catch(e){
   if(e instanceof ApiError&&e.status===401)throw e;
   throw new Error('처리는 완료됐지만 최신 상태를 불러오지 못했습니다. 상태를 다시 조회하세요.');
  } finally {approvalFeedback.current?.focus();}
 }
 async function loadDraftAttempt(){
  const {attempt}=await api<{attempt:DraftAttempt|null}>('/api/v1/draft-intent');
  setDraftAttempt(attempt);
 }
 async function submitDraft(request?:Input){
  if(session?.role!=='engineer')return;
  let attempt=draftAttempt;
  if(request){
   if(!freshForProposal(request.effective_at,request.known_as_of))throw new Error('현재 시점으로 다시 분석하세요.');
   const due=reviewDue?toIso(reviewDue):undefined;
   try{
    ({attempt}=await api<{attempt:DraftAttempt}>('/api/v1/draft-intent',{request,review_due_at:due}));
    if(!attempt?.key||!attempt.request)throw new Error('서버에서 저장된 초안 요청을 확인할 수 없습니다.');
   }catch(e){
    await loadDraftAttempt().catch(()=>{});
    throw e;
   }
   setDraftAttempt(attempt);
   if(!sameDraftRequest(attempt.request,request,attempt.review_due_at,due))throw new Error('먼저 저장된 초안 요청을 다시 확인하세요.');
  }
  if(!attempt)throw new Error('다시 시도할 저장된 초안 요청이 없습니다.');
  const clearAttempt=async()=>{
   const result=await api<{ok:boolean}>('/api/v1/draft-intent/clear',{key:attempt.key});
   if(result?.ok!==true)throw new Error('저장된 초안 요청을 정리하지 못했습니다. 다시 시도하세요.');
   setDraftAttempt(null);
  };
  let result;
  try{
   result=await api<{proposal_id:string}>('/api/v1/proposals',{request:attempt.request,review_due_at:attempt.review_due_at},{'Idempotency-Key':attempt.key});
  }catch(e){
   if(e instanceof ApiError&&e.status===422)await clearAttempt();
   throw e;
  }
  if(typeof result?.proposal_id!=='string'||!result.proposal_id)throw new Error('서버 응답에서 초안 ID를 확인할 수 없습니다. 저장된 요청을 다시 시도하세요.');
  await clearAttempt();
  setReviewDue('');
  invalidate();
  queueFilter.current='all';setReviewQueue('all');
  setPage('approval');
  setNotice('초안을 확인했습니다. 다른 승인자 계정의 검토가 필요합니다.');
  await refreshProposals(result.proposal_id);
 }
 async function decideProposal(decision:'approve'|'reject'|'cancel'){
  if(selected?.fingerprint)return mutateProposal('decision',{decision,expected_hash:selected.fingerprint,expected_version:selected.review_version});
 }
 async function issueReport(){
  if(!selected||!session)return;
  const intendedVersion=selected.review_version+(selected.state==='APPROVED'?0:1);
  const approved=selected.state==='APPROVED'?selected:await decideProposal('approve');
  if(!approved?.fingerprint||approved.fingerprint!==selected.fingerprint||approved.review_version!==intendedVersion||
     readGuidance(approved.guidance,approved.review_version)?.reason!=='NONE'||
     !permissions(session.role,approved.state,approved.owner_user,session.user_id,approved.decided_by,
      approved.evidence_reviewable===true,{approver:approved.assigned_approver,approvalValid:approved.approval_valid}).execute){
   throw new Error('승인 상태를 확인한 뒤 영수증 발급을 다시 시도하세요.');
  }
  await mutateProposal('execute',{output:'pdf',expected_hash:approved.fingerprint,expected_version:approved.review_version},approved);
 }
 async function exportReport(){
  if(!selected?.report_available)return;
  const generation=sessionGeneration.current;
  const id=selected.proposal_id;
  const receipt=findPdfReceipt(audit,selected.receipt_id);
  const response=await fetch(`/api/v1/proposals/${encodeURIComponent(id)}/report`,{credentials:'same-origin',cache:'no-store'});
  if(response.status===401){setSession(null);clearData();throw new Error('세션이 만료되었습니다. 다시 로그인하세요.');}
  if(!response.ok)throw new Error('PDF를 내보낼 수 없습니다. 영수증과 현재 권한을 다시 확인하세요.');
  if(receipt&&response.headers.get('ETag')!==`"${receipt.sha256}"`){
   setReceiptVerified(false);
   throw new Error('PDF 해시가 발급 기록과 일치하지 않습니다.');
  }
  if(!response.headers.get('Content-Type')?.startsWith('application/pdf'))throw new Error('PDF 응답 형식을 확인할 수 없습니다.');
  const documentBlob=await response.blob();
  if(generation!==sessionGeneration.current||selectedId.current!==id)return;
  const url=URL.createObjectURL(documentBlob);
  const link=document.createElement('a');
  link.href=url;link.download=`opspilot-${id}.pdf`;
  document.body.append(link);link.click();link.remove();
  window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  if(receipt)setReceiptVerified(true);
  setNotice('승인 PDF를 내보냈습니다.');
 }
 async function signOut(){
  await api('/api/v1/auth/logout',{});
  setSession(null);clearData();setPage('investigation');
 }
 function handover(e:FormEvent){
  e.preventDefault();
  const reason=handoverReason.trim();
  if(selected?.handover_allowed&&selected.fingerprint&&reason){
   void run('검토 담당 인계',()=>mutateProposal('handover',{reason,expected_hash:selected.fingerprint,expected_version:selected.review_version}));
  }
 }
 const current=pages.find(p=>p.id===page)!;
 const freshProposal=!!analyzedInput&&freshForProposal(analyzedInput.effective_at,analyzedInput.known_as_of);
 if(checking)return <div className="boot" role="status">OpsPilot-X · 세션 확인 중…</div>;
 if(!session)return <SignIn username={username} password={password} busy={busy} error={error}
  health={health} setUsername={setUsername} setPassword={setPassword}
  onSubmit={event=>{event.preventDefault();void run('로그인',async()=>{
   const user=await api<Session>('/api/v1/auth/login',{username,password});
   clearData();setSession(user);setPassword('');
  });}}/>;
 const allowed=permissions(session.role,selected?.state??'',selected?.owner_user,session.user_id,selected?.decided_by,selected?.evidence_reviewable===true,{approver:selected?.assigned_approver,approvalValid:selected?.approval_valid});
 const guidance=selected?readGuidance(selected.guidance,selected.review_version):null;
 const hasAction=(action:string)=>guidance?.actions.includes(action)===true;
 allowed.execute=allowed.execute&&guidance?.reason==='NONE';
 allowed.decide=allowed.decide&&guidance?.reason==='NONE';
 allowed.reconcile=hasAction('CHECK_RECEIPT');
 const canCancel=guidance?.reason==='NONE'&&session.role==='approver'&&selected?.state==='APPROVED'&&selected.decided_by===session.user_id&&!selected.receipt_id;
 if(page==='copilot'&&copilotPermissions)return <CopilotWorkspace account={session} capability={copilotPermissions}
  onNavigate={setPage} onSignOut={()=>void run('로그아웃',signOut)}
  onSessionExpired={()=>{setSession(null);clearData();setPage('investigation');}}/>;
 if(page==='approval')return <ReviewWorkspace account={session} rows={proposals} queue={reviewQueue} queueAsOf={queueAsOf}
  selected={selected} selectedId={selectedId.current} documents={selected&&hasAsset(selected)?documents:[]} audits={selected&&hasAsset(selected)?audit:[]}
  guidance={guidance} busy={busy} error={error} notice={notice} detailLoading={detailLoading} handoverReason={handoverReason}
  receiptVerified={receiptVerified} canDecide={allowed.decide} canExecute={allowed.execute} canCancel={canCancel}
  canReconcile={allowed.reconcile} canHandover={selected?.handover_allowed===true&&hasAction('TAKE_HANDOVER')&&!!selected.fingerprint}
  comparison={selected&&hasAsset(selected)?inlineComparison:null} listHeading={proposalHeading} heading={reviewHeading} feedback={approvalFeedback}
  onQueue={chooseReviewQueue} onSelect={id=>{setError('');setNotice('');void openProposal(id).catch(e=>setError(e instanceof Error?e.message:'요청을 불러오지 못했습니다.'));}}
  onRefresh={()=>void run('상태 조회',()=>refreshProposals(selectedId.current??undefined))}
  onNavigate={setPage} onCopilot={copilotPermissions?()=>setPage('copilot'):undefined} onSwitchAccount={()=>void run('계정 전환',signOut)} onDismissError={()=>setError('')}
  onCopy={text=>void run('복사',async()=>{await navigator.clipboard.writeText(text);setNotice('클립보드에 복사했습니다.');})}
  onExport={()=>void run('PDF 내보내기',exportReport)}
  onCompare={()=>void run('현재 관측 비교',compareInPlace)} onTimelineCompare={()=>void run('초안 시점 비교',compareDraft)}
  onReinvestigate={()=>{setAsset(selected?.asset_id??'');setQuery('');setEffective(kstInput());setKnown(kstInput());invalidate();setPage('investigation');}}
  onDecision={decision=>void run(decision==='approve'?'승인':decision==='reject'?'반려':'승인 취소',()=>decideProposal(decision))}
  onIssue={()=>void run('영수증 발급',issueReport)}
  onExecute={simulateLoss=>void run(simulateLoss?'응답 유실 주입':'mock 실행',()=>mutateProposal('execute',{simulate_response_loss:simulateLoss}))}
  onReconcile={()=>void run('영수증 복구',()=>mutateProposal('reconcile',{}))}
  onHandover={handover} onHandoverReason={setHandoverReason}/>;
 return <div className="app-shell">
  <a className="skip" href="#workspace">본문으로 이동</a>
  <aside className="sidebar">
   <button className="brand-button" onClick={()=>setPage('investigation')} aria-label="OpsPilot-X 근거 조사"><Brand/></button>
   <nav aria-label="주 메뉴">
    {pages.filter(item=>item.id!=='copilot'||copilotPermissions).map(item=><button key={item.id}
     className="nav-item" onClick={()=>setPage(item.id)} aria-current={page===item.id?'page':undefined}>
     <ReviewIcon name={item.icon} size={17}/>{item.title}
    </button>)}
   </nav>
   <div className="profile">
    <span className="avatar" aria-hidden="true">{session.user_id.slice(0,2).toUpperCase()}</span>
    <div><strong>{session.user_id}</strong><small>{session.role}</small></div>
    <button className="logout" aria-label="로그아웃" title="로그아웃" disabled={!!busy} onClick={()=>void run('로그아웃',signOut)}><ReviewIcon name="logout"/></button>
   </div>
  </aside>
  <div className="main-shell">
   <header className="topbar">
    <div className="workspace-path"><ReviewIcon name="panel"/><span>{session.tenant}</span><span aria-hidden="true">/</span><strong>{session.team}</strong></div>
    <Connection health={health}/>
   </header>
   <main id="workspace" tabIndex={-1}>
    <div className="page-heading">
     <div><h1>{current.title}</h1><p>{page==='investigation'?'자산에 적용되는 규정과 권장 조치를 확인하세요.':'같은 규정이 언제 유효했고 언제 관측됐는지 비교하세요.'}</p></div>
     <span className="date-label"><ReviewIcon name="clock" size={15}/>KST · UTC+09:00</span>
    </div>
    <div aria-live="polite" role="status">
     {busy&&<div className="message loading">{busy} 중…</div>}
     {notice&&!busy&&<div className="message success"><ReviewIcon name="check"/>{notice}</div>}
    </div>
    {error&&<div className="message error" role="alert">
     <ReviewIcon name="alert"/>{error}<button aria-label="오류 닫기" onClick={()=>setError('')}><ReviewIcon name="x"/></button>
    </div>}
    {session.role==='engineer'&&draftAttempt&&<div className="info-strip">
     <ReviewIcon name="alert"/>
     <div><strong>처리 결과를 확인할 초안 요청</strong>
      <p>{draftAttempt.request.asset_id} · 유효 {formatTime(draftAttempt.request.effective_at)} · 관측 {formatTime(draftAttempt.request.known_as_of)} KST{draftAttempt.review_due_at?` · 검토 기한 ${formatTime(draftAttempt.review_due_at)} KST`:''}</p>
      <button className="text-button" disabled={!!busy} onClick={()=>void run('초안 요청 재시도',()=>submitDraft())}>저장된 초안 요청 재시도 <ReviewIcon name="arrow"/></button>
     </div>
    </div>}
    <form className="panel query-panel" onSubmit={page==='investigation'?analyze:event=>{event.preventDefault();void run('근거 검색',()=>searchEvidence(input()));}}>
     <div className="panel-heading"><h2>조사 조건</h2>
      <span className="query-access"><ReviewIcon name="lock" size={14}/>접근 가능한 근거만 조회합니다</span>
     </div>
     <div className="query-grid">
      <div>
       <label htmlFor="asset">자산 ID</label>
       <input id="asset" list="assets" maxLength={80} required value={asset} disabled={!!busy} onChange={e=>{setAsset(e.target.value);invalidate();}}/>
       <datalist id="assets">{assets.map(a=><option key={a} value={a}/>)}</datalist>
      </div>
      <div>
       <label htmlFor="query">문서 검색어 <span>선택</span></label>
       <input id="query" maxLength={1000} placeholder="sensor, SOP-A103" value={query} disabled={!!busy}
        aria-describedby="query-help" onChange={e=>{setQuery(e.target.value);invalidate();}}/>
      </div>
      <div>
       <label htmlFor="effective">유효 시점 <span>규정 적용 기준</span></label>
       <input id="effective" type="datetime-local" required value={effective} disabled={!!busy} onChange={e=>{setEffective(e.target.value);invalidate();}}/>
      </div>
      <div>
       <label htmlFor="known">관측 시점 <span>자료 기록 기준</span></label>
       <input id="known" type="datetime-local" required value={known} disabled={!!busy} onChange={e=>{setKnown(e.target.value);invalidate();}}/>
      </div>
     </div>
     <div className="query-footer">
      <span id="query-help" className="muted">검색어는 근거 이력만 좁혀 보여 줍니다. 판정은 바뀌지 않습니다.</span>
      <div className="button-row">
       <button type="button" className="secondary" disabled={!!busy} onClick={()=>{const now=kstInput();setEffective(now);setKnown(now);invalidate();}}>
        <ReviewIcon name="refresh" size={15}/>현재 시점
       </button>
       <button className="primary" disabled={!!busy}>{page==='investigation'?'근거 분석':'근거 조회'}<ReviewIcon name="arrow"/></button>
      </div>
     </div>
    </form>
    {page==='investigation'&&<>
     <div className="section-heading"><h2>판정 결과</h2><span className="muted">규칙 기반 근거 검증</span></div>
     {analysis?<><section className="panel decision-panel">
      <div className="decision-top">
       <div>
        <Badge state={analysis.state}/>
        <h2>{actionLabel(analysis.recommended_action)}</h2><p>{reasonLabel(analysis.reason)}</p>
       </div>
       <div className="decision-action">
        {session.role==='engineer'&&<label>검토 요청 기한 (KST, 선택)<input type="datetime-local" value={reviewDue} onChange={e=>setReviewDue(e.target.value)} disabled={!!busy||!!draftAttempt}/></label>}
        <button className="primary" aria-label="작업 초안 생성 →" disabled={!!busy||!!draftAttempt||analysis.state!=='SUPPORTED'||session.role!=='engineer'||!analyzedInput||!freshProposal}
         onClick={()=>{if(analyzedInput)void run('초안 생성',()=>submitDraft(analyzedInput));}}>작업 초안 생성<ReviewIcon name="arrow"/></button>
        <small>{!freshProposal?'과거·미래 시점 분석은 읽기 전용입니다. 현재 시점으로 다시 분석하세요.':session.role!=='engineer'?'초안 생성은 engineer 권한이 필요합니다':analysis.state==='SUPPORTED'?'승인 전에는 실행되지 않습니다':'근거가 일치해야 초안을 만들 수 있습니다.'}</small>
       </div>
      </div>
      <div className="decision-meta">
       <span>자산 <strong>{analyzedInput?.asset_id}</strong></span>
       <span>유효 <strong>{formatTime(analysis.effective_at)}</strong></span>
       <span>관측 <strong>{formatTime(analysis.known_as_of)}</strong></span>
       <span>인용 <strong>{analysis.citations.length}건</strong></span>
      </div>
     </section>
     <section className="panel">
      <div className="panel-heading"><h2>판정에 사용한 근거 <span className="count">{analysis.citations.length}</span></h2>
       <button className="text-button" onClick={()=>{showHistory.current=true;setPage('timeline');}}>타임라인에서 보기 <ReviewIcon name="arrow"/></button>
      </div>
      <Citations items={analysis.citations}/><Details data={analysis} title="판정 원본 상세"/>
     </section></>:<InvestigationStart busy={!!busy}
      onCurrent={()=>{const now=kstInput();setAsset('A-103');setEffective(now);setKnown(now);invalidate();}}
      onHistorical={()=>{setAsset('A-104');setEffective('2026-09-20T10:00');setKnown('2026-09-20T10:00');invalidate();}}/>}
     <div className="info-strip"><ReviewIcon name="shield" size={17}/>
      <div><strong>근거가 일치해도 실행에는 별도 승인이 필요합니다.</strong><p>시간·권한·충돌 여부는 서버 정책으로 판정합니다.</p></div>
     </div>
    </>}
    {page==='timeline'&&<>
     <section className="panel comparison-panel" aria-labelledby="comparison-heading">
      <div className="panel-heading">
       <div>
        <h2 id="comparison-heading">관측 시점 비교</h2>
        <p className="comparison-intro">유효 시점을 고정하고 나중에 기록된 근거가 판정을 바꿨는지 확인하세요.</p>
       </div>
       <span className="readonly-label">읽기 전용</span>
      </div>
      {comparisonRequestId&&<div className="comparison-review-context">
       <button className="secondary" disabled={!!busy} onClick={returnToReview}><ReviewIcon name="arrow"/>요청 검토로 돌아가기</button>
       <span>요청 <code>{comparisonRequestId.slice(0,14)}</code></span>
      </div>}
      <form className="comparison-form" onSubmit={compareTimes}>
       <dl className="comparison-conditions">
        <div><dt>비교할 자산</dt><dd>{asset.trim()||'자산 ID를 입력하세요'}</dd></div>
        <div><dt>고정할 업무 유효 시점</dt><dd>{effective?`${effective.replace('T',' ')} KST`:'유효 시점을 입력하세요'}</dd></div>
        <div><dt>기준 관측 시점</dt><dd>{known?`${known.replace('T',' ')} KST`:'관측 시점을 입력하세요'}</dd></div>
       </dl>
       <div className="comparison-controls">
        <div>
         <label htmlFor="later-known">비교 관측 시점 (KST)</label>
         <input id="later-known" type="datetime-local" required value={laterKnown} disabled={!!busy} aria-describedby="comparison-time-hint"
          onChange={e=>{setLaterKnown(e.target.value);setComparison(null);setNotice('');}}/>
         <small id="comparison-time-hint">기준 관측 시점과 같거나 그보다 늦은 시각을 선택하세요.</small>
        </div>
        <div className="button-row">
         <button type="button" className="secondary" disabled={!!busy}
          onClick={()=>{setAsset('A-104');setEffective('2026-09-20T10:00');setKnown('2026-09-20T10:00');setLaterKnown('2026-10-06T10:00');invalidate();}}>
          A-104 사후 정정 예시
         </button>
         <button className="primary" disabled={!!busy}>두 시점 비교 <ReviewIcon name="arrow"/></button>
        </div>
       </div>
       <p className="comparison-note">현재 접근 권한으로 비교합니다. 당시의 사용자 권한 이력은 재현하지 않습니다. 문서 검색어는 판정 비교에 사용되지 않습니다.</p>
      </form>
      {comparison?<div className="comparison-results">
       <div className={`comparison-summary ${comparison.changed?'changed':''}`} role="status">
        <strong>{comparison.changed?'두 관측 시점의 판정 또는 인용 근거가 달라졌습니다.':'두 관측 시점의 판정과 인용 근거가 같습니다.'}</strong>
        <p>{comparison.changes.state_changed?'판정 상태 변경':'판정 상태 유지'} · {comparison.changes.action_changed?'권장 조치 변경':'권장 조치 유지'}</p>
       </div>
       <div className="comparison-grid">
        {[{title:'기준 관측 시점',data:comparison.before},{title:'비교 관측 시점',data:comparison.after}].map(side=>
         <section className="comparison-card" key={side.title} aria-label={side.title+' 판정'}>
          <div className="comparison-card-heading">
           <h3>{side.title}</h3><p>{formatTime(side.data.known_as_of)} KST</p>
           <Badge state={side.data.state}/><h4>{actionLabel(side.data.recommended_action)}</h4>
           <p className="comparison-reason">{reasonLabel(side.data.reason)}</p>
          </div>
          <details><summary>{side.title} 인용 근거 {side.data.citations.length}건</summary><Citations items={side.data.citations}/></details>
         </section>
        )}
       </div>
       <details className="comparison-delta">
        <summary>인용 근거 변화 <span>새로 인용 {comparison.changes.added_citations.length}건 · 기준 시점에만 인용 {comparison.changes.removed_citations.length}건</span></summary>
        <p>각 시점의 판정에 사용한 근거를 비교합니다. 문서 삭제나 접근 권한 변경 이력을 뜻하지 않습니다.</p>
        <div className="comparison-grid">
         <section aria-label="비교 시점에 새로 인용한 근거">
          <h4>비교 시점에 새로 인용 <span className="count">{comparison.changes.added_citations.length}</span></h4>
          {comparison.changes.added_citations.length?<Citations items={comparison.changes.added_citations}/>:<p className="inset muted">새로 인용한 근거가 없습니다.</p>}
         </section>
         <section aria-label="기준 시점에만 인용한 근거">
          <h4>기준 시점에만 인용 <span className="count">{comparison.changes.removed_citations.length}</span></h4>
          {comparison.changes.removed_citations.length?<Citations items={comparison.changes.removed_citations}/>:<p className="inset muted">기준 시점에만 인용한 근거가 없습니다.</p>}
         </section>
        </div>
       </details>
       <div className="comparison-next-step">
        <div>
         <strong>현재 작업 판단으로 이어가기</strong>
         <p>과거 비교는 읽기 전용입니다. 같은 자산을 현재 유효·관측 시점으로 새로 분석한 뒤 초안을 검토하세요.</p>
        </div>
        <button className="primary" disabled={!!busy} onClick={()=>void run('현재 근거 재분석',analyzeCurrent)}>현재 근거로 새로 분석 <ReviewIcon name="arrow"/></button>
       </div>
      </div>:<Empty title="관측 시점에 따른 판단의 변화를 비교하세요">기준 시점은 위 조사 조건에서, 비교 시점은 이 패널에서 정하세요. 비교해도 초안이나 작업은 생성되지 않습니다.</Empty>}
     </section>
     <section className="panel">
      <div className="panel-heading">
       <h2 ref={historyHeading} tabIndex={-1} className="history-heading">근거 이력 <span className="count">{evidence.length}</span></h2>
       <span className="muted">유효 구간 · 관측 기록</span>
      </div>
      {evidence.length?<><div className="timeline-legend">
       <span><i className="valid-line"/>업무상 유효 구간</span>
       <span><i className="observed-dot"/>시스템 관측 시점</span>
       <span>정정 이력은 대체한 근거 ID로 연결됩니다</span>
      </div>
      <div className="table-wrap"><table className="timeline-table">
       <thead><tr><th>문서 / 근거</th><th>유효 시간축 (KST)</th><th>관측 시간축 (KST)</th><th>버전 / 상태</th></tr></thead>
       <tbody>{evidence.map(e=><tr key={e.evidence_id}>
        <td>
         <strong>{e.source_id}</strong><small>{e.evidence_id}</small>
         <p className="evidence-text">{e.text}</p>
         <details><summary>출처·체크섬 상세</summary><dl>
          <dt>권위</dt><dd>{e.authority}</dd><dt>위치</dt><dd>{e.locator}</dd>
          <dt>체크섬</dt><dd className="hash">{e.checksum}</dd><dt>값</dt><dd>{e.value}</dd>
         </dl></details>
        </td>
        <td data-label="유효 시간축 (KST)"><div className="time-axis">
         <span>{formatTime(e.valid_from)}</span><div className="valid-line"/><span>{e.valid_to?formatTime(e.valid_to):'종료 없음'}</span>
        </div></td>
        <td data-label="관측 시간축 (KST)"><div className="observed"><i className="observed-dot"/>{formatTime(e.recorded_at)}</div></td>
        <td data-label="버전 / 상태">
         <span className="version">v{e.source_version}</span>
         <div className="status-cell"><Badge state={e.temporal_status}/></div>
         <small>{e.supersedes?.length?`대체한 근거 ${e.supersedes.join(", ")}`:'대체 대상 없음'}</small>
        </td>
       </tr>)}</tbody>
      </table></div></>:<Empty title={searched?'조건에 맞는 근거가 없습니다':'근거의 두 시간을 살펴보세요'}>
       {searched?'자산, 검색어, 시점 또는 접근 권한을 확인하세요.':'조회하면 유효 구간과 관측 시점, 버전 간 대체 관계를 확인할 수 있습니다.'}
      </Empty>}
     </section>
    </>}
    <footer className="workspace-footer">
     <span>OpsPilot-X · 근거 검증 워크스페이스</span>
     <span>로컬 검증 환경 · 합성 자료 · 모의 실행</span>
    </footer>
   </main>
  </div>
 </div>;
}
createRoot(document.getElementById('root')!).render(<StrictMode><App/></StrictMode>);



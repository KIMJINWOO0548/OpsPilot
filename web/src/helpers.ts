export const labels: Record<string,string> = {SUPPORTED:'근거 일치',CONFLICT:'근거 충돌',CONFLICTING:'근거 충돌',INSUFFICIENT:'근거 부족',ABSTAIN:'판정 보류',STALE:'유효 근거 없음',PENDING_APPROVAL:'승인 대기',APPROVED:'승인 완료',REJECTED:'거절',SUCCEEDED:'실행 완료',UNKNOWN_RECONCILE:'영수증 확인 필요',FAILED:'실행 실패',current:'현재 유효',superseded:'대체됨',future:'미래 기록',expired:'유효기간 종료'};
export const label=(s?:string)=>s?(labels[s]??s):'미확인';
Object.assign(labels,{VALID:'현재 유효',SUPERSEDED:'대체됨',NOT_YET_EFFECTIVE:'아직 유효하지 않음',EXPIRED:'유효기간 종료',CREATED:'초안 생성',APPROVE:'승인',REJECT:'거절',EXECUTE:'mock 실행',RECONCILE:'영수증 복구',RESPONSE_LOST:'응답 유실',RECONCILED:'영수증 복구 완료',EVIDENCE_CHANGED:'근거 변경으로 만료',HANDOVER:'검토 담당 인계',CANCEL:'승인 취소',CANCELLED:'승인 취소'});
export const reasonLabel=(s:string)=>({'Cyclic precedence among current approved instructions':'규정 대체 관계가 순환해 지침의 우선순위를 확정할 수 없습니다.','No currently valid authorized evidence':'선택한 시점에 유효하고 접근 가능한 근거가 없습니다.','No sufficient authorized evidence':'접근 가능한 근거가 충분하지 않아 판정을 보류합니다.','No valid authoritative instruction':'유효한 승인 지침을 확인할 수 없습니다.','Conflicting authorized instructions with no unambiguous precedence':'접근 가능한 지침이 충돌하며 우선순위를 확정할 수 없습니다.','One consistent authorized current instruction; approval still required':'유효한 승인 지침이 하나의 조치를 지지합니다. 실행하려면 독립된 승인이 필요합니다.'}[s]??s);
export const actionLabel=(s?:string)=>({sensor_diagnostic_first:'센서 진단 우선',inspection_first:'현장 점검 우선',manual_inspection:'수동 점검',stop_and_escalate:'중지 및 담당자 확인'}[s??'']??s??'조치 없음');
export function kstInput(d=new Date()){return new Date(d.getTime()+9*3600000).toISOString().slice(0,16);}
export function freshForProposal(effectiveAt:string,knownAsOf:string,now=Date.now()){
 return [effectiveAt,knownAsOf].every(value=>{const age=now-Date.parse(value);return Number.isFinite(age)&&age>=0&&age<=3600000;});
}
export function toIso(v:string){const d=new Date(v+':00+09:00');if(!v||Number.isNaN(d.getTime()))throw new Error('올바른 KST 시점을 입력하세요.');return d.toISOString();}
export function formatTime(v?:string|null){return v?new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(v)):'—';}
export function permissions(role:string,state:string,owner?:string,user?:string,decidedBy?:string|null,evidenceReviewable=false,assignment:{approver?:string|null;approvalValid?:boolean}={}){
 const independent=role==='approver'&&!!user&&!!owner&&owner!==user;
 return {
  decide:evidenceReviewable&&independent&&state==='PENDING_APPROVAL'&&(!assignment.approver||assignment.approver===user),
  execute:evidenceReviewable&&independent&&state==='APPROVED'&&decidedBy===user&&assignment.approvalValid!==false,
  reconcile:independent&&state==='UNKNOWN_RECONCILE'&&(assignment.approver??decidedBy)===user,
 };
}

export type Input={asset_id:string;claim_key:string;effective_at:string;known_as_of:string};
export type DraftAttempt={key:string;request:Input;review_due_at?:string};
export function sameDraftRequest(saved:Input,selected:Input,savedDue?:string,selectedDue?:string){
 // The API writes UTC offsets and microseconds, and the browser emits Z and milliseconds.
 const utc=(value:string)=>value.replace(/\+00:00$/,'Z').replace(/(\.\d*?[1-9])0+Z$|\.0+Z$/,'$1Z');
 return saved.asset_id===selected.asset_id&&saved.claim_key===selected.claim_key&&
  utc(saved.effective_at)===utc(selected.effective_at)&&utc(saved.known_as_of)===utc(selected.known_as_of)&&
  utc(savedDue??'')===utc(selectedDue??'');
}

export function currentAnalysisInput(asset:string,now=new Date()){
 const instant=now.toISOString();
 return {asset_id:asset.trim(),claim_key:'inspection_priority',effective_at:instant,known_as_of:instant};
}
type ReviewClocks={claim_key:string;effective_at:string;known_as_of:string};
export function reviewComparisonInput(proposal:{asset_id?:string;evidence_reviewable?:boolean;review_context?:ReviewClocks|null;comparison_context?:ReviewClocks|null},now=new Date()){
 const saved=proposal.evidence_reviewable===true?proposal.review_context:proposal.comparison_context;
 if(!proposal.asset_id||!saved)return null;
 return {asset_id:proposal.asset_id,claim_key:saved.claim_key,effective_at:saved.effective_at,before_known_as_of:saved.known_as_of,after_known_as_of:now.toISOString()};
}

const guidanceActions = {
 NONE: [], RECEIPT_AVAILABLE: ['VIEW_RECEIPT'], OUTCOME_UNKNOWN: ['CHECK_RECEIPT','TAKE_HANDOVER'],
 EVIDENCE_UNAVAILABLE: ['REINVESTIGATE'], REVIEW_REQUIRED: ['TAKE_HANDOVER'],
} as const;
export type ProposalGuidance={version:1;reason:keyof typeof guidanceActions;actions:string[];review_version:number};

export function readGuidance(value:unknown,reviewVersion:number):ProposalGuidance|null {
 if(!value || typeof value!=='object')return null;
 const data=value as Partial<ProposalGuidance>;
 if(data.version!==1 || !Number.isSafeInteger(reviewVersion) || reviewVersion<0 ||
    data.review_version!==reviewVersion || typeof data.reason!=='string' || !Object.hasOwn(guidanceActions,data.reason) ||
    !Array.isArray(data.actions))return null;
 const allowed:readonly string[]=guidanceActions[data.reason];
 if(!data.actions.every(action=>allowed.includes(action)) || new Set(data.actions).size!==data.actions.length)return null;
 if(data.reason==='RECEIPT_AVAILABLE' && data.actions.length!==1)return null;
 return {version:1,reason:data.reason,actions:data.actions,review_version:reviewVersion};
}

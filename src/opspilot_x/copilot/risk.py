"""Deterministic recommendations for the registered synthetic change policy."""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from ..eie import CYCLIC_PRECEDENCE
from ..schema import Analysis, Evidence
from .impact import is_no_change
from .policy_trace import citation_pin, cycle_members
from .types import POLICY_VERSION, DryRunResult, SourcePin

_BLOCKERS = {
    "SIMULATION_EXPIRED": "영향도 결과가 만료됐습니다. 현재 시점으로 다시 검토하세요.",
    "CURRENT_EVIDENCE_CHANGED": "요청 당시와 현재의 규정 근거가 달라졌습니다.",
    "TARGET_CHANGED": "대상의 값 또는 버전이 변경됐습니다.",
    "DEPENDENCIES_CHANGED": "검토 대상이나 의존 관계의 구성이 변경됐습니다.",
    "EXECUTION_HISTORY_CHANGED": "영향도 계산 이후 관측 가능한 실행 이력이 달라졌습니다.",
    "INCOMPLETE_IMPACT": "대상과 의존 관계를 모두 확인하지 못했습니다.",
    "POLICY_CHANGED": "현재 정책 버전으로 영향도를 다시 계산해야 합니다.",
}
_UNITS = {"settings": "설정", "rows": "행", "jobs": "작업", "permissions": "권한"}


@dataclass(frozen=True)
class ReviewPolicy:
    version: str = POLICY_VERSION
    high_impact_count: int = 4


class RiskEvidence(BaseModel):
    reasonCode: str
    description: str
    pin: SourcePin | None = None


class RiskAssessment(BaseModel):
    riskLevel: Literal["Low", "Medium", "High"]
    recommendation: Literal["APPROVE", "APPROVE_WITH_CONDITIONS", "HOLD"]
    reviewGate: Literal["READY", "CHECKLIST_REQUIRED", "HOLD"]
    keyEvidence: list[RiskEvidence]
    reasonCodes: list[str]
    requiredConditions: list[str]
    policyVersion: str


def assess_risk(
    impact: DryRunResult,
    current_eie: Analysis,
    policy: ReviewPolicy = ReviewPolicy(),
    *,
    critical_asset: bool = False,
    critical_dependency: bool = False,
    blockers: tuple[str, ...] = (),
    current_evidence: tuple[Evidence, ...] = (),
) -> RiskAssessment:
    reasons = {}
    if current_eie.state != "SUPPORTED":
        reasons[f"EIE_{current_eie.state}"] = {
            "CONFLICT": "규정의 대체 관계가 순환해 우선순위를 정할 수 없습니다."
            if current_eie.reason == CYCLIC_PRECEDENCE
            else "현재 유효한 규정의 지침이 서로 충돌합니다.",
            "STALE": "기존 규정의 유효 기간이 만료됐습니다.",
            "INSUFFICIENT": "승인에 필요한 유효 규정이 부족합니다.",
        }[current_eie.state]
    reasons.update((code, _BLOCKERS[code]) for code in blockers)
    if impact.coverage != "COMPLETE" or any(count.value is None for count in impact.counts):
        reasons["IMPACT_UNKNOWN"] = "대상이나 의존 관계의 전체 영향을 확인할 수 없습니다."
    if impact.policyVersion != policy.version:
        reasons["POLICY_CHANGED"] = _BLOCKERS["POLICY_CHANGED"]
    if impact.reversibility != "VERIFIED_MOCK":
        reasons["ROLLBACK_UNVERIFIED"] = "등록된 원복 경로와 기준 상태를 확인할 수 없습니다."
    if any(
        item.category == "PERMISSION"
        and item.before.get("allowed") is True
        and item.after.get("allowed") is False
        for item in impact.diff
    ):
        reasons["ROLLBACK_REQUIRES_REGRANT"] = (
            "이 변경을 원복하려면 회수한 권한을 재부여해야 합니다."
        )
    if any(
        item.state == "CONFLICT" and item.baselineState == "SUPPORTED"
        for item in impact.scenarioFindings
    ):
        reasons["SIMULATED_POLICY_CONFLICT"] = "가상 변경이 필수 모의 정책 조건과 충돌합니다."
    if is_no_change(impact):
        reasons["NO_CHANGE"] = "요청 값이 기존 값과 같습니다. 변경할 값을 다시 확인하세요."
    hard_hold = bool(reasons)

    counts = {count.unit: count.value or 0 for count in impact.counts}
    largest_unit, largest_count = max(
        sorted(counts.items()), key=lambda pair: pair[1], default=("", 0)
    )
    expands_permission = any(
        item.category == "PERMISSION"
        and item.before.get("allowed") is False
        and item.after.get("allowed") is True
        for item in impact.diff
    )
    if critical_asset:
        reasons["CRITICAL_ASSET"] = "중요 자산에 대한 변경입니다."
    if critical_dependency:
        reasons["CRITICAL_DEPENDENCY"] = "영향 경로에 중요 의존 대상이 포함됩니다."
    if expands_permission:
        reasons["PERMISSION_EXPANSION"] = "모의 역할에 새 읽기 권한을 부여하는 변경입니다."
    if largest_count >= policy.high_impact_count:
        reasons["HIGH_UNIT_IMPACT"] = (
            f"영향을 받는 {_UNITS[largest_unit]} {largest_count}건이 고위험 기준인 "
            f"{policy.high_impact_count}건 이상입니다."
        )
    high = (
        hard_hold
        or critical_asset
        or critical_dependency
        or expands_permission
        or largest_count >= policy.high_impact_count
    )
    if jobs := counts.get("jobs"):
        reasons["DEPENDENCY_IMPACT"] = f"변경의 영향을 받는 의존 작업이 {jobs}건입니다."
    elif largest_count > 1:
        reasons["DEPENDENCY_IMPACT"] = (
            f"영향 범위에 {_UNITS[largest_unit]} {largest_count}건이 포함됩니다."
        )
    history = impact.history
    if history.status == "NO_HISTORY":
        reasons["NO_HISTORY"] = (
            f"관측 기간 {history.periodDays}일 동안 같은 대상의 실행 이력이 없습니다."
        )
    if history.failed:
        reasons["FAILED_HISTORY"] = (
            f"관측 기간 {history.periodDays}일 동안 같은 대상의 실행 {history.matchedCount}건 중 "
            f"{history.failed}건이 실패했습니다."
        )
    if not reasons:
        reasons["BOUNDED_IMPACT"] = (
            "현재 근거와 모의 원복 경로를 확인했으며 영향 범위가 제한적입니다."
        )

    if hard_hold:
        level, recommendation, gate = "High", "HOLD", "HOLD"
    elif high:
        level, recommendation, gate = "High", "APPROVE_WITH_CONDITIONS", "CHECKLIST_REQUIRED"
    elif set(reasons).intersection({"DEPENDENCY_IMPACT", "NO_HISTORY", "FAILED_HISTORY"}):
        level, recommendation, gate = "Medium", "APPROVE_WITH_CONDITIONS", "READY"
    else:
        level, recommendation, gate = "Low", "APPROVE", "READY"
    conditions = (
        ["LOCAL_CANARY", "EXPOSURE_LIMIT", "VERIFIED_ROLLBACK"] if recommendation != "HOLD" else []
    )
    if not hard_hold and current_eie.citations and len(reasons) < 3:
        reasons["EIE_SUPPORTED"] = "현재 유효한 규정의 지침이 일치합니다."
    return RiskAssessment(
        riskLevel=level,
        recommendation=recommendation,
        reviewGate=gate,
        keyEvidence=_evidence(current_eie, reasons, current_evidence),
        reasonCodes=list(reasons),
        requiredConditions=conditions,
        policyVersion=policy.version,
    )


def _evidence(
    analysis: Analysis, reasons: dict[str, str], current_evidence: tuple[Evidence, ...]
) -> list[RiskEvidence]:
    result = []
    # Only EIE citations are eligible. Two copies of one instruction must not
    # crowd out the opposing instruction in the limited evidence panel.
    values = {item.evidence_id: item.value for item in current_evidence}
    cyclic = cycle_members(analysis, current_evidence)
    pinned = []
    seen = set()
    for citation in sorted(
        analysis.citations, key=lambda item: (item.evidence_id, item.source_version, item.checksum)
    ):
        if analysis.reason == CYCLIC_PRECEDENCE and citation.evidence_id not in cyclic:
            continue
        instruction = values.get(citation.evidence_id, citation.evidence_id)
        if not cyclic and instruction in seen:
            continue
        seen.add(instruction)
        pinned.append(citation_pin(citation))
        if len(pinned) == 2:
            break
    for code, text in reasons.items():
        if code == "EIE_CONFLICT" and pinned:
            result.append(RiskEvidence(reasonCode=code, description=text, pin=pinned[0]))
            if len(pinned) > 1:
                result.append(
                    RiskEvidence(
                        reasonCode=code,
                        description="이 규정도 대체 관계의 순환에 포함됩니다."
                        if cyclic
                        else "앞선 규정과 다른 지침을 제시합니다.",
                        pin=pinned[1],
                    )
                )
        elif code in {"EIE_SUPPORTED", "CURRENT_EVIDENCE_CHANGED"} and pinned:
            if analysis.state == "SUPPORTED":
                result.append(RiskEvidence(reasonCode=code, description=text, pin=pinned[0]))
        else:
            result.append(RiskEvidence(reasonCode=code, description=text))
    return result[:3]

"""Deterministic recommendations for the registered synthetic change policy."""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from ..schema import Analysis
from .impact import pin_id
from .types import POLICY_VERSION, DryRunResult, SourcePin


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
) -> RiskAssessment:
    reasons = {}
    if current_eie.state != "SUPPORTED":
        reasons[f"EIE_{current_eie.state}"] = "현재 승인에 필요한 규정 근거를 확인할 수 없습니다."
    if impact.coverage != "COMPLETE" or any(count.value is None for count in impact.counts):
        reasons["IMPACT_UNKNOWN"] = "대상이나 의존 관계의 전체 영향을 확인할 수 없습니다."
    if impact.policyVersion != policy.version:
        reasons["POLICY_CHANGED"] = "현재 정책 버전으로 영향도를 다시 계산해야 합니다."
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
    if expands_permission:
        reasons["PERMISSION_EXPANSION"] = "모의 역할에 새 읽기 권한을 부여하는 변경입니다."
    if largest_count >= policy.high_impact_count:
        reasons["HIGH_UNIT_IMPACT"] = f"영향 단위 {largest_unit}의 대상이 {largest_count}건입니다."
    high = (
        hard_hold
        or critical_asset
        or expands_permission
        or largest_count >= policy.high_impact_count
    )
    if counts.get("jobs", 0) or largest_count > 1:
        reasons["DEPENDENCY_IMPACT"] = "영향 범위에 추가 대상 또는 의존 작업이 포함됩니다."
    if impact.history.status == "NO_HISTORY":
        reasons["NO_HISTORY"] = "관측 기간에 같은 유형의 실행 이력이 없습니다."
    if impact.history.failed:
        reasons["FAILED_HISTORY"] = f"과거 실행 중 실패 {impact.history.failed}건이 관측됐습니다."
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
    return RiskAssessment(
        riskLevel=level,
        recommendation=recommendation,
        reviewGate=gate,
        keyEvidence=_evidence(current_eie, reasons),
        reasonCodes=list(reasons),
        requiredConditions=conditions,
        policyVersion=policy.version,
    )


def _evidence(analysis: Analysis, reasons: dict[str, str]) -> list[RiskEvidence]:
    ordered = list(reasons.items())
    result = []
    pins = {}
    for citation in analysis.citations:
        key = pin_id(citation.evidence_id, citation.source_version, citation.checksum)
        pins[key] = SourcePin(
            pinId=key,
            evidenceId=citation.evidence_id,
            sourceId=citation.source_id,
            sourceVersion=citation.source_version,
            locator=citation.locator,
            checksum=citation.checksum,
        )
    if pins:
        code, description = ordered.pop(0)
        pinned = sorted(
            pins.values(), key=lambda item: (item.evidenceId, item.sourceVersion, item.checksum)
        )
        result.append(RiskEvidence(reasonCode=code, description=description, pin=pinned[0]))
    result.extend(RiskEvidence(reasonCode=code, description=text) for code, text in ordered[:2])
    if pins:
        result.extend(
            RiskEvidence(
                reasonCode=code, description="해당 판단에 사용한 규정 근거입니다.", pin=item
            )
            for item in pinned[1 : 4 - len(result)]
        )
    return result[:3]

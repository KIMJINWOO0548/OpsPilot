from datetime import UTC, datetime, timedelta

import pytest

from opspilot_x.copilot.risk import assess_risk
from opspilot_x.copilot.types import Clocks, DryRunResult, HistorySummary, ImpactCount, ImpactDiff
from opspilot_x.schema import Analysis, Citation

NOW = datetime(2026, 12, 7, 3, tzinfo=UTC)


def analysis(state="SUPPORTED", citations=()):
    return Analysis(
        state=state,
        recommended_action="sensor_diagnostic_first" if state == "SUPPORTED" else None,
        reason="fixture SOP",
        citations=list(citations),
        effective_at=NOW,
        known_as_of=NOW,
    )


def impact(*, jobs=0, coverage="COMPLETE", no_history=False, permission=False):
    return DryRunResult(
        simulationId="sim",
        simulationDigest="digest",
        requestId="request",
        requestRevision=1,
        clocks=Clocks(effectiveAt=NOW, knownAsOf=NOW),
        inputSnapshot="snapshot",
        computedAt=NOW,
        validUntil=NOW + timedelta(minutes=15),
        counts=[
            ImpactCount(
                unit="settings", value=1, estimateKind="EXACT_IN_SNAPSHOT", methodId="fixture"
            ),
            ImpactCount(
                unit="jobs", value=jobs, estimateKind="EXACT_IN_SNAPSHOT", methodId="fixture"
            ),
        ],
        diff=[
            ImpactDiff(
                targetRef="reader",
                category="PERMISSION",
                before={"allowed": False},
                after={"allowed": True},
            )
        ]
        if permission
        else [],
        history=HistorySummary(
            matchedCount=0 if no_history else 1,
            successful=0 if no_history else 1,
            failed=0,
            recovered=0,
            status="NO_HISTORY" if no_history else "OBSERVED",
        ),
        scenarioFindings=[],
        coverage=coverage,
        reversibility="VERIFIED_MOCK",
        reasonCodes=[],
    )


@pytest.mark.parametrize(
    ("jobs", "level", "action"),
    [
        (0, "Low", "APPROVE"),
        (2, "Medium", "APPROVE_WITH_CONDITIONS"),
        (3, "Medium", "APPROVE_WITH_CONDITIONS"),
        (4, "High", "APPROVE_WITH_CONDITIONS"),
        (5, "High", "APPROVE_WITH_CONDITIONS"),
    ],
)
def test_policy_uses_per_unit_threshold(jobs, level, action):
    result = assess_risk(impact(jobs=jobs), analysis())
    assert (result.riskLevel, result.recommendation) == (level, action)


def test_policy_precedence_and_evidence_limit():
    pins = [
        Citation(
            evidence_id=str(i),
            source_id="fixture",
            source_version="v1",
            locator="L1",
            checksum=str(i) * 64,
        )
        for i in range(5)
    ]
    blocked = assess_risk(impact(jobs=4, coverage="PARTIAL"), analysis("CONFLICT", reversed(pins)))
    assert (blocked.riskLevel, blocked.recommendation, blocked.reviewGate) == (
        "High",
        "HOLD",
        "HOLD",
    )
    assert "EIE_CONFLICT" in blocked.reasonCodes
    assert len(blocked.keyEvidence) == 3
    assert blocked == assess_risk(impact(jobs=4, coverage="PARTIAL"), analysis("CONFLICT", pins))


def test_inventory_and_history_do_not_borrow_a_policy_citation():
    rule = Citation(
        evidence_id="rule",
        source_id="fixture",
        source_version="v1",
        locator="L1",
        checksum="a" * 64,
    )
    dry_run = impact(jobs=2)
    dry_run.history = HistorySummary(
        matchedCount=4, successful=3, failed=1, recovered=0, status="OBSERVED"
    )
    result = assess_risk(dry_run, analysis(citations=[rule]))
    assert len(result.keyEvidence) == 3
    jobs, failures, policy = result.keyEvidence
    assert jobs.reasonCode == "DEPENDENCY_IMPACT" and jobs.pin is None
    assert "2건" in jobs.description
    assert failures.reasonCode == "FAILED_HISTORY" and failures.pin is None
    assert "4건" in failures.description and "1건" in failures.description
    assert policy.reasonCode == "EIE_SUPPORTED" and policy.pin.evidenceId == "rule"


def test_no_history_requires_conditions_and_permission_expansion_requires_confirmation():
    limited = assess_risk(impact(no_history=True), analysis())
    assert limited.riskLevel == "Medium"
    assert "NO_HISTORY" in limited.reasonCodes
    permissions = assess_risk(impact(permission=True), analysis())
    assert (permissions.riskLevel, permissions.reviewGate) == ("High", "CHECKLIST_REQUIRED")


def test_permission_revoke_holds_when_automatic_regrant_is_forbidden():
    dry_run = impact(permission=True)
    change = dry_run.diff[0]
    dry_run.diff = [change.model_copy(update={"before": change.after, "after": change.before})]
    result = assess_risk(dry_run, analysis())
    assert result.recommendation == "HOLD"
    assert "ROLLBACK_REQUIRES_REGRANT" in result.reasonCodes

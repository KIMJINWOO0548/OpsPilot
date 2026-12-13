"""Explain a review using only its authorized, time-bounded EIE citations."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from ..eie import CYCLIC_PRECEDENCE
from ..precedence import resolve_precedence
from ..schema import Analysis, Citation, Evidence, Status
from .impact import pin_id
from .types import SourcePin


class PolicyPin(SourcePin):
    instruction: str
    recordedAt: datetime
    validFrom: datetime
    validTo: datetime | None
    cycleMember: bool


class PolicyPoint(BaseModel):
    effectiveAt: datetime
    knownAsOf: datetime
    state: Status
    action: str | None
    reasonCode: Literal[
        "CONSISTENT", "CONTRADICTORY_ACTIONS", "PRECEDENCE_CYCLE", "STALE", "INSUFFICIENT"
    ]
    pins: list[PolicyPin]


class PolicyTrace(BaseModel):
    requested: PolicyPoint
    reobserved: PolicyPoint
    current: PolicyPoint


def citation_pin(citation: Citation) -> SourcePin:
    return SourcePin(
        pinId=pin_id(citation.evidence_id, citation.source_version, citation.checksum),
        evidenceId=citation.evidence_id,
        sourceId=citation.source_id,
        sourceVersion=citation.source_version,
        locator=citation.locator,
        checksum=citation.checksum,
    )


def cycle_members(analysis: Analysis, evidence: tuple[Evidence, ...]) -> set[str]:
    if analysis.reason != CYCLIC_PRECEDENCE:
        return set()
    # A cyclic decision retains every current SOP, including independent ones.
    cited = {item.evidence_id for item in analysis.citations}
    return resolve_precedence([item for item in evidence if item.evidence_id in cited]).cyclic


def policy_point(analysis: Analysis, evidence: tuple[Evidence, ...]) -> PolicyPoint:
    sources = {item.evidence_id: item for item in evidence}
    cyclic = cycle_members(analysis, evidence)
    pins = []
    for citation in analysis.citations:
        source = sources[citation.evidence_id]
        pins.append(
            PolicyPin(
                **citation_pin(citation).model_dump(),
                instruction=source.value,
                recordedAt=source.recorded_at,
                validFrom=source.valid_from,
                validTo=source.valid_to,
                cycleMember=source.evidence_id in cyclic,
            )
        )
    return PolicyPoint(
        effectiveAt=analysis.effective_at,
        knownAsOf=analysis.known_as_of,
        state=analysis.state,
        action=analysis.recommended_action,
        reasonCode={
            "SUPPORTED": "CONSISTENT",
            "CONFLICT": "PRECEDENCE_CYCLE" if cyclic else "CONTRADICTORY_ACTIONS",
            "STALE": "STALE",
            "INSUFFICIENT": "INSUFFICIENT",
        }[analysis.state],
        pins=pins,
    )

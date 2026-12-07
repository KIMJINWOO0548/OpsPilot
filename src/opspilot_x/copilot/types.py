"""Typed inputs and results for the local v2 API."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..schema import Status

Operation = Literal["set_alert_interval", "set_fixture_service_tier", "set_fixture_role_read"]
Kind = Literal["CONFIG", "SQL", "PERMISSION"]
Unit = Literal["settings", "jobs", "rows", "permissions"]
POLICY_VERSION = "ops-v2-local-1"
CLAIM_KEY = "inspection_priority"
ROLES = ("engineer", "approver")


class CopilotError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)


def utc_text(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamps must include an offset or Z")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def canonical(value) -> str:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ConfigParams(Input):
    minutes: int = Field(ge=5, le=60, strict=True)


class SqlParams(Input):
    tier: Literal["standard", "enhanced"]


class PermissionParams(Input):
    roleRef: Literal["fixture-reader"]
    allowed: bool = Field(strict=True)


class ChangeSpec(Input):
    targetRef: str = Field(min_length=1, max_length=80)
    assetId: str = Field(min_length=1, max_length=80)
    claimKeys: list[Literal["inspection_priority"]] = Field(min_length=1, max_length=1)
    reason: str = Field(min_length=1, max_length=1000)


class ConfigSpec(ChangeSpec):
    kind: Literal["CONFIG"]
    operationId: Literal["set_alert_interval"]
    params: ConfigParams


class SqlSpec(ChangeSpec):
    kind: Literal["SQL"]
    operationId: Literal["set_fixture_service_tier"]
    params: SqlParams


class PermissionSpec(ChangeSpec):
    kind: Literal["PERMISSION"]
    operationId: Literal["set_fixture_role_read"]
    params: PermissionParams


RegisteredSpec = Annotated[ConfigSpec | SqlSpec | PermissionSpec, Field(discriminator="kind")]


class Clocks(Input):
    effectiveAt: datetime
    knownAsOf: datetime

    @field_validator("effectiveAt", "knownAsOf", mode="before")
    @classmethod
    def reject_numeric_clock(cls, value):
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value)
            except ValueError:
                pass
        raise ValueError("Timestamps must be offset-aware ISO dates")

    @field_validator("effectiveAt", "knownAsOf")
    @classmethod
    def normalize_clock(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamps must include an offset or Z")
        try:
            normalized = value.astimezone(timezone.utc)
        except OverflowError as exc:
            raise ValueError("Timestamp outside the local fixture range") from exc
        if not 2000 <= normalized.year < 2100:
            raise ValueError("Timestamp outside the local fixture range")
        return normalized


class ConfigCreate(ConfigSpec, Clocks):
    pass


class SqlCreate(SqlSpec, Clocks):
    pass


class PermissionCreate(PermissionSpec, Clocks):
    pass


CreateChange = Annotated[ConfigCreate | SqlCreate | PermissionCreate, Field(discriminator="kind")]


class DryRunCommand(Input):
    requestRevision: int = Field(ge=1, strict=True)


class ImpactLimits(BaseModel, frozen=True):
    maxNodes: int = Field(default=128, ge=1)
    maxEdges: int = Field(default=256, ge=1)
    maxDepth: int = Field(default=4, ge=0)
    maxScenarios: int = Field(default=8, ge=1)
    maxSeconds: float = Field(default=0.5, gt=0)


class ImpactCount(BaseModel):
    unit: Unit
    value: int | None
    estimateKind: Literal["EXACT_IN_SNAPSHOT", "ESTIMATE", "UNKNOWN"]
    methodId: str
    visibleScope: Literal["AUTHORIZED_SNAPSHOT"] = "AUTHORIZED_SNAPSHOT"


class ImpactDiff(BaseModel):
    targetRef: str
    category: Kind
    before: dict[str, str | int | bool]
    after: dict[str, str | int | bool]


class HistorySummary(BaseModel):
    matchedCount: int
    successful: int
    failed: int
    recovered: int
    periodDays: int = 30
    status: Literal["OBSERVED", "NO_HISTORY"]


class SourcePin(BaseModel):
    pinId: str
    evidenceId: str
    sourceId: str
    sourceVersion: str
    locator: str
    checksum: str


class ScenarioFinding(BaseModel):
    scenarioId: str
    claimKey: str
    assumption: str
    effectiveAt: datetime
    state: Status
    baselineState: Status
    reason: str
    pins: list[SourcePin]
    classification: Literal["SIMULATED"] = "SIMULATED"


class DryRunResult(BaseModel):
    simulationId: str
    simulationDigest: str
    requestId: str
    requestRevision: int
    clocks: Clocks
    inputSnapshot: str
    computedAt: datetime
    validUntil: datetime
    counts: list[ImpactCount]
    diff: list[ImpactDiff]
    history: HistorySummary
    scenarioFindings: list[ScenarioFinding]
    coverage: Literal["COMPLETE", "PARTIAL", "UNKNOWN"]
    reversibility: Literal["VERIFIED_MOCK", "UNKNOWN"]
    policyVersion: str = POLICY_VERSION
    reasonCodes: list[str]

    @model_validator(mode="after")
    def validate_times(self):
        utc_text(self.computedAt)
        utc_text(self.validUntil)
        return self

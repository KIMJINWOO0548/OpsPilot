"""Read-only local change impact and bitemporal evidence projection."""

from __future__ import annotations

import hashlib
import sqlite3
from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from time import monotonic
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from ..comparison import compare_snapshots
from ..eie import evaluate
from ..evidence_store import authorized_evidence
from ..schema import Actor, Analysis, AnalyzeRequest, Evidence
from .store import VISIBLE_NODES, Node, current_target, node_from_row, scope_params
from .types import (
    ChangeSpec,
    Clocks,
    CopilotError,
    DryRunResult,
    HistorySummary,
    ImpactCount,
    ImpactDiff,
    ImpactLimits,
    ScenarioFinding,
    SourcePin,
    Unit,
    canonical,
    digest,
    utc_text,
)


@dataclass(frozen=True)
class ImpactSnapshot:
    actor: Actor
    clocks: Clocks
    target: Node
    nodes: tuple[Node, ...]
    edges: tuple[tuple[str, str], ...]
    evidence: tuple[Evidence, ...]
    history: HistorySummary
    topology_digest: str
    scope_digest: str
    truncated: bool


class ImpactTraceNode(BaseModel):
    ref: str
    unit: Unit
    parentRef: str | None
    depth: int
    critical: bool


def _policy_evidence(db, actor, spec, known_as_of) -> tuple[Evidence, ...]:
    return tuple(
        evidence
        for evidence in authorized_evidence(
            "",
            actor,
            spec.assetId,
            known_as_of,
            connection=db,
        )
        if evidence.claim_key in spec.claimKeys
        and actor.role in evidence.readable_roles
        and hashlib.sha256(evidence.text.encode("utf-8")).hexdigest() == evidence.checksum
    )


def load_impact_snapshot(
    db: sqlite3.Connection, actor: Actor, spec: ChangeSpec, clocks: Clocks, limits: ImpactLimits
) -> ImpactSnapshot:
    params = scope_params(actor, spec.assetId, clocks)
    params.update(
        node_limit=limits.maxNodes + 1,
        edge_limit=limits.maxEdges + 1,
        ref=spec.targetRef,
        operation=spec.operationId,
        first=utc_text(clocks.effectiveAt - timedelta(days=30)),
    )
    target = current_target(db, actor, spec, clocks.knownAsOf, effective_at=clocks.effectiveAt)
    if not target:
        raise CopilotError(404, "NOT_FOUND", "Change target not found")
    nodes = tuple(
        node_from_row(row)
        for row in db.execute(
            "SELECT * FROM ("
            + VISIBLE_NODES
            + ") WHERE version_rank=1 ORDER BY ref LIMIT :node_limit",
            params,
        )
    )
    edge_versions = tuple(
        (row[0], row[1], row[2])
        for row in db.execute(
            "WITH visible AS (" + VISIBLE_NODES + ") "
            "SELECT e.source_ref,e.target_ref,MAX(e.revision) FROM v2_mock_edges e "
            "JOIN visible s ON e.source_ref=s.ref AND s.version_rank=1 "
            "JOIN visible t ON e.target_ref=t.ref AND t.version_rank=1 "
            "WHERE e.tenant=:tenant AND e.team=:team AND e.recorded_at<=:known "
            "AND e.valid_from<=:effective AND (e.valid_to IS NULL OR :effective<e.valid_to) "
            "AND EXISTS (SELECT 1 FROM json_each(e.roles) WHERE value=:role) "
            "AND EXISTS (SELECT 1 FROM json_each((SELECT acl.roles FROM v2_mock_edges AS acl "
            "WHERE acl.tenant=e.tenant AND acl.team=e.team AND acl.source_ref=e.source_ref "
            "AND acl.target_ref=e.target_ref ORDER BY acl.revision DESC LIMIT 1)) WHERE value=:role) "
            "GROUP BY e.source_ref,e.target_ref ORDER BY e.source_ref,e.target_ref LIMIT :edge_limit",
            params,
        )
    )
    history_rows = dict(
        db.execute(
            "SELECT outcome,COUNT(*) FROM v2_mock_history AS h WHERE tenant=:tenant AND team=:team "
            "AND ref=:ref AND operation_id=:operation AND occurred_at>=:first "
            "AND occurred_at<=:effective AND occurred_at<=:known AND recorded_at<=:known "
            "AND EXISTS (SELECT 1 FROM json_each(h.roles) WHERE value=:role) GROUP BY outcome",
            params,
        ).fetchall()
    )
    total = sum(history_rows.values())
    history = HistorySummary(
        matchedCount=total,
        successful=history_rows.get("SUCCESS", 0),
        failed=history_rows.get("FAILURE", 0),
        recovered=history_rows.get("RECOVERED", 0),
        status="OBSERVED" if total else "NO_HISTORY",
    )
    evidence = _policy_evidence(db, actor, spec, clocks.knownAsOf)
    visible_evidence = {e.evidence_id for e in evidence}
    evidence_projection = [
        {
            **e.model_dump(
                mode="json", exclude={"readable_roles", "tenant", "team", "text", "supersedes"}
            ),
            "supersedes": sorted(visible_evidence.intersection(e.supersedes)),
        }
        for e in evidence
    ]
    topology = digest(
        {
            "target": asdict(target),
            "nodes": [asdict(node) for node in nodes],
            "edgeVersions": edge_versions,
        }
    )
    scope = digest(
        {
            "clocks": clocks.model_dump(mode="json"),
            "spec": spec.model_dump(mode="json"),
            "topology": topology,
            "history": history.model_dump(),
            "evidence": evidence_projection,
        }
    )
    return ImpactSnapshot(
        actor,
        clocks,
        target,
        nodes,
        tuple((source, target) for source, target, _ in edge_versions),
        evidence,
        history,
        topology,
        scope,
        len(nodes) > limits.maxNodes or len(edge_versions) > limits.maxEdges,
    )


def analysis_for(
    actor: Actor, spec: ChangeSpec, claim: str, clocks: Clocks, evidence: tuple[Evidence, ...]
) -> Analysis:
    return evaluate(
        AnalyzeRequest(
            actor=actor,
            asset_id=spec.assetId,
            claim_key=claim,
            effective_at=clocks.effectiveAt,
            known_as_of=clocks.knownAsOf,
        ),
        seed=list(evidence),
    )


def compare_observations(
    db: sqlite3.Connection, actor: Actor, spec: ChangeSpec, clocks: Clocks, second_cutoff: datetime
) -> dict:
    second = Clocks(effectiveAt=clocks.effectiveAt, knownAsOf=second_cutoff)
    first_evidence = _policy_evidence(db, actor, spec, clocks.knownAsOf)
    second_evidence = _policy_evidence(db, actor, spec, second_cutoff)
    return {
        "items": [
            {
                "claimKey": claim,
                **compare_snapshots(
                    analysis_for(actor, spec, claim, clocks, first_evidence),
                    analysis_for(actor, spec, claim, second, second_evidence),
                ).model_dump(mode="json"),
            }
            for claim in spec.claimKeys
        ]
    }


def _affected_nodes(
    snapshot: ImpactSnapshot, limits: ImpactLimits, deadline: float
) -> tuple[list[ImpactTraceNode], bool]:
    """Keep the first shortest path in the ordered, ACL-filtered snapshot."""
    nodes = {node.ref: node for node in snapshot.nodes}
    incomplete = (
        snapshot.truncated
        or len(snapshot.nodes) > limits.maxNodes
        or len(snapshot.edges) > limits.maxEdges
        or len(nodes) != len(snapshot.nodes)
        or nodes.get(snapshot.target.ref) != snapshot.target
    )
    graph = defaultdict(list)
    for source, target in sorted(snapshot.edges[: limits.maxEdges]):
        if source not in nodes or target not in nodes:
            incomplete = True
            continue
        graph[source].append(target)
    seen = set()
    trace = []
    queue = deque([(snapshot.target.ref, None, 0)])
    while queue:
        ref, parent, depth = queue.popleft()
        if ref in seen:
            continue
        if depth > limits.maxDepth or len(seen) >= limits.maxNodes or monotonic() > deadline:
            return trace, True
        node = nodes.get(ref)
        if node is None:
            return trace, True
        seen.add(ref)
        trace.append(
            ImpactTraceNode(
                ref=ref, unit=node.unit, parentRef=parent, depth=depth, critical=node.critical
            )
        )
        queue.extend((child, ref, depth + 1) for child in graph[ref] if child not in seen)
    return trace, incomplete or monotonic() > deadline


def scenario_findings(
    snapshot: ImpactSnapshot, spec: ChangeSpec, limits: ImpactLimits
) -> tuple[list[ScenarioFinding], bool]:
    result = []
    offsets = (("requested-time", 0), ("next-shift", 8))
    for scenario_id, hours in offsets:
        for claim in spec.claimKeys:
            if len(result) >= limits.maxScenarios:
                return result, True
            clocks = Clocks(
                effectiveAt=snapshot.clocks.effectiveAt + timedelta(hours=hours),
                knownAsOf=snapshot.clocks.knownAsOf,
            )
            baseline = analysis_for(snapshot.actor, spec, claim, clocks, snapshot.evidence)
            simulated_conflict = (
                spec.kind == "CONFIG"
                and spec.params.minutes > 30
                and baseline.state == "SUPPORTED"
                and baseline.recommended_action == "sensor_diagnostic_first"
            )
            result.append(
                ScenarioFinding(
                    scenarioId=scenario_id + "-" + claim,
                    claimKey=claim,
                    assumption="합성 점검 간격 상한 30분"
                    if simulated_conflict
                    else "가상 전후 및 규정 적용 시점 확인",
                    effectiveAt=clocks.effectiveAt,
                    baselineState=baseline.state,
                    state="CONFLICT" if simulated_conflict else baseline.state,
                    reason="등록된 합성 점검 간격 상한을 초과합니다."
                    if simulated_conflict
                    else baseline.reason,
                    pins=[
                        SourcePin(
                            pinId=pin_id(pin.evidence_id, pin.source_version, pin.checksum),
                            evidenceId=pin.evidence_id,
                            sourceId=pin.source_id,
                            sourceVersion=pin.source_version,
                            locator=pin.locator,
                            checksum=pin.checksum,
                        )
                        for pin in baseline.citations
                    ],
                )
            )
    return result, False


def pin_id(evidence_id: str, source_version: str, checksum: str) -> str:
    return digest([evidence_id, source_version, checksum])


def dry_run_digest(result: DryRunResult) -> str:
    return digest(
        result.model_dump(
            mode="json",
            exclude={
                "simulationId",
                "simulationDigest",
                "computedAt",
                "validUntil",
                "requestId",
            },
        )
    )


def dry_run_expiry(
    snapshot: ImpactSnapshot, scenarios: list[ScenarioFinding], now: datetime
) -> datetime:
    relevant_ids = {pin.evidenceId for item in scenarios for pin in item.pins}
    expiries = [
        item.valid_to
        for item in snapshot.evidence
        if item.evidence_id in relevant_ids
        and item.valid_to
        and item.valid_to > snapshot.clocks.effectiveAt
    ]
    return min(
        now + timedelta(minutes=15),
        snapshot.clocks.effectiveAt + timedelta(hours=1),
        snapshot.clocks.knownAsOf + timedelta(hours=1),
        *expiries,
    )


def _impact_count(unit, count, snapshot: ImpactSnapshot, known: bool) -> ImpactCount:
    if not known:
        return ImpactCount(
            unit=unit, value=None, estimateKind="UNKNOWN", methodId="authorized-dependency-closure"
        )
    if unit == "jobs" and snapshot.clocks.effectiveAt > snapshot.clocks.knownAsOf:
        return ImpactCount(
            unit=unit, value=count, estimateKind="ESTIMATE", methodId="projected-authorized-jobs"
        )
    return ImpactCount(
        unit=unit,
        value=count,
        estimateKind="EXACT_IN_SNAPSHOT",
        methodId="authorized-dependency-closure",
    )


def _impact_counts(
    snapshot: ImpactSnapshot, trace: list[ImpactTraceNode], *, mutated: bool, known: bool
) -> list[ImpactCount]:
    counts = Counter(node.unit for node in trace)
    counts.setdefault(snapshot.target.unit, 0)
    return [
        _impact_count(unit, counts[unit] if mutated else 0, snapshot, known)
        for unit in sorted(counts)
    ]


def is_no_change(result: DryRunResult) -> bool:
    """Require a verified difference record. JSON distinguishes false from zero."""
    return (
        result.coverage == "COMPLETE"
        and bool(result.diff)
        and all(canonical(item.before) == canonical(item.after) for item in result.diff)
    )


def impact_trace(
    snapshot: ImpactSnapshot, result: DryRunResult, limits: ImpactLimits
) -> list[ImpactTraceNode] | None:
    """Project a visible simulation without adding fields to the saved digest."""
    if (
        result.coverage != "COMPLETE"
        or result.inputSnapshot != snapshot.scope_digest
        or result.clocks != snapshot.clocks
        or len(result.scenarioFindings) > limits.maxScenarios
        or len(result.diff) != 1
        or result.diff[0].targetRef != snapshot.target.ref
        or canonical(result.diff[0].before) != canonical(snapshot.target.value)
    ):
        return None
    trace, incomplete = _affected_nodes(snapshot, limits, monotonic() + limits.maxSeconds)
    mutated = not is_no_change(result)
    if incomplete or result.counts != _impact_counts(snapshot, trace, mutated=mutated, known=True):
        return None
    return trace if mutated else []


def compute_dry_run(
    snapshot: ImpactSnapshot,
    spec: ChangeSpec,
    limits: ImpactLimits,
    *,
    request_id: str,
    request_revision: int,
    now: datetime,
) -> DryRunResult:
    deadline = monotonic() + limits.maxSeconds
    before = after = {}
    target = snapshot.target
    try:
        before = type(spec.params).model_validate(target.value).model_dump()
        after = spec.params.model_dump()
        understood = True
    except ValidationError:
        understood = False
    trace, bounded = _affected_nodes(snapshot, limits, deadline)
    scenarios, scenario_bounded = scenario_findings(snapshot, spec, limits)
    partial = bounded or scenario_bounded or monotonic() > deadline
    mutated = understood and canonical(before) != canonical(after)
    codes = []
    if not understood:
        codes.append("UNKNOWN_TARGET_VALUE")
    if partial:
        codes.append("IMPACT_BUDGET_EXCEEDED")
    if snapshot.history.status == "NO_HISTORY":
        codes.append("NO_HISTORY")
    if any(item.state == "CONFLICT" for item in scenarios):
        codes.append("SIMULATED_CONFLICT")
    if any(item.baselineState != "SUPPORTED" for item in scenarios):
        codes.append("EIE_REVIEW_REQUIRED")
    result = DryRunResult(
        simulationId=uuid4().hex,
        simulationDigest="",
        requestId=request_id,
        requestRevision=request_revision,
        clocks=snapshot.clocks,
        inputSnapshot=snapshot.scope_digest,
        computedAt=now,
        validUntil=dry_run_expiry(snapshot, scenarios, now),
        counts=_impact_counts(snapshot, trace, mutated=mutated, known=understood and not partial),
        diff=[ImpactDiff(targetRef=target.ref, category=spec.kind, before=before, after=after)]
        if understood
        else [],
        history=snapshot.history,
        scenarioFindings=scenarios,
        coverage="UNKNOWN" if not understood else "PARTIAL" if partial else "COMPLETE",
        reversibility="VERIFIED_MOCK" if understood and not partial else "UNKNOWN",
        reasonCodes=codes,
    )
    return result.model_copy(update={"simulationDigest": dry_run_digest(result)})

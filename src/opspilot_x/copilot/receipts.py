"""Integrity-checked v2 receipts and independent PDF rendering."""

import hashlib
import json
from datetime import datetime
from textwrap import wrap
from typing import Literal

from pydantic import Field, ValidationError

from ..pdf_report import _display_value, _FIELD_COLUMNS, _serialize_pdf
from .canary import matches_conflict_observation
from .impact import dry_run_digest
from .review import load_verified_bundle
from .types import CopilotError, DryRunResult, Input, SourcePin, canonical, digest, utc_text


class OperationReceipt(Input):
    receiptVersion: Literal[1] = 1
    receiptId: str
    kind: Literal["APPLY", "ROLLBACK"]
    status: Literal["SUCCEEDED"] = "SUCCEEDED"
    occurredAt: datetime
    recordedAt: datetime
    requestId: str
    approvalId: str
    executionId: str
    operationKey: str
    inputDigest: str
    actorRef: str
    policyVersion: str
    targetRef: str
    previousRevision: int = Field(ge=1)
    resultingRevision: int = Field(ge=2)
    trigger: dict
    evidenceRefs: list[SourcePin]
    appliedReceiptId: str | None = None
    before: dict
    after: dict


def _invalid() -> CopilotError:
    return CopilotError(409, "RECEIPT_UNVERIFIED", "The operation receipt could not be verified")


def verify_operation_receipt(db, receipt, execution) -> dict:
    # The execution module owns the effect key contract; import it lazily to avoid a router cycle.
    from .execution import action_input_digest, operation_key

    approval = db.execute(
        "SELECT a.*, r.tenant, r.team FROM approvals_v2 a "
        "JOIN change_requests_v2 r ON r.id=a.request_id WHERE a.id=?",
        (execution["approval_id"],),
    ).fetchone()
    action = db.execute(
        "SELECT * FROM outbox_v2 WHERE execution_id=? AND kind=?",
        (execution["id"], receipt["kind"]),
    ).fetchone()
    if approval is None or action is None:
        raise _invalid()
    bundle = load_verified_bundle(approval, allow_revoked=True)
    try:
        doc = OperationReceipt.model_validate_json(receipt["payload_json"])
        payload = doc.model_dump(mode="json")
        payload_hash = digest(payload)
        trigger = json.loads(action["trigger_json"])
        stamp = utc_text(doc.occurredAt)
        recorded = utc_text(doc.recordedAt)
        saved = utc_text(datetime.fromisoformat(receipt["created_at"]))
        simulation = db.execute(
            "SELECT result_json FROM dry_runs_v2 WHERE id=? AND request_id=?",
            (bundle.simulationId, bundle.requestId),
        ).fetchone()
        if simulation is None:
            raise _invalid()
        result = DryRunResult.model_validate_json(simulation[0])
        expected_pins = {
            pin.pinId: pin.model_dump(mode="json")
            for finding in result.scenarioFindings
            for pin in finding.pins
        }
    except (TypeError, ValueError, ValidationError) as exc:
        raise _invalid() from exc
    if (
        payload_hash != receipt["payload_digest"]
        or doc.receiptId != receipt["id"]
        or doc.kind != receipt["kind"]
        or doc.executionId != execution["id"]
        or doc.executionId != receipt["execution_id"]
    ):
        raise _invalid()

    parent_row = None
    before, after = bundle.before, bundle.after
    prior, actor = bundle.targetRevision, bundle.approverRef
    if doc.kind == "ROLLBACK":
        parent_row = db.execute(
            "SELECT * FROM operation_receipts_v2 WHERE execution_id=? AND kind='APPLY'",
            (execution["id"],),
        ).fetchone()
        if parent_row is None:
            raise _invalid()
        parent = verify_operation_receipt(db, parent_row, execution)
        if not matches_conflict_observation(
            db,
            execution["id"],
            bundle.conditions,
            datetime.fromisoformat(parent["occurredAt"]),
            doc.occurredAt,
            doc.trigger,
        ):
            raise _invalid()
        prior, actor = parent["resultingRevision"], "system:local-rollback"
        before, after = after, before
    elif "conflictEvidence" in doc.trigger:
        raise _invalid()

    expected_key = operation_key(approval["tenant"], approval["team"], execution["id"], doc.kind)
    expected_input = action_input_digest(approval["approval_digest"], doc.kind, parent_row)
    if (
        doc.operationKey != receipt["operation_key"]
        or doc.inputDigest != receipt["input_digest"]
        or doc.operationKey != action["operation_key"]
        or doc.inputDigest != action["input_digest"]
        or doc.operationKey != expected_key
        or doc.inputDigest != expected_input
        or doc.requestId != execution["request_id"]
        or doc.requestId != bundle.requestId
        or doc.approvalId != execution["approval_id"]
        or doc.targetRef != bundle.targetRef
        or doc.policyVersion != bundle.policyVersion
        or canonical(doc.before) != canonical(before)
        or canonical(doc.after) != canonical(after)
        or doc.appliedReceiptId != (parent_row["id"] if parent_row else None)
        or doc.previousRevision != prior
        or doc.resultingRevision != prior + 1
        or doc.actorRef != actor
        or canonical(doc.trigger) != canonical(trigger)
        or (
            "conditions" in trigger
            and canonical(trigger["conditions"])
            != canonical(bundle.conditions.model_dump(mode="json"))
        )
        or result.simulationDigest != bundle.simulationDigest
        or dry_run_digest(result) != bundle.simulationDigest
        or payload["evidenceRefs"] != list(expected_pins.values())
        or stamp != saved
        or recorded != stamp
    ):
        raise _invalid()
    return payload


def public_receipt(payload: dict) -> dict:
    return {key: value for key, value in payload.items() if key not in {"before", "after"}}


def store_operation_receipt(db, receipt: OperationReceipt) -> None:
    payload = receipt.model_dump(mode="json")
    db.execute(
        "INSERT INTO operation_receipts_v2(id,execution_id,kind,operation_key,input_digest,"
        "payload_json,payload_digest,created_at) VALUES(?,?,?,?,?,?,?,?)",
        (
            receipt.receiptId,
            receipt.executionId,
            receipt.kind,
            receipt.operationKey,
            receipt.inputDigest,
            canonical(payload),
            digest(payload),
            utc_text(receipt.recordedAt),
        ),
    )
    db.execute(
        "INSERT INTO receipt_reports_v2(receipt_id,status,created_at) VALUES(?,'PENDING',?)",
        (receipt.receiptId, utc_text(receipt.recordedAt)),
    )


def _decision_fields(trigger: dict):
    """Keep historical reports without a window snapshot readable."""
    if "evaluatedAt" not in trigger:
        return
    policy = trigger["conditions"]
    error = policy["errorThresholdBps"]
    conflict = policy["conflictThreshold"]
    yield "Evaluated", trigger["evaluatedAt"]
    yield "Triggers", ", ".join(trigger["reasons"])
    yield "Active until", trigger["activeUntil"]
    yield "Observe by", trigger["observationDeadline"]
    yield "Window", f"{policy['observationWindowSeconds']} s, {trigger['closedWindows']} closed"
    yield (
        "Error limit",
        ("off" if error is None else f"> {error} bp, minimum {policy['minimumSamples']} samples"),
    )
    yield "Conflict limit", "off" if conflict is None else f"> {conflict}"
    if trigger.get("observations"):
        yield "Coverage", trigger["observations"]
    if trigger.get("omittedWindows"):
        yield "Omitted", f"{trigger['omittedWindows']} additional windows with data"
    if evidence := trigger.get("conflictEvidence"):
        yield "EIE conflict", evidence["reasonCode"]
        yield "Observed", evidence["occurredAt"]
        yield "Recorded", evidence["recordedAt"]
        yield (
            "Threshold crossed",
            f"Event {evidence['ordinal']} in window ending {evidence['windowEnd']}",
        )
        for pin in evidence["pins"]:
            yield "Observed source", f"{pin['sourceId']} {pin['sourceVersion']} {pin['locator']}"
    for window in trigger["windows"]:
        yield "Window end", window["end"]
        yield (
            "Evidence",
            (
                f"Errors {window['errors']}/{window['samples']}, "
                f"EIE conflicts {window['conflicts']}, supported {window['supported']}"
            ),
        )


def render_copilot_receipt(report: dict) -> bytes:
    rows = [("heading", f"COPILOT {report['kind']} RECEIPT")]
    fields = (
        ("Receipt", report["receiptId"]),
        ("Request", report["requestId"]),
        ("Approval", report["approvalId"]),
        ("Execution", report["executionId"]),
        ("Committed", report["occurredAt"]),
        ("Actor", report["actorRef"]),
        ("Policy", report["policyVersion"]),
        ("Target", report["targetRef"]),
        ("Revision", f"{report['previousRevision']} -> {report['resultingRevision']}"),
        ("Trigger", report["trigger"].get("reason", "")),
        *_decision_fields(report["trigger"]),
        ("Apply receipt", report["appliedReceiptId"] or ""),
        ("Effect key", report["operationKey"]),
        ("Input SHA-256", report["inputDigest"]),
        ("JSON SHA-256", digest(report)),
    )
    evidence = tuple(
        ("Evidence", f"{pin['sourceId']} {pin['sourceVersion']} {pin['locator']}")
        for pin in report["evidenceRefs"]
    )
    for label, value in fields + evidence:
        sanitized = _display_value(str(value))
        for index, line in enumerate(wrap(sanitized, width=56) or [""]):
            prefix = f"{(label if index == 0 else ''):<{_FIELD_COLUMNS}}"
            rows.append(("field" if line.isascii() else "unicode", prefix + line))
    return _serialize_pdf(rows)


def report_binding(payload: dict, checksum: str) -> str:
    """Tie the published file to the exact authorized JSON, not only its own bytes."""
    return digest(
        ["copilot-pdf-v1", payload["receiptId"], digest(public_receipt(payload)), checksum]
    )


def receipt_report(db, payload: dict) -> tuple[bytes, str] | None:
    row = db.execute(
        "SELECT pdf_bytes,pdf_digest,status,binding_digest FROM receipt_reports_v2 WHERE receipt_id=?",
        (payload["receiptId"],),
    ).fetchone()
    if row is None or row["status"] != "READY":
        return None
    pdf = row["pdf_bytes"]
    if not isinstance(pdf, bytes) or not pdf.startswith(b"%PDF-"):
        raise _invalid()
    checksum = hashlib.sha256(pdf).hexdigest()
    if checksum != row["pdf_digest"]:
        raise _invalid()
    if row["binding_digest"] is None:
        # Legacy publications have no cross-reference. Compare their immutable
        # bytes with the deterministic renderer, without changing stored files.
        try:
            expected = render_copilot_receipt(public_receipt(payload))
        except (ValueError, RuntimeError, OSError) as exc:
            raise _invalid() from exc
        if expected != pdf:
            raise _invalid()
    elif row["binding_digest"] != report_binding(payload, checksum):
        raise _invalid()
    return pdf, checksum

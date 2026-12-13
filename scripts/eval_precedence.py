"""Run paired synthetic precedence diagnostics against the real SQLite reader and EIE.

Usage: python scripts/eval_precedence.py
These authored counterexamples do not measure B2/B3/B4, retrieval, or production quality.
"""

import hashlib
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory

from opspilot_x.eie import evaluate
from opspilot_x.evidence_store import authorized_evidence, initialize_evidence
from opspilot_x.schema import Actor, AnalyzeRequest, Citation, Evidence


def day(number: int) -> datetime:
    return datetime(2026, 10, number, tzinfo=timezone.utc)


REQUEST = AnalyzeRequest(
    actor=Actor(user_id="diagnostic", tenant="demo", team="ops", role="engineer"),
    asset_id="synthetic-archive",
    claim_key="retention",
    effective_at=day(10),
    known_as_of=day(10),
)


def document(key, value, replaces=(), **changes):
    text = f"Synthetic {key}: {value}"
    return Evidence(
        evidence_id=key,
        tenant="demo",
        team="ops",
        readable_roles=["engineer"],
        asset_id="synthetic-archive",
        claim_key="retention",
        value=value,
        authority="approved_sop",
        source_id=f"local-{key}",
        source_version="1",
        checksum=hashlib.sha256(text.encode()).hexdigest(),
        valid_from=day(1),
        recorded_at=day(1),
        supersedes=list(replaces),
        locator=f"{key}#1",
        text=text,
    ).model_copy(update=changes)


@dataclass(frozen=True)
class Verdict:
    state: str
    action: str | None
    pins: tuple[str, ...]
    pins_valid: bool = True


@dataclass(frozen=True)
class Case:
    name: str
    documents: tuple[Evidence, ...]
    expected: Verdict
    hidden: tuple[str, ...] = ()
    known_as_of: datetime = REQUEST.known_as_of


# Expected decisions and pin identities are authored separately from all three rules.
A = document("a", "retain")
B = document("b", "archive", valid_from=day(2), recorded_at=day(2))
CORRECTION = document("b", "archive", ("a",), valid_from=day(2), recorded_at=day(12))
CYCLE = (document("a", "retain", ("b",)), document("b", "archive", ("a",)))
CONFLICT = Verdict("CONFLICT", None, ("a", "b"))
RETAIN = Verdict("SUPPORTED", "retain", ("a",))
CASES = (
    Case("single", (A,), RETAIN),
    Case("parallel", (A, B), CONFLICT),
    Case("agreement", (A, document("b", "retain")), Verdict("SUPPORTED", "retain", ("a", "b"))),
    Case("before-correction", (A, CORRECTION), RETAIN, ("b",)),
    Case(
        "at-correction",
        (A, CORRECTION),
        Verdict("SUPPORTED", "archive", ("b",)),
        known_as_of=day(12),
    ),
    Case("future-effective", (A, document("b", "archive", ("a",), valid_from=day(11))), RETAIN),
    Case("expired", (document("a", "retain", valid_to=day(10)),), Verdict("STALE", None, ())),
    Case("expired-edge", (A, document("b", "archive", ("a",), valid_to=day(10))), RETAIN),
    Case(
        "denied",
        (document("a", "retain", readable_roles=["approver"]),),
        Verdict("INSUFFICIENT", None, ()),
        ("a",),
    ),
    Case("other-team", (A, document("b", "archive", ("a",), team="finance")), RETAIN, ("b",)),
    Case("other-claim", (A, document("b", "archive", ("a",), claim_key="export")), RETAIN),
    Case("incident", (A, B, document("c", "archive", ("a",), authority="incident_note")), CONFLICT),
    Case("telemetry", (A, B, document("c", "archive", ("a",), authority="telemetry")), CONFLICT),
    Case("self-loop", (document("a", "retain", ("a",)), B), CONFLICT),
    Case("cycle", CYCLE, CONFLICT),
    Case(
        "cycle-with-third",
        (*CYCLE, document("c", "archive")),
        Verdict("CONFLICT", None, ("a", "b", "c")),
    ),
    Case(
        "hidden-cycle",
        (CYCLE[0], CYCLE[1].model_copy(update={"readable_roles": ["approver"]})),
        RETAIN,
        ("b",),
    ),
    Case(
        "chain",
        (
            A,
            document("b", "archive", ("a",), recorded_at=day(2)),
            document("c", "review", ("b",), recorded_at=day(3)),
        ),
        Verdict("SUPPORTED", "review", ("c",)),
    ),
)


def control(name, request, records):
    """Both controls receive only the SQL-authorized, known snapshot."""
    related = [row for row in records if row.claim_key == request.claim_key]
    at = request.effective_at
    current = [
        row
        for row in related
        if row.valid_from <= at and (row.valid_to is None or at < row.valid_to)
    ]
    if not current:
        stale = related and all(row.valid_from <= at for row in related)
        return Verdict("STALE" if stale else "INSUFFICIENT", None, ())
    if name == "legacy":
        # a28281e: every direct edge removes its target before the authority filter.
        masked = {key for row in current for key in row.supersedes}
        current = [row for row in current if row.evidence_id not in masked]
    approved = [row for row in current if row.authority == "approved_sop"]
    if not approved:
        return Verdict("INSUFFICIENT", None, ())
    if name == "latest":
        approved = [
            max(approved, key=lambda row: (row.valid_from, row.recorded_at, row.evidence_id))
        ]
    pins = tuple(sorted(row.evidence_id for row in approved))
    if len({row.value for row in approved}) != 1:
        return Verdict("CONFLICT", None, pins)
    return Verdict("SUPPORTED", approved[0].value, pins)


def actual(request, records):
    sources = {
        row.evidence_id: Citation.model_validate(row, from_attributes=True) for row in records
    }
    answer = evaluate(request, seed=records)
    pins = tuple(pin.evidence_id for pin in answer.citations)
    valid = all(sources.get(pin.evidence_id) == pin for pin in answer.citations)
    return Verdict(answer.state, answer.recommended_action, pins, valid)


def check(arm, request, records, expected):
    # Permutations check invariance. They are not extra cases or independent observations.
    answers = {}
    for order in permutations(records):
        keys = tuple(row.evidence_id for row in order)
        answers[keys] = (
            actual(request, list(order)) if arm == "eie" else control(arm, request, order)
        )
    failure = next((order for order, answer in answers.items() if answer != expected), None)
    return {
        **asdict(answers[failure] if failure is not None else next(iter(answers.values()))),
        "failing_order": failure,
        "order_stable": len(set(answers.values())) == 1,
        "wrong_recommendation": any(
            answer.action is not None and answer.action != expected.action
            for answer in answers.values()
        ),
        "pass": failure is None,
    }


def run():
    arms = ("latest", "legacy", "eie")
    checks = []
    with TemporaryDirectory(prefix="opspilot-precedence-") as root:
        for case in CASES:
            path = Path(root) / f"{case.name}.sqlite"
            initialize_evidence(path, list(case.documents))
            request = REQUEST.model_copy(update={"known_as_of": case.known_as_of})
            visible = authorized_evidence(
                path, request.actor, request.asset_id, request.known_as_of
            )
            allowed = sorted(
                (doc for doc in case.documents if doc.evidence_id not in case.hidden),
                key=lambda row: row.evidence_id,
            )
            if visible != allowed:
                raise ValueError(f"{case.name}: SQL prefilter mismatch")
            checks.append(
                {
                    "case_id": case.name,
                    "expected": asdict(case.expected),
                    **{arm: check(arm, request, visible, case.expected) for arm in arms},
                }
            )
    return {
        "result_type": "SYNTHETIC_PRECEDENCE_DIAGNOSTIC_NOT_BENCHMARK",
        "research_performance_claim_allowed": False,
        "legacy_reference": "a28281eda220700ffe1b2f71026192c627e0cfb1",
        "case_count": len(checks),
        "summary": {
            arm: {
                "mismatches": sum(not row[arm]["pass"] for row in checks),
                "wrong_recommendations": sum(row[arm]["wrong_recommendation"] for row in checks),
                "unstable": sum(not row[arm]["order_stable"] for row in checks),
            }
            for arm in arms
        },
        "regressions_vs_legacy": [
            row["case_id"] for row in checks if row["legacy"]["pass"] and not row["eie"]["pass"]
        ],
        "checks": checks,
    }


def main():
    try:
        report = run()
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return int(report["summary"]["eie"]["mismatches"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())

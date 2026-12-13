"""Precedence must agree across EIE, the timeline and the model boundary."""

from datetime import timedelta

import pytest

from opspilot_x.eie import evaluate, load_seed
from opspilot_x.evidence_store import initialize_evidence, search_evidence
from opspilot_x.hybrid import HybridRag
from opspilot_x.schema import AnalyzeRequest


def _rule(name, *targets, **fields):
    source = next(item for item in load_seed() if item.evidence_id == "SOP-A103-v2")
    return source.model_copy(update={"evidence_id": name, "supersedes": list(targets), **fields})


def _timeline(path, request, records):
    initialize_evidence(path, records)
    rows = search_evidence(
        path,
        request.actor,
        known_as_of=request.known_as_of,
        effective_at=request.effective_at,
    )
    return {row["evidence_id"]: row for row in rows}


def _unexpected(*args):
    pytest.fail("A blocked request reached a model")


@pytest.mark.parametrize("authority", ["incident_note", "telemetry"])
def test_lower_authority_cannot_erase_a_conflict(current, tmp_path, authority):
    request = AnalyzeRequest.model_validate(current)
    records = [
        _rule("policy"),
        _rule("other", value="manual_inspection"),
        _rule("note", "other", authority=authority),
    ]
    analysis = evaluate(request, records)
    assert analysis.state == "CONFLICT"
    assert analysis.recommended_action is None
    assert [pin.evidence_id for pin in analysis.citations] == ["other", "policy"]
    report = HybridRag(_unexpected, _unexpected).analyze(request, records, "점검")
    assert report.model_status == "POLICY_BLOCKED"
    rows = _timeline(tmp_path / "timeline.db", request, records)
    assert rows["other"]["temporal_status"] == "VALID"
    assert rows["note"]["supersedes"] == []


def test_an_ignored_note_cannot_remove_the_only_authorized_draft_source(current):
    request = AnalyzeRequest.model_validate(current)
    records = [_rule("policy"), _rule("memo", "policy", authority="incident_note")]

    def draft(query, sources):
        assert [item["evidence_id"] for item in sources] == ["policy"]
        return {
            "action": sources[0]["action"],
            "citations": [{"evidence_id": "policy", "quote": sources[0]["text"]}],
        }

    report = HybridRag(lambda texts: [[1.0] for _ in texts], draft).analyze(
        request, records, "점검"
    )
    assert report.model_status == "DRAFT_READY"


def test_cycle_is_not_a_tiebreaker_even_if_all_values_agree(current, tmp_path):
    request = AnalyzeRequest.model_validate(current)
    records = [
        _rule("a", "b", "tail"),
        _rule("b", "a"),
        _rule("tail"),
        _rule("self", "self"),
        _rule("unrelated"),
        _rule("other-claim", "a", claim_key="unrelated"),
    ]
    result = evaluate(request, records)
    assert result.state == "CONFLICT" and result.recommended_action is None
    assert {c.evidence_id for c in result.citations} == {"a", "b", "tail", "self", "unrelated"}
    assert result == evaluate(request, list(reversed(records)))
    rows = _timeline(tmp_path / "cycle.db", request, records)
    assert {key for key, row in rows.items() if row["temporal_status"] == "CONFLICT"} == {
        "a",
        "b",
        "self",
    }
    assert rows["other-claim"]["supersedes"] == []
    assert rows["tail"]["temporal_status"] == "VALID"
    assert rows["unrelated"]["temporal_status"] == "VALID"


def test_cycles_cannot_cross_visibility_time_or_claim_boundaries(current, tmp_path):
    request = AnalyzeRequest.model_validate(current)
    future = request.known_as_of + timedelta(seconds=1)
    records = [
        _rule("live", "outside", "later", "expired", "other", "future", "old"),
        _rule("outside", "live", readable_roles=["approver"]),
        _rule("later", "live", recorded_at=future),
        _rule("expired", "live", valid_to=request.effective_at),
        _rule("other", "live", claim_key="other"),
        _rule("future", "live", valid_from=future),
        _rule("old", value="manual_inspection"),
    ]
    result = evaluate(request, records)
    assert result.state == "SUPPORTED"
    assert [pin.evidence_id for pin in result.citations] == ["live"]
    rows = _timeline(tmp_path / "filtered.db", request, records)
    assert rows["live"]["temporal_status"] == "VALID"
    assert rows["old"]["temporal_status"] == "SUPERSEDED"
    assert "outside" not in str(rows) and "later" not in str(rows)
    assert evaluate(request.model_copy(update={"known_as_of": future}), records).state == "CONFLICT"


def test_deep_correction_chain_with_repeated_edges_is_iterative(current):
    request = AnalyzeRequest.model_validate(current)
    first = _rule("0")
    records = [first] + [
        first.model_copy(update={"evidence_id": str(i), "supersedes": [str(i - 1)] * 2})
        for i in range(1, 1500)
    ]
    result = evaluate(request, list(reversed(records)))
    assert result.state == "SUPPORTED"
    assert [pin.evidence_id for pin in result.citations] == ["1499"]

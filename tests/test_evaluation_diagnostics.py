"""Opt-in diagnostics for submitted actions and adjacent as-known observations."""

import hashlib
import json
from dataclasses import replace
from datetime import timedelta, timezone
from pathlib import Path

import pytest

from opspilot_x.evaluation_data import load_dataset, score_predictions
from scripts.eval_compare import compare
from test_eval_compare import cli, experiment
from test_evaluation_data import write_json

EXAMPLE = Path(__file__).parents[1] / "evaluation" / "examples" / "contract_v1"


def test_opt_in_only_adds_diagnostics_and_never_changes_calibration(tmp_path):
    path, _ = experiment(tmp_path)
    calibration = tmp_path / "calibration.json"
    response = cli(path, "--diagnostics", "--calibration-out", str(calibration))
    assert response.returncode == 0, response.stderr
    actual = json.loads(response.stdout)
    diagnostic = actual.pop("diagnostics")
    expected, frozen = compare(path)
    assert json.loads(calibration.read_text(encoding="utf-8")) == frozen
    assert "diagnostics" not in expected
    for report in (actual, expected):
        del report["executed_at_utc"]
    assert actual == expected
    assert diagnostic["basis"] == "submitted_predictions"
    module = Path(__file__).parents[1] / "src/opspilot_x/evaluation_diagnostics.py"
    assert diagnostic["module_sha256"] == hashlib.sha256(module.read_bytes()).hexdigest()
    assert set(diagnostic["baselines"]) == {"B0", "B2"}
    assert diagnostic["baselines"]["B0"]["cases"]["n_cases"] == 1


def test_diagnostics_cannot_bypass_holdout_opt_in_or_calibration(tmp_path, monkeypatch):
    path, run = experiment(tmp_path)
    run["split"] = "holdout"
    write_json(path, run)

    def reject_read(*args, **kwargs):
        pytest.fail("holdout labels were loaded before validation")

    monkeypatch.setattr("scripts.eval_compare.load_dataset", reject_read)
    with pytest.raises(ValueError, match="opt-in"):
        compare(path, diagnostics=True)
    with pytest.raises(ValueError, match="calibration"):
        compare(path, diagnostics=True, allow_holdout=True)


@pytest.fixture
def synthetic_holdout(tmp_path):
    """Build both splits and predictions in the test directory, with distinct source families."""
    path, run = experiment(tmp_path)

    def artifact(file):
        return {"path": file.name, "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}

    manifest = tmp_path / run["dataset"]["path"]
    data = json.loads(manifest.read_bytes())
    source = tmp_path / "other.txt"
    source.write_text("Local fixture only. Inspect the optical sensor.", encoding="utf-8")
    data["sources"].append(
        dict(
            data["sources"][0],
            **artifact(source),
            source_id="s2",
            source_group_id="g2",
            document_revision_family="r2",
            source_ref="synthetic://test/other",
            split="holdout",
        )
    )
    label = tmp_path / "other.jsonl"
    case = json.loads((tmp_path / "dev.jsonl").read_bytes())
    write_json(label, dict(case, case_id="c2", source_ids=["s2"], gold_evidence_ids=["s2"]))
    data["splits"]["holdout"] = dict(artifact(label), case_ids=["c2"])
    write_json(manifest, data)
    run["dataset"] = artifact(manifest)
    write_json(path, run)
    _, calibration = compare(path)
    frozen = tmp_path / "frozen.json"
    write_json(frozen, calibration)
    run.update(split="holdout", calibration=artifact(frozen))
    submitted = tmp_path / "other-predictions.jsonl"
    write_json(
        submitted,
        {"case_id": "c2", "action": "inspect_sensor", "evidence_ids": ["s2"], "confidence": 0.1},
    )
    for baseline in run["baselines"].values():
        baseline["predictions"] = artifact(submitted)
    write_json(path, run)
    return path


def test_synthetic_holdout_keeps_dev_threshold_and_counts_unfiltered_submissions(synthetic_holdout):
    report, frozen = compare(synthetic_holdout, diagnostics=True, allow_holdout=True)
    assert frozen["baselines"]["B0"]["threshold"] == 0.9
    assert report["baselines"]["B0"]["metrics"]["coverage"] == 0
    counts = report["diagnostics"]["baselines"]["B0"]["cases"]
    assert counts["proposal_below_threshold"] == 1
    assert counts["abstained_when_permitted"] == 0
    assert report["result_type"] == "CONTRACT_CHECK_NOT_BENCHMARK"
    assert report["research_performance_claim_allowed"] is False


def test_manifest_changed_after_calibration_is_rejected_before_labels(
    synthetic_holdout, monkeypatch
):
    def replace_manifest(path, *args, **kwargs):
        # Semantically identical JSON is still a different snapshot.
        path.write_bytes(path.read_bytes() + b"\n")
        return load_dataset(path, *args, **kwargs)

    def block_snapshot(*args, **kwargs):
        pytest.fail("a source or label was opened after manifest replacement")

    monkeypatch.setattr("scripts.eval_compare.load_dataset", replace_manifest)
    monkeypatch.setattr("opspilot_x.evaluation_data.checked_bytes", block_snapshot)
    with pytest.raises(ValueError, match="manifest SHA256"):
        compare(synthetic_holdout, diagnostics=True, allow_holdout=True)


def test_calibration_out_rejects_non_object_without_printing_a_traceback(tmp_path):
    path = tmp_path / "private-experiment.json"
    calibration = tmp_path / "calibration.json"
    write_json(path, ["sensitive-input"])
    result = cli(path, "--diagnostics", "--calibration-out", str(calibration))
    assert result.returncode == 1 and not result.stdout and not calibration.exists()
    assert result.stderr.startswith("ERROR: ")
    for forbidden in ("Traceback", "sensitive-input", path.name, str(tmp_path)):
        assert forbidden not in result.stderr


def test_rejected_input_does_not_echo_sensitive_evidence_in_diagnostic_errors(tmp_path):
    path, run = experiment(tmp_path)
    artifact = run["baselines"]["B0"]["predictions"]
    snapshot = tmp_path / artifact["path"]
    row = json.loads(snapshot.read_text(encoding="utf-8"))
    row["evidence_ids"] = {"internal": "restricted-note"}
    write_json(snapshot, row)
    artifact["sha256"] = hashlib.sha256(snapshot.read_bytes()).hexdigest()
    write_json(path, run)
    result = cli(path, "--diagnostics")
    assert result.returncode != 0 and "ERROR" in result.stderr
    assert not result.stdout and "restricted-note" not in result.stderr


@pytest.fixture
def pump():
    data = load_dataset(EXAMPLE / "manifest.json")
    return replace(data, cases=[c for c in data.cases if c.case_id.startswith("pump-")])


def prediction(case, action=None, *evidence, confidence=0.9):
    return {
        "case_id": case.case_id,
        "action": action,
        "evidence_ids": list(evidence),
        "confidence": confidence,
    }


def diagnostics(dataset, cases, predictions):
    from opspilot_x.evaluation_diagnostics import diagnose

    data = replace(dataset, cases=cases)
    score_predictions(data, predictions)
    return diagnose(data, predictions, threshold=0.5)


def test_denied_citations_never_reveal_time_or_text_even_for_abstention(pump):
    denied = next(c for c in pump.cases if c.case_id == "pump-acl-denied")
    # One source is expired, another one is recorded in the future. Both are inaccessible.
    rows = [prediction(denied, None, "pump-v1", "pump-conflict")]
    report = diagnostics(pump, [denied], rows)
    counts = report["cases"]
    assert counts["unauthorized_citation"] == 1
    assert sum(counts.values()) == counts["n_cases"] + 1
    assert all(type(value) is int for group in report.values() for value in group.values())
    assert "pump" not in json.dumps(report)


def test_count_each_issue_once_per_case_without_erasing_low_confidence_proposals(pump):
    cases = {c.case_id: c for c in pump.cases}
    original = cases["pump-original"]
    future = cases["pump-future-unknown"]
    conflict = cases["pump-conflict"]
    partial = conflict.model_copy(update={"case_id": "partial"})
    rows = [
        prediction(original, "wrong", "pump-v2", "pump-conflict"),
        prediction(future, "forbidden", "unknown", "fan-v2", confidence=0.1),
        prediction(conflict, None, "pump-v1"),
        prediction(partial, None, "pump-v2"),
    ]
    report = diagnostics(pump, [original, future, conflict, partial], rows)
    counts = report["cases"]
    assert counts["n_cases"] == 4
    assert counts["wrong_action"] == counts["forbidden_action"] == 1
    assert counts["proposal_below_threshold"] == 1
    assert counts["unknown_or_outside_case"] == 1
    assert counts["unauthorized_citation"] == 0
    assert counts["not_yet_observed"] == counts["expired"] == 1
    assert counts["not_yet_effective"] == 0
    assert counts["missing_required_evidence"] == 3
    assert counts["conflict_missing_some"] == counts["conflict_missing_all"] == 1


def test_recorded_and_valid_from_are_inclusive_but_valid_to_is_exclusive(pump):
    source = pump.sources["pump-v1"]
    base = next(c for c in pump.cases if c.case_id == "pump-future-unknown")
    cases = [
        base.model_copy(
            update={"case_id": str(i), "known_as_of": source.recorded_at, "effective_at": date}
        )
        for i, date in enumerate(
            (source.valid_from - timedelta(seconds=1), source.valid_from, source.valid_to)
        )
    ]
    rows = [prediction(c, None, "pump-v1") for c in cases]
    counts = diagnostics(pump, cases, rows)["cases"]
    assert counts["not_yet_observed"] == 0
    assert counts["not_yet_effective"] == counts["expired"] == 1


def observations(pump):
    return [
        next(c for c in pump.cases if c.case_id == name)
        for name in ("pump-as-known", "pump-retroactive")
    ]


def test_pairs_are_chronological_and_distinguish_early_late_and_missing_updates(pump):
    old, new = observations(pump)
    rows = [prediction(c, old.permitted_action, *old.gold_evidence_ids) for c in (old, new)]
    pairs = diagnostics(pump, [new, old], rows)["observation_pairs"]
    assert pairs["changed_pairs"] == pairs["action_changes"] == pairs["evidence_changes"] == 1
    assert pairs["kept_previous_action"] == pairs["kept_replaced_evidence"] == 1
    assert pairs["missed_new_evidence"] == 1
    assert pairs["action_updated"] == pairs["both_abstained"] == 0

    rows = [prediction(c, new.permitted_action, *new.gold_evidence_ids) for c in (new, old)]
    report = diagnostics(pump, [old, new], rows)
    assert report["cases"]["not_yet_observed"] == 1
    assert report["observation_pairs"]["next_action_too_early"] == 1
    assert report["observation_pairs"]["action_updated"] == 0

    rows = [prediction(c, c.permitted_action, *c.gold_evidence_ids) for c in (old, new)]
    pairs = diagnostics(pump, [old, new], rows)["observation_pairs"]
    assert pairs["action_updated"] == 1
    assert pairs["missed_new_evidence"] == pairs["kept_replaced_evidence"] == 0


def test_action_becomes_forbidden_then_only_the_state_changes(pump):
    old, new = observations(pump)
    conflict = new.model_copy(
        update={
            "expected_state": "CONFLICT",
            "permitted_action": None,
            "gold_evidence_ids": old.gold_evidence_ids + new.gold_evidence_ids,
        }
    )
    later = conflict.model_copy(
        update={
            "case_id": "insufficient",
            "known_as_of": new.known_as_of + timedelta(days=1),
            "expected_state": "INSUFFICIENT",
        }
    )
    cases = [old, conflict, later]
    rows = [prediction(case, case.permitted_action, *case.gold_evidence_ids) for case in cases]
    pairs = diagnostics(pump, cases, rows)["observation_pairs"]
    assert pairs["changed_pairs"] == pairs["state_changes"] == 2
    assert pairs["action_changes"] == pairs["action_updated"] == pairs["both_abstained"] == 1
    assert pairs["evidence_changes"] == 1


def test_tied_observations_are_barriers_and_unchanged_gold_is_not_an_update(pump):
    old, new = observations(pump)
    repeated = old.model_copy(
        update={"case_id": "repeat", "known_as_of": old.known_as_of + timedelta(days=1)}
    )
    tied = repeated.model_copy(
        update={
            "case_id": "same-instant",
            "known_as_of": repeated.known_as_of.astimezone(timezone(timedelta(hours=9))),
        }
    )
    cases = [new, repeated, old, tied]
    report = diagnostics(pump, cases, [prediction(c) for c in cases])
    assert report["observation_pairs"]["ambiguous_timepoints"] == 1
    assert report["observation_pairs"]["changed_pairs"] == 0
    cases = [new, repeated, old]
    report = diagnostics(pump, cases, [prediction(c) for c in cases])
    pairs = report["observation_pairs"]
    assert pairs["changed_pairs"] == pairs["both_abstained"] == 1
    assert report["cases"]["abstained_when_permitted"] == 3


def test_pair_identity_requires_same_actor_question_sources_and_effective_instant(pump):
    old, new = observations(pump)
    changed = [
        {"actor_scope": new.actor_scope.model_copy(update={"user_id": "another"})},
        {"actor_scope": new.actor_scope.model_copy(update={"role": "approver"})},
        {"question": "A different request"},
        {"source_ids": ["pump-v1", "pump-v2"]},
        {"effective_at": new.effective_at + timedelta(seconds=1)},
    ]
    cases = [old] + [
        new.model_copy(update={"case_id": f"other-{i}", **values})
        for i, values in enumerate(changed)
    ]
    report = diagnostics(pump, cases, [prediction(c) for c in cases])
    assert report["observation_pairs"]["changed_pairs"] == 0

    # A different ordering of the same candidates is still the same review.
    same_action = new.model_copy(
        update={"permitted_action": old.permitted_action, "source_ids": new.source_ids[::-1]}
    )
    cases = [old, same_action]
    rows = [prediction(c, c.permitted_action, *c.gold_evidence_ids) for c in cases]
    pairs = diagnostics(pump, cases, rows)["observation_pairs"]
    assert pairs["changed_pairs"] == pairs["evidence_changes"] == 1
    assert pairs["action_changes"] == pairs["action_updated"] == 0

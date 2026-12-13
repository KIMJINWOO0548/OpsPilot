import json

from scripts import eval_precedence as diagnostic


def test_compare_actual_eie_with_old_mask_and_latest(capsys):
    status = diagnostic.main()
    report = json.loads(capsys.readouterr().out)
    assert report["research_performance_claim_allowed"] is False
    cases = {row["case_id"]: row for row in report["checks"]}
    assert len(cases) == report["case_count"] == len(diagnostic.CASES) == 18
    assert status == 0, [name for name, row in cases.items() if not row["eie"]["pass"]]
    assert all(row["eie"]["pass"] and row["eie"]["order_stable"] for row in cases.values())
    assert report["summary"]["eie"]["wrong_recommendations"] == 0
    assert report["summary"]["legacy"]["wrong_recommendations"] == 4
    assert report["summary"]["latest"]["wrong_recommendations"] == 6
    assert report["regressions_vs_legacy"] == []
    assert cases["parallel"]["latest"]["wrong_recommendation"]
    for name in ("incident", "telemetry", "self-loop", "cycle-with-third"):
        assert cases[name]["legacy"]["wrong_recommendation"]
        assert cases[name]["eie"]["state"] == "CONFLICT"
        assert cases[name]["eie"]["action"] is None
    assert cases["cycle-with-third"]["eie"]["pins"] == ["a", "b", "c"]
    assert cases["chain"]["eie"]["pins"] == ["c"]
    assert cases["before-correction"]["eie"]["pins"] == ["a"]
    assert cases["at-correction"]["eie"]["pins"] == ["b"]
    assert cases["denied"]["eie"]["pins"] == []
    assert cases["expired"]["eie"]["state"] == "STALE"


def test_prefilter_rejects_a_hidden_candidate_before_evaluation(monkeypatch, capsys):
    denied = next(case for case in diagnostic.CASES if case.name == "denied")
    monkeypatch.setattr(diagnostic, "CASES", (denied,))
    monkeypatch.setattr(diagnostic, "authorized_evidence", lambda *args, **kwargs: denied.documents)

    def forbidden(*args, **kwargs):
        raise AssertionError("Unauthorised input reached the engine")

    monkeypatch.setattr(diagnostic, "evaluate", forbidden)
    assert diagnostic.main() != 0
    assert "prefilter" in capsys.readouterr().err


def test_one_bad_order_or_tampered_citation_fails_cli(monkeypatch, capsys):
    cases = tuple(case for case in diagnostic.CASES if case.name in ("parallel", "chain"))
    monkeypatch.setattr(diagnostic, "CASES", cases)
    original = diagnostic.evaluate

    def altered(request, seed):
        answer = original(request, seed)
        if len(seed) == 3:
            answer.citations[0].checksum = "0" * 64
        elif seed[0].evidence_id == "b":
            answer.recommended_action = "retain"
        return answer

    monkeypatch.setattr(diagnostic, "evaluate", altered)
    assert diagnostic.main() != 0
    report = json.loads(capsys.readouterr().out)
    cases = {row["case_id"]: row["eie"] for row in report["checks"]}
    assert not cases["parallel"]["order_stable"]
    assert cases["parallel"]["failing_order"] == ["b", "a"]
    assert cases["parallel"]["wrong_recommendation"]
    assert not cases["chain"]["pins_valid"]
    assert set(report["regressions_vs_legacy"]) == {"parallel", "chain"}
